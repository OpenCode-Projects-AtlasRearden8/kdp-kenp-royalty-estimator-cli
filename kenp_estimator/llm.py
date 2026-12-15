"""Optional OpenAI-compatible chat call for plain-English pricing questions."""

from __future__ import annotations

import json
import math
from collections.abc import Callable
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import Request, urlopen

from .estimator import EstimateResult
from .render import (
    format_breakeven,
    format_percent,
    format_rate,
    format_usd,
)

DEFAULT_ENDPOINT = "http://localhost:11434/v1/chat/completions"
DEFAULT_MODEL = "llama3.2"
DEFAULT_TIMEOUT = 90.0


class LLMError(RuntimeError):
    """Raised when the optional model request cannot produce usable text."""


def build_messages(result: EstimateResult) -> list[dict[str, str]]:
    """Build a compact prompt from numeric estimate results only."""

    cfg = result.config
    layout = result.layout
    read_throughs = ", ".join(
        format_percent(float(value), places=0) for value in cfg.read_throughs
    )
    price_lines = "; ".join(
        f"{format_usd(row.list_price)} -> store royalty "
        f"{format_usd(row.purchase.amount)} ({row.purchase.tier}), "
        f"break-even read-through {format_breakeven(row.breakeven_read_through)}"
        for row in result.price_comparison
    )
    kenp_basis = (
        "words-per-KENP-page override"
        if result.kenp_model == "override"
        else "layout-proxy estimate; Amazon sets the real KENPC"
    )

    system = (
        "You are a plain-English publishing finance explainer for indie authors. "
        "You help authors ask better questions about Kindle Unlimited pricing "
        "assumptions. Do not give personalized financial advice, do not predict "
        "Amazon's future KENP rate or read-through, and do not invent current rates. "
        "Return only the requested questions."
    )
    user = (
        "Here is a Kindle Unlimited royalty estimate from a local planning tool "
        "(all amounts USD):\n"
        f"- Manuscript: {cfg.words:,} words\n"
        f"- Formatting: {layout.trim} in trim, {layout.font} "
        f"{layout.font_size_pt:g}pt, {layout.line_spacing:g} line spacing\n"
        f"- Estimated print pages: {result.estimated_print_pages:,}\n"
        f"- Estimated KENPC: {result.estimated_kenp_pages:,} pages "
        f"({result.words_per_kenp_page:.1f} words per KENP page; {kenp_basis})\n"
        f"- Billable KENP per borrow: {result.billable_kenp_pages:,} "
        f"(cap {cfg.kenp_cap:,})\n"
        f"- KENP rate input: {format_rate(cfg.kenp_rate)} per page "
        "(illustrative, not a live rate)\n"
        f"- Full-read KU royalty: {format_usd(result.full_read_royalty)}\n"
        f"- Store royalty assumptions: {cfg.high_royalty_rate * 100:g}% for list "
        f"prices {format_usd(cfg.price_floor)} to {format_usd(cfg.price_ceiling)} "
        f"inclusive, less {format_usd(cfg.delivery_per_mb)}/MB delivery on a "
        f"{cfg.file_size_mb:g} MB file; {cfg.low_royalty_rate * 100:g}% outside "
        "that band\n"
        f"- Price comparison: {price_lines}\n"
        f"- Read-through scenarios: {read_throughs}\n\n"
        "Task: Write 5 plain-English pricing questions this indie author should ask "
        "before choosing a list price and Kindle Unlimited strategy. Make each "
        "question one sentence. Tie at least three questions to the numbers above. "
        "Put each question on its own line using the form '1. Question?' with no "
        "preamble and no conclusion. Do not claim that any outcome is guaranteed."
    )
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]


def _validate_request(endpoint: str, model: str, timeout: float) -> None:
    if not isinstance(endpoint, str):
        raise LLMError("endpoint must be a URL")
    parsed = urlparse(endpoint.strip())
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise LLMError(
            "endpoint must start with http:// or https:// and include a host, "
            "for example http://localhost:11434/v1/chat/completions"
        )
    if not isinstance(model, str) or not model.strip():
        raise LLMError("model name must not be empty")
    if isinstance(timeout, bool) or not isinstance(timeout, (int, float)):
        raise LLMError("timeout must be a positive number of seconds")
    if not math.isfinite(float(timeout)) or not (timeout > 0):
        raise LLMError("timeout must be a positive number of seconds")


