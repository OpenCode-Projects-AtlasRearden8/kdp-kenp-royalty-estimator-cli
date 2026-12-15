from __future__ import annotations

import io
import json
from urllib.error import HTTPError, URLError
from urllib.request import Request

import pytest

from kenp_estimator.llm import LLMError, build_messages, suggest_questions


class FakeResponse:
    def __init__(self, payload: bytes | str):
        self.payload = payload
        self.closed = False

    def read(self):
        return self.payload

    def close(self):
        self.closed = True


def ok_payload(content="1. First question?") -> bytes:
    return json.dumps(
        {"choices": [{"message": {"role": "assistant", "content": content}}]}
    ).encode("utf-8")


def test_build_messages_uses_numeric_estimate_only(sample_result):
    messages = build_messages(sample_result)
    assert [message["role"] for message in messages] == ["system", "user"]
    system = messages[0]["content"]
    user = messages[1]["content"]

    assert "Do not give personalized financial advice" in system
    assert "Return only the requested questions" in system
    assert "68,000 words" in user
    assert "5x8 in trim, Georgia 11pt, 1.15 line spacing" in user
    assert "Estimated print pages: 328" in user
    assert "Estimated KENPC: 416 pages" in user
    assert "layout-proxy estimate; Amazon sets the real KENPC" in user
    assert "Billable KENP per borrow: 416 (cap 3,000)" in user
    assert "$0.0045 per page (illustrative, not a live rate)" in user
    assert "Full-read KU royalty: $1.87" in user
    assert "$0.99 -> store royalty $0.35 (35%)" in user
    assert "break-even read-through 180.2%" in user
    assert "25%, 50%, 70%, 100%" in user
    assert "Write 5 plain-English pricing questions" in user


def test_build_messages_mentions_override(sample_result):
    from dataclasses import replace

    from kenp_estimator.estimator import estimate_book

    result = estimate_book(
        replace(sample_result.config, words_per_kenp_page_override=200.0)
    )
    user = build_messages(result)[1]["content"]
    assert "words-per-KENP-page override" in user
    assert "Estimated KENPC: 340 pages (200.0 words per KENP page" in user


def test_suggest_questions_posts_openai_payload_and_parses(sample_result):
    response = FakeResponse(ok_payload("  1. First question?\n2. Second?  "))
    calls = []

    def opener(request, timeout):
        calls.append((request, timeout))
        return response

    text = suggest_questions(
        sample_result,
        endpoint="http://localhost:11434/v1/chat/completions",
        model="llama3.2",
        timeout=12.5,
        opener=opener,
    )

    assert text == "1. First question?\n2. Second?"
    assert response.closed is True
    assert len(calls) == 1
    request, timeout = calls[0]
    assert isinstance(request, Request)
    assert request.full_url == "http://localhost:11434/v1/chat/completions"
    assert request.get_method() == "POST"
    assert timeout == 12.5
    assert request.get_header("Content-type") == "application/json"
    assert request.get_header("Accept") == "application/json"
    assert request.get_header("Authorization") is None

    payload = json.loads(request.data.decode("utf-8"))
    assert payload["model"] == "llama3.2"
    assert payload["stream"] is False
    assert payload["temperature"] == 0.3
    assert payload["messages"] == build_messages(sample_result)


def test_suggest_questions_adds_optional_bearer_token(sample_result):
    calls = []

    def opener(request, timeout):
        calls.append(request)
        return FakeResponse(ok_payload())

    suggest_questions(
        sample_result,
        endpoint="https://example.test/v1/chat/completions",
        model="custom-model",
        api_key="test-token-not-real",
        opener=opener,
    )
    request = calls[0]
    assert request.get_header("Authorization") == "Bearer test-token-not-real"
    payload = json.loads(request.data.decode("utf-8"))
    assert payload["model"] == "custom-model"


def test_suggest_questions_accepts_content_part_lists(sample_result):
    payload = {
        "choices": [
            {
                "message": {
                    "content": [
                        {"type": "text", "text": "1. One?"},
                        {"type": "text", "text": " 2. Two?"},
                    ]
                }
            }
        ]
    }

    def opener(request, timeout):
        return FakeResponse(json.dumps(payload).encode("utf-8"))

    assert suggest_questions(sample_result, opener=opener) == "1. One? 2. Two?"


