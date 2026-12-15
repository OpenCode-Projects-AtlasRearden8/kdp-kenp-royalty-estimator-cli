"""Human-readable and machine-readable renderings of an estimate."""

from __future__ import annotations

import json
from collections.abc import Iterable, Sequence
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from .estimator import EstimateResult, money_float
from .layout import (
    AVG_CHARS_PER_WORD,
    BASE_LINE_HEIGHT,
    BASELINE_WORDS_PER_PRINT_PAGE,
    POINTS_PER_INCH,
)
from .pricing import percent_label


def _decimal(value: Decimal | float) -> Decimal:
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def _number(value: Decimal | float, places: int = 2) -> str:
    """Format a number with at most ``places`` decimals and no trailing zeros."""

    quantized = _decimal(value).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
    text = f"{quantized:f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text or "0"


def format_usd(
    value: Decimal | float,
    *,
    places: int = 2,
    signed: bool = False,
) -> str:
    """Format a money amount as US dollars, for example ``-$1.58``."""

    quantized = _decimal(value).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
    if quantized == 0:
        quantized = abs(quantized)
    sign = "-" if quantized < 0 else ("+" if signed and quantized > 0 else "")
    return f"{sign}${abs(quantized):,.{places}f}"


def format_rate(value: Decimal | float) -> str:
    """Format a per-page rate with at least four decimal places."""

    amount = _decimal(value)
    whole, _, fraction = f"{amount:f}".partition(".")
    fraction = (fraction.rstrip("0") or "0").ljust(4, "0")
    return f"${whole}.{fraction}"


def format_percent(value: float, *, places: int = 1) -> str:
    """Format a 0-1 fraction as a percentage."""

    return f"{value * 100:.{places}f}%"


def format_breakeven(value: float | None) -> str:
    """Format a break-even read-through value."""

    return "n/a" if value is None else format_percent(value)


def _notes(result: EstimateResult) -> list[str]:
    cfg = result.config
    layout = result.layout
    rate = format_rate(cfg.kenp_rate)
    delivery_per_mb = format_usd(cfg.delivery_per_mb)
    file_size = _number(cfg.file_size_mb, 4)
    delivery_cost = format_usd(cfg.file_size_mb * cfg.delivery_per_mb)
    high_label = percent_label(cfg.high_royalty_rate)
    low_label = percent_label(cfg.low_royalty_rate)
    floor = format_usd(cfg.price_floor, places=2)
    ceiling = format_usd(cfg.price_ceiling, places=2)
    cap = f"{cfg.kenp_cap:,}"

    notes = [
        (
            f"KENP rate: {rate} per page is the rate used for this run, not a live or "
            "guaranteed Amazon rate. KDP calculates the KENP rate monthly after month "
            "end; change --rate to test another value."
        ),
        (
            f"Print pages: {result.estimated_print_pages:,} = ceil({cfg.words:,} words / "
            f"{_number(layout.words_per_print_page)} words per print page). The layout "
            f"uses {_number(layout.chars_per_line)} characters per line, "
            f"{_number(layout.lines_per_page)} lines per page, and a "
            f"{format_percent(layout.fill_ratio, places=0)} text-fill allowance after "
            f"margins and a {_number(layout.header_footer_in)} in header/footer allowance."
        ),
    ]

    if cfg.words_per_kenp_page_override is not None:
        notes.append(
            f"KENPC: {cfg.words:,} words / {_number(result.words_per_kenp_page)} words "
            f"per KENP page = {result.estimated_kenp_pages:,} pages, using your "
            "--words-per-kenp-page override. Amazon assigns the actual KENPC after "
            "enrollment; this remains a planning estimate."
        )
    else:
        notes.append(
            f"KENPC proxy: {_number(cfg.kenp_base_words_per_page)} x "
            f"({_number(layout.words_per_print_page)} / "
            f"{_number(BASELINE_WORDS_PER_PRINT_PAGE)}) ^ "
            f"{_number(cfg.formatting_sensitivity)} = "
            f"{_number(result.words_per_kenp_page)} words per KENP page. Amazon assigns "
            "the actual KENPC from the ebook file, and print trim size does not directly "
            "set it. Treat this layout proxy as a rough planning figure and rerun with "
            "--words-per-kenp-page once KDP shows your KENPC."
        )

    notes.append(
        f"Store royalty: {high_label} for list prices {floor} to {ceiling} inclusive, "
        f"less {delivery_per_mb}/MB delivery on a {file_size} MB file ({delivery_cost} "
        f"at this size); {low_label} outside that band. Royalty amounts are floored at "
        "$0.00."
    )
    notes.append(
        f"Delivery inputs: the {delivery_per_mb}/MB rate and {file_size} MB file size "
        "are planning inputs; KDP delivery costs and ebook file sizes vary by "
        "marketplace and manuscript."
    )

    if result.cap_applied:
        notes.append(
            f"KENP cap: the estimated KENPC of {result.estimated_kenp_pages:,} pages "
            f"exceeds the {cap}-page cap, so one borrow is modeled with at most {cap} "
            "billable pages."
        )
    elif result.billable_kenp_pages == cfg.kenp_cap:
        notes.append(
            f"KENP cap: the estimate is at the {cap}-page per-title, per-customer cap, "
            "so no cap reduction is applied."
        )
    else:
        notes.append(
            f"KENP cap: {result.billable_kenp_pages:,} billable pages is below the "
            f"{cap}-page per-title, per-customer cap, so no cap reduction is applied."
        )

    notes.append(
        "KU scenarios: KU royalty = billable KENP x read-through x KENP rate. A 70% "
        "read-through is modeled as 70% of a full-read payout; real readers may stop "
        "unevenly, and rereads are not modeled."
    )
    notes.append(
        "Break-even read-through = store royalty / full-read KU royalty. A value above "
        "100% means one full KU read pays less than one store sale at that list price."
    )
    notes.append(
        "Scope: this is an independent planning estimate, not financial advice, tax "
        "advice, or a guarantee of Amazon royalties."
    )
    return notes