def _response_detail(exc: HTTPError) -> str:
    detail = ""
    try:
        raw = exc.read()
        if raw:
            detail = raw.decode("utf-8", errors="replace").strip()
    except (AttributeError, OSError, ValueError):
        detail = ""
    if len(detail) > 240:
        detail = detail[:240].rstrip() + "..."
    return detail


def _extract_content(payload: Any) -> str:
    try:
        content = payload["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError) as exc:
        message = "model response did not include choices[0].message.content"
        if isinstance(payload, dict) and isinstance(payload.get("error"), dict):
            error_message = payload["error"].get("message")
            if isinstance(error_message, str) and error_message.strip():
                message += f" (endpoint error: {error_message.strip()[:200]})"
        raise LLMError(message) from exc

    if isinstance(content, list):
        parts: list[str] = []
        for part in content:
            if isinstance(part, str):
                parts.append(part)
            elif isinstance(part, dict) and isinstance(part.get("text"), str):
                parts.append(part["text"])
        content = "".join(parts)
    if not isinstance(content, str) or not content.strip():
        raise LLMError("model returned an empty response")
    return content.strip()


def suggest_questions(
    result: EstimateResult,
    *,
    endpoint: str = DEFAULT_ENDPOINT,
    model: str = DEFAULT_MODEL,
    timeout: float = DEFAULT_TIMEOUT,
    api_key: str | None = None,
    opener: Callable[..., Any] | None = None,
) -> str:
    """Ask an OpenAI-compatible endpoint for plain-English pricing questions.

    Only numeric estimate details are sent. The default endpoint is a local
    Ollama server. ``api_key`` is optional and is sent only as a Bearer header;
    callers are responsible for reading it from the environment rather than a file.
    """

    _validate_request(endpoint, model, timeout)
    payload = {
        "model": model.strip(),
        "messages": build_messages(result),
        "temperature": 0.3,
        "stream": False,
    }
    request = Request(
        endpoint.strip(),
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )
    if api_key:
        request.add_header("Authorization", f"Bearer {api_key.strip()}")

    open_url = opener or urlopen
    try:
        response = open_url(request, timeout=timeout)
    except HTTPError as exc:
        detail = _response_detail(exc)
        message = f"model endpoint returned HTTP {exc.code}"
        if detail:
            message += f": {detail}"
        raise LLMError(message) from exc
    except TimeoutError as exc:
        raise LLMError(
            f"model endpoint timed out after {timeout:g} seconds"
        ) from exc
    except URLError as exc:
        reason = getattr(exc, "reason", exc)
        raise LLMError(
            f"could not reach model endpoint at {endpoint.strip()}: {reason}. "
            "For local Ollama, run 'ollama serve' and 'ollama pull llama3.2', or "
            "pass --endpoint with another OpenAI-compatible chat completions URL."
        ) from exc
    except OSError as exc:
        raise LLMError(f"could not reach model endpoint: {exc}") from exc

    try:
        try:
            raw = response.read()
        except TimeoutError as exc:
            raise LLMError(
                f"model endpoint timed out after {timeout:g} seconds"
            ) from exc
        except OSError as exc:
            raise LLMError(f"could not read the model response: {exc}") from exc
    finally:
        close = getattr(response, "close", None)
        if callable(close):
            close()

    if isinstance(raw, bytes):
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise LLMError(
                "model endpoint returned a response that was not valid UTF-8"
            ) from exc
    elif isinstance(raw, str):
        text = raw
    else:
        raise LLMError("model endpoint returned an unreadable response")

    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise LLMError(
            "model endpoint returned invalid JSON; check that --endpoint points "
            "to an OpenAI-compatible chat completions URL"
        ) from exc

    return _extract_content(data)