@pytest.mark.parametrize(
    ("endpoint", "model", "timeout", "message"),
    [
        ("file:///etc/passwd", "llama3.2", 10, "http:// or https://"),
        ("localhost:11434", "llama3.2", 10, "http:// or https://"),
        ("", "llama3.2", 10, "http:// or https://"),
        ("http://localhost:11434/v1/chat/completions", "", 10, "model name"),
        ("http://localhost:11434/v1/chat/completions", "  ", 10, "model name"),
        ("http://localhost:11434/v1/chat/completions", "llama3.2", 0, "timeout"),
        ("http://localhost:11434/v1/chat/completions", "llama3.2", -5, "timeout"),
        ("http://localhost:11434/v1/chat/completions", "llama3.2", float("inf"), "timeout"),
    ],
)
def test_suggest_questions_validates_connection_inputs(
    sample_result, endpoint, model, timeout, message
):
    called = False

    def opener(request, timeout):
        nonlocal called
        called = True
        return FakeResponse(ok_payload())

    with pytest.raises(LLMError, match=message):
        suggest_questions(
            sample_result,
            endpoint=endpoint,
            model=model,
            timeout=timeout,
            opener=opener,
        )
    assert called is False


def test_http_error_includes_status_and_response_detail(sample_result):
    def opener(request, timeout):
        raise HTTPError(
            request.full_url,
            500,
            "Server Error",
            hdrs=None,
            fp=io.BytesIO(b'{"error": "model not loaded"}'),
        )

    with pytest.raises(LLMError, match=r"HTTP 500.*model not loaded"):
        suggest_questions(sample_result, opener=opener)


def test_http_error_without_body_is_still_clear(sample_result):
    def opener(request, timeout):
        raise HTTPError(request.full_url, 503, "Unavailable", hdrs=None, fp=None)

    with pytest.raises(LLMError, match=r"HTTP 503$"):
        suggest_questions(sample_result, opener=opener)


def test_url_error_mentions_ollama_and_endpoint(sample_result):
    def opener(request, timeout):
        raise URLError("Connection refused")

    with pytest.raises(LLMError) as excinfo:
        suggest_questions(
            sample_result,
            endpoint="http://localhost:11434/v1/chat/completions",
            opener=opener,
        )
    message = str(excinfo.value)
    assert "could not reach model endpoint" in message
    assert "Connection refused" in message
    assert "ollama serve" in message
    assert "ollama pull llama3.2" in message


def test_timeout_while_connecting(sample_result):
    def opener(request, timeout):
        raise TimeoutError("timed out")

    with pytest.raises(LLMError, match="timed out after 7 seconds"):
        suggest_questions(sample_result, timeout=7, opener=opener)


def test_os_error_while_connecting(sample_result):
    def opener(request, timeout):
        raise OSError("network is down")

    with pytest.raises(LLMError, match="could not reach model endpoint: network is down"):
        suggest_questions(sample_result, opener=opener)


def test_invalid_json_response(sample_result):
    response = FakeResponse(b"<html>not json</html>")

    def opener(request, timeout):
        return response

    with pytest.raises(LLMError, match="invalid JSON"):
        suggest_questions(sample_result, opener=opener)
    assert response.closed is True


def test_invalid_utf8_response(sample_result):
    def opener(request, timeout):
        return FakeResponse(b"\xff\xfe\x00")

    with pytest.raises(LLMError, match="not valid UTF-8"):
        suggest_questions(sample_result, opener=opener)


def test_non_object_json_response(sample_result):
    def opener(request, timeout):
        return FakeResponse(b"[]")

    with pytest.raises(LLMError, match=r"did not include choices\[0\]"):
        suggest_questions(sample_result, opener=opener)


def test_missing_choices_reports_endpoint_error(sample_result):
    def opener(request, timeout):
        return FakeResponse(
            json.dumps({"error": {"message": "model 'x' not found"}}).encode()
        )

    with pytest.raises(LLMError, match="model 'x' not found"):
        suggest_questions(sample_result, opener=opener)


@pytest.mark.parametrize("content", ["", "   ", None, [{"type": "image"}]])
def test_empty_or_unusable_content_is_rejected(sample_result, content):
    def opener(request, timeout):
        return FakeResponse(ok_payload(content))

    with pytest.raises(LLMError, match="empty response"):
        suggest_questions(sample_result, opener=opener)


def test_closed_response_on_read_error(sample_result):
    class BrokenResponse:
        def __init__(self):
            self.closed = False

        def read(self):
            raise TimeoutError("read timed out")

        def close(self):
            self.closed = True

    response = BrokenResponse()

    def opener(request, timeout):
        return response

    with pytest.raises(LLMError, match="timed out after 3 seconds"):
        suggest_questions(sample_result, timeout=3, opener=opener)
    assert response.closed is True


def test_unreadable_response_type_is_rejected(sample_result):
    def opener(request, timeout):
        return FakeResponse(123)  # type: ignore[arg-type]

    with pytest.raises(LLMError, match="unreadable response"):
        suggest_questions(sample_result, opener=opener)