def build_report(result: EstimateResult) -> dict[str, Any]:
    """Build the JSON-serializable report shared by every output format."""

    cfg = result.config
    layout = result.layout
    read_throughs = [float(value) for value in cfg.read_throughs]

    return {
        "tool": {"name": "kenp-estimator", "version": result.version},
        "currency": "USD",
        "disclaimer": (
            "Planning estimate only; not financial advice. Amazon sets KENPC and the "
            "monthly KENP rate."
        ),
        "assumptions": {
            "word_count": cfg.words,
            "formatting": {
                "trim": layout.trim,
                "trim_width_in": layout.trim_width_in,
                "trim_height_in": layout.trim_height_in,
                "font": layout.font,
                "font_width_factor": layout.font_width_factor,
                "font_size_pt": layout.font_size_pt,
                "line_spacing": layout.line_spacing,
                "margins_in": {
                    "inside": layout.margin_inside_in,
                    "outside": layout.margin_outside_in,
                    "top": layout.margin_top_in,
                    "bottom": layout.margin_bottom_in,
                },
                "header_footer_allowance_in": layout.header_footer_in,
                "fill_ratio": layout.fill_ratio,
            },
            "layout_model": {
                "points_per_inch": POINTS_PER_INCH,
                "base_line_height": BASE_LINE_HEIGHT,
                "average_chars_per_word": AVG_CHARS_PER_WORD,
                "usable_width_in": round(layout.usable_width_in, 4),
                "usable_height_in": round(layout.usable_height_in, 4),
                "chars_per_line": round(layout.chars_per_line, 2),
                "lines_per_page": round(layout.lines_per_page, 2),
                "words_per_print_page": round(layout.words_per_print_page, 2),
                "baseline_words_per_print_page": round(
                    BASELINE_WORDS_PER_PRINT_PAGE, 2
                ),
            },
            "kenp_model": {
                "model": result.kenp_model,
                "base_words_per_kenp_page": cfg.kenp_base_words_per_page,
                "formatting_sensitivity": cfg.formatting_sensitivity,
                "words_per_kenp_page": round(result.words_per_kenp_page, 2),
                "words_per_kenp_page_override": cfg.words_per_kenp_page_override,
                "page_cap_per_title_per_customer": cfg.kenp_cap,
            },
            "kenp_rate_usd": float(cfg.kenp_rate),
            "royalty_rules": {
                "low_royalty_rate": float(cfg.low_royalty_rate),
                "high_royalty_rate": float(cfg.high_royalty_rate),
                "high_royalty_price_floor_usd": float(cfg.price_floor),
                "high_royalty_price_ceiling_usd": float(cfg.price_ceiling),
                "delivery_per_mb_usd": float(cfg.delivery_per_mb),
                "file_size_mb": float(cfg.file_size_mb),
                "delivery_cost_usd": money_float(
                    cfg.file_size_mb * cfg.delivery_per_mb
                ),
            },
            "price_points_usd": [float(price) for price in cfg.prices],
            "read_through_rates": read_throughs,
        },
        "estimate": {
            "estimated_print_pages": result.estimated_print_pages,
            "estimated_kenp_pages": result.estimated_kenp_pages,
            "billable_kenp_pages": result.billable_kenp_pages,
            "cap_applied": result.cap_applied,
            "words_per_print_page": round(layout.words_per_print_page, 2),
            "words_per_kenp_page": round(result.words_per_kenp_page, 2),
            "full_read_royalty_usd": money_float(result.full_read_royalty),
        },
        "price_comparison": [
            {
                "list_price_usd": float(row.list_price),
                "royalty_tier": row.purchase.tier,
                "purchase_royalty_usd": money_float(row.purchase.amount),
                "breakeven_read_through": row.breakeven_read_through,
                "breakeven_attainable": row.breakeven_attainable,
                "full_read_ku_minus_purchase_usd": money_float(
                    row.full_read_ku_minus_purchase
                ),
            }
            for row in result.price_comparison
        ],
        "scenarios": [
            {
                "list_price_usd": float(scenario.list_price),
                "read_through": scenario.read_through,
                "ku_royalty_usd": money_float(scenario.ku_royalty),
                "purchase_royalty_usd": money_float(scenario.purchase.amount),
                "ku_minus_purchase_usd": money_float(scenario.ku_minus_purchase),
                "breakeven_read_through": scenario.breakeven_read_through,
                "breakeven_attainable": scenario.breakeven_attainable,
            }
            for scenario in result.scenarios
        ],
        "notes": _notes(result),
    }


