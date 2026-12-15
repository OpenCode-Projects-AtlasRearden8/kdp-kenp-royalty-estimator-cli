"""Command-line interface for kenp-estimator."""

from __future__ import annotations

import argparse
import os
import sys
from collections.abc import Sequence
from decimal import Decimal, InvalidOperation
from pathlib import Path

from . import __version__
from .estimator import (
    DEFAULT_DELIVERY_PER_MB,
    DEFAULT_FILE_SIZE_MB,
    DEFAULT_KENP_RATE,
    DEFAULT_PRICES,
    DEFAULT_READ_THROUGHS,
    EstimateConfig,
    EstimateResult,
    estimate_book,
    validate_config,
)
from .layout import Formatting
from .llm import (
    DEFAULT_ENDPOINT,
    DEFAULT_MODEL,
    DEFAULT_TIMEOUT,
    LLMError,
    suggest_questions,
)
from .render import render_json, render_markdown, render_text

_FONT_NAMES = (
    "Georgia, Garamond, Times New Roman, Palatino, Arial, Helvetica, Verdana, "
    "or Courier New"
)


def _decimal(text: str, name: str) -> Decimal:
    cleaned = str(text).strip()
    if not cleaned:
        raise ValueError(f"{name} must be a number")
    try:
        value = Decimal(cleaned)
    except InvalidOperation as exc:
        raise ValueError(f"{name} must be a number, got {text!r}") from exc
    if not value.is_finite():
        raise ValueError(f"{name} must be finite")
    return value


def _parse_prices(raw: str) -> tuple[Decimal, ...]:
    tokens = [token.strip() for token in raw.split(",")]
    if not tokens or any(token == "" for token in tokens):
        raise ValueError(
            "--prices needs comma-separated numbers such as 0.99,2.99,4.99"
        )
    values: list[Decimal] = []
    for token in tokens:
        price = _decimal(token, "list price")
        if price < 0:
            raise ValueError("list prices must be zero or greater")
        if price not in values:
            values.append(price)
    return tuple(values)


def _parse_read_throughs(raw: str) -> tuple[float, ...]:
    tokens = [token.strip() for token in raw.split(",")]
    if not tokens or any(token == "" for token in tokens):
        raise ValueError(
            "--read-through needs comma-separated values such as 0.25,0.5,0.7,1.0"
        )
    values: list[float] = []
    for token in tokens:
        is_percent = token.endswith("%")
        numeric_text = token[:-1].strip() if is_percent else token
        value = _decimal(numeric_text, "read-through")
        if is_percent:
            value = value / Decimal(100)
        if value < 0 or value > 1:
            raise ValueError(
                "read-through values must be between 0 and 1, or percentages "
                "such as 25%,70%,100%"
            )
        number = float(value)
        if number not in values:
            values.append(number)
    return tuple(values)