def _plain_table(headers: Sequence[str], rows: Iterable[Sequence[str]]) -> list[str]:
    row_list = [list(row) for row in rows]
    widths = [
        max(len(headers[index]), *(len(row[index]) for row in row_list))
        for index in range(len(headers))
    ]
    header_line = "  ".join(
        header.rjust(widths[index]) for index, header in enumerate(headers)
    )
    divider = "  ".join("-" * width for width in widths)
    body = [
        "  ".join(cell.rjust(widths[index]) for index, cell in enumerate(row))
        for row in row_list
    ]
    return [header_line, divider, *body]


def _markdown_table(headers: Sequence[str], rows: Iterable[Sequence[str]]) -> list[str]:
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join("---:" for _ in headers) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return lines


def _summary_lines(result: EstimateResult) -> list[tuple[str, str]]:
    cfg = result.config
    layout = result.layout
    model_label = (
        "layout-proxy model" if result.kenp_model == "layout_proxy" else "word override"
    )
    billable = f"{result.billable_kenp_pages:,} (cap {cfg.kenp_cap:,} per title per customer"
    if result.cap_applied:
        billable += "; cap applied"
    billable += ")"
    return [
        ("Manuscript", f"{cfg.words:,} words"),
        (
            "Formatting",
            (
                f"{layout.trim} in trim, {layout.font} "
                f"{_number(layout.font_size_pt)}pt, "
                f"{_number(layout.line_spacing)} line spacing"
            ),
        ),
        ("Estimated print pages", f"{result.estimated_print_pages:,}"),
        (
            "Estimated KENPC",
            (
                f"{result.estimated_kenp_pages:,} KENP pages ({model_label}; "
                f"{_number(result.words_per_kenp_page)} words per KENP page)"
            ),
        ),
        ("Billable KENP per borrow", billable),
        (
            "KENP rate input",
            f"{format_rate(cfg.kenp_rate)} per page (illustrative, not a live rate)",
        ),
        ("Full-read KU royalty", format_usd(result.full_read_royalty)),
    ]