def _add_estimate_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--words",
        type=int,
        required=True,
        metavar="N",
        help="manuscript word count used for the estimate (required)",
    )
    parser.add_argument(
        "--trim",
        default="6x9",
        metavar="WxH",
        help="trim size in inches as WIDTHxHEIGHT, such as 5x8 or 5.5x8.5 (default: 6x9)",
    )
    parser.add_argument(
        "--font",
        default="Georgia",
        metavar="NAME",
        help=f"font family for the layout proxy: {_FONT_NAMES} (default: Georgia)",
    )
    parser.add_argument(
        "--font-size",
        type=float,
        default=11.0,
        metavar="PT",
        help="font size in points, 6 to 24 (default: 11)",
    )
    parser.add_argument(
        "--line-spacing",
        type=float,
        default=1.15,
        metavar="MULT",
        help="line-spacing multiplier on a 1.2 base line height (default: 1.15)",
    )
    parser.add_argument(
        "--margin-inside",
        type=float,
        default=0.75,
        metavar="IN",
        help="inside/gutter margin in inches (default: 0.75)",
    )
    parser.add_argument(
        "--margin-outside",
        type=float,
        default=0.5,
        metavar="IN",
        help="outside margin in inches (default: 0.5)",
    )
    parser.add_argument(
        "--margin-top",
        type=float,
        default=0.75,
        metavar="IN",
        help="top margin in inches (default: 0.75)",
    )
    parser.add_argument(
        "--margin-bottom",
        type=float,
        default=0.75,
        metavar="IN",
        help="bottom margin in inches (default: 0.75)",
    )
    parser.add_argument(
        "--rate",
        default=str(DEFAULT_KENP_RATE),
        metavar="USD",
        help=(
            "USD per KENP page (default: 0.0045, an illustrative planning value, "
            "not a live Amazon rate)"
        ),
    )
    parser.add_argument(
        "--prices",
        default=",".join(str(price) for price in DEFAULT_PRICES),
        metavar="LIST",
        help="comma-separated ebook list prices to compare (default: 0.99,2.99,4.99,5.99)",
    )
    parser.add_argument(
        "--read-through",
        default=",".join(str(value) for value in DEFAULT_READ_THROUGHS),
        metavar="LIST",
        help=(
            "comma-separated read-through scenarios as fractions 0-1 or percentages "
            "such as 25%%,70%%,100%% (default: 0.25,0.5,0.7,1.0)"
        ),
    )
    parser.add_argument(
        "--file-mb",
        default=str(DEFAULT_FILE_SIZE_MB),
        metavar="MB",
        help="ebook file size in MB used for 70%%-band delivery cost (default: 0.8)",
    )
    parser.add_argument(
        "--delivery-per-mb",
        default=str(DEFAULT_DELIVERY_PER_MB),
        metavar="USD",
        help="USD per MB delivery deduction inside the 70%% band (default: 0.15)",
    )
    parser.add_argument(
        "--words-per-kenp-page",
        type=float,
        default=None,
        metavar="N",
        help=(
            "override the layout proxy with a known or assumed words-per-KENP-page "
            "value; useful after KDP shows your KENPC"
        ),
    )
    parser.add_argument(
        "--formatting-sensitivity",
        type=float,
        default=0.35,
        metavar="N",
        help=(
            "how strongly layout density moves KENP pages, 0 to 1; 0 ignores "
            "formatting, 1 is fully proportional (default: 0.35; ignored with "
            "--words-per-kenp-page)"
        ),
    )
    parser.add_argument(
        "--kenp-cap",
        type=int,
        default=3000,
        metavar="N",
        help=(
            "maximum billable KENP pages per title per customer for one borrow "
            "(default: 3000)"
        ),
    )


def build_parser() -> argparse.ArgumentParser:
    """Create the top-level argument parser."""

    parser = argparse.ArgumentParser(
        prog="kenp-estimator",
        description=(
            "Estimate Kindle Unlimited KENP page-read royalties from a manuscript's "
            "word count and formatting. Local-first. Estimates only; not financial advice."
        ),
        epilog=(
            "Examples:\n"
            "  kenp-estimator estimate --words 68000 --trim 5x8 --rate 0.0045 "
            "--markdown estimate.md --json estimate.json\n"
            "  kenp-estimator ask --words 68000 --trim 5x8\n"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    estimate_parser = subparsers.add_parser(
        "estimate",
        help="estimate pages, KU royalties, and price/read-through scenarios",
        description=(
            "Estimate print pages, KENPC, full-read KU royalties, and a list-price "
            "by read-through scenario grid. Use --markdown and/or --json to export."
        ),
    )
    _add_estimate_options(estimate_parser)
    estimate_parser.add_argument(
        "--markdown",
        dest="markdown_path",
        type=Path,
        default=None,
        metavar="PATH",
        help="write a Markdown report to PATH (parent folders are created)",
    )
    estimate_parser.add_argument(
        "--json",
        dest="json_path",
        type=Path,
        default=None,
        metavar="PATH",
        help="write a JSON report to PATH (parent folders are created)",
    )

    ask_parser = subparsers.add_parser(
        "ask",
        help=(
            "ask an OpenAI-compatible model (local Ollama by default) for "
            "plain-English pricing questions"
        ),
        description=(
            "Compute the estimate, then ask an OpenAI-compatible chat completions "
            "endpoint to suggest plain-English pricing questions. Only numeric "
            "estimate details are sent. The default endpoint is a local Ollama server."
        ),
    )
    _add_estimate_options(ask_parser)
    ask_parser.add_argument(
        "--endpoint",
        default=DEFAULT_ENDPOINT,
        metavar="URL",
        help=(
            "OpenAI-compatible chat completions URL "
            f"(default: {DEFAULT_ENDPOINT})"
        ),
    )
    ask_parser.add_argument(
        "--model",
        default=DEFAULT_MODEL,
        metavar="NAME",
        help=f"model name sent to the endpoint (default: {DEFAULT_MODEL})",
    )
    ask_parser.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_TIMEOUT,
        metavar="SECONDS",
        help=f"request timeout in seconds (default: {DEFAULT_TIMEOUT:g})",
    )
    ask_parser.add_argument(
        "--api-key-env",
        default=None,
        metavar="VAR",
        help=(
            "name of an environment variable holding a Bearer token for endpoints "
            "that require one; the value is never written to disk"
        ),
    )
    return parser


def _build_config(args: argparse.Namespace) -> EstimateConfig:
    formatting = Formatting(
        trim=args.trim,
        font=args.font,
        font_size_pt=args.font_size,
        line_spacing=args.line_spacing,
        margin_inside_in=args.margin_inside,
        margin_outside_in=args.margin_outside,
        margin_top_in=args.margin_top,
        margin_bottom_in=args.margin_bottom,
    )
    config = EstimateConfig(
        words=args.words,
        formatting=formatting,
        kenp_rate=_decimal(args.rate, "KENP rate"),
        prices=_parse_prices(args.prices),
        read_throughs=_parse_read_throughs(args.read_through),
        file_size_mb=_decimal(args.file_mb, "file size"),
        delivery_per_mb=_decimal(args.delivery_per_mb, "delivery per MB"),
        words_per_kenp_page_override=args.words_per_kenp_page,
        formatting_sensitivity=args.formatting_sensitivity,
        kenp_cap=args.kenp_cap,
    )
    validate_config(config)
    return config


def _write_exports(args: argparse.Namespace, result: EstimateResult) -> int:
    paths = [
        ("Markdown", args.markdown_path, render_markdown),
        ("JSON", args.json_path, render_json),
    ]
    failed = False
    for label, path, renderer in paths:
        if path is None:
            continue
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(renderer(result), encoding="utf-8")
        except OSError as exc:
            print(
                f"error: could not write {label} report to {path}: {exc}",
                file=sys.stderr,
            )
            failed = True
        else:
            print(f"{label} report written to {path}")
    return 1 if failed else 0


def _run_estimate(args: argparse.Namespace) -> int:
    if (
        args.markdown_path is not None
        and args.json_path is not None
        and args.markdown_path == args.json_path
    ):
        print(
            "error: --markdown and --json must point to different files",
            file=sys.stderr,
        )
        return 2
    try:
        config = _build_config(args)
        result = estimate_book(config)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    print(render_text(result), end="")
    if args.markdown_path is not None or args.json_path is not None:
        print()
    return _write_exports(args, result)


def _run_ask(args: argparse.Namespace) -> int:
    try:
        config = _build_config(args)
        result = estimate_book(config)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    api_key: str | None = None
    if args.api_key_env is not None:
        env_name = args.api_key_env.strip()
        if not env_name:
            print("error: --api-key-env must name an environment variable", file=sys.stderr)
            return 2
        env_value = os.environ.get(env_name, "").strip()
        if not env_value:
            print(
                f"error: environment variable {env_name} is not set or empty",
                file=sys.stderr,
            )
            return 2
        api_key = env_value

    print(render_text(result), end="")
    try:
        suggestions = suggest_questions(
            result,
            endpoint=args.endpoint,
            model=args.model,
            timeout=args.timeout,
            api_key=api_key,
        )
    except LLMError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    header = (
        f"Pricing questions to consider ({args.model.strip()} at "
        f"{args.endpoint.strip()}):"
    )
    print()
    print(header)
    print("-" * len(header))
    print(suggestions)
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """Entry point for the ``kenp-estimator`` command and module."""

    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command == "estimate":
        return _run_estimate(args)
    if args.command == "ask":
        return _run_ask(args)
    parser.error(f"unknown command: {args.command}")
    return 2