def _price_rows(result: EstimateResult) -> list[list[str]]:
    return [
        [
            format_usd(row.list_price),
            row.purchase.tier,
            format_usd(row.purchase.amount),
            format_breakeven(row.breakeven_read_through),
            format_usd(row.full_read_ku_minus_purchase, signed=True),
        ]
        for row in result.price_comparison
    ]


def _scenario_rows(result: EstimateResult) -> list[list[str]]:
    return [
        [
            format_usd(scenario.list_price),
            format_percent(scenario.read_through, places=0),
            format_usd(scenario.ku_royalty),
            format_usd(scenario.purchase.amount),
            format_usd(scenario.ku_minus_purchase, signed=True),
        ]
        for scenario in result.scenarios
    ]


def render_text(result: EstimateResult) -> str:
    """Render the plain-text report shown by the ``estimate`` command."""

    report = build_report(result)
    lines = ["KENP Royalty Estimate", "=====================", ""]
    for label, value in _summary_lines(result):
        lines.append(f"{label}: {value}")
    lines.extend(["", "Price comparison", "----------------"])
    lines.extend(
        _plain_table(
            [
                "List price",
                "Store royalty tier",
                "Store royalty",
                "Breakeven RT",
                "Full KU minus store",
            ],
            _price_rows(result),
        )
    )
    lines.extend(["", "Price and read-through scenarios", "-------------------------------"])
    lines.extend(
        _plain_table(
            [
                "List price",
                "Read-through",
                "KU per borrow",
                "Store royalty",
                "KU minus store",
            ],
            _scenario_rows(result),
        )
    )
    lines.extend(["", "Assumptions and limits", "----------------------"])
    lines.extend(f"- {note}" for note in report["notes"])
    return "\n".join(lines) + "\n"


def render_markdown(result: EstimateResult) -> str:
    """Render a Markdown report suitable for notes, issues, or a book bible."""

    report = build_report(result)
    lines = ["# Kindle Unlimited KENP Royalty Estimate", ""]
    for label, value in _summary_lines(result):
        lines.append(f"- **{label}:** {value}")
    lines.extend(["", "## Price comparison", ""])
    lines.extend(
        _markdown_table(
            [
                "List price",
                "Store royalty tier",
                "Store royalty",
                "Break-even read-through",
                "Full KU read minus store",
            ],
            _price_rows(result),
        )
    )
    lines.extend(["", "## Price and read-through scenarios", ""])
    lines.extend(
        _markdown_table(
            [
                "List price",
                "Read-through",
                "KU royalty per borrow",
                "Store royalty",
                "KU minus store",
            ],
            _scenario_rows(result),
        )
    )
    lines.extend(["", "## Assumptions and limits", ""])
    lines.extend(f"- {note}" for note in report["notes"])
    lines.extend(
        [
            "",
            (
                f"Generated by kenp-estimator {result.version}. Planning estimate "
                "only; not financial advice."
            ),
            "",
        ]
    )
    return "\n".join(lines)


def render_json(result: EstimateResult) -> str:
    """Render the full report as pretty-printed JSON with a trailing newline."""

    return json.dumps(
        build_report(result), indent=2, ensure_ascii=False, allow_nan=False
    ) + "\n"
