from __future__ import annotations

import json
from dataclasses import replace
from decimal import Decimal

from kenp_estimator.estimator import estimate_book
from kenp_estimator.layout import Formatting
from kenp_estimator.render import (
    build_report,
    format_breakeven,
    format_percent,
    format_rate,
    format_usd,
    render_json,
    render_markdown,
    render_text,
)


def test_format_usd_rounds_and_signs():
    assert format_usd(Decimal("1.872")) == "$1.87"
    assert format_usd(Decimal("1.785")) == "$1.79"
    assert format_usd(Decimal("-1.501")) == "-$1.50"
    assert format_usd(Decimal("-1.501"), signed=True) == "-$1.50"
    assert format_usd(Decimal("1.501"), signed=True) == "+$1.50"
    assert format_usd(Decimal("0")) == "$0.00"
    assert format_usd(Decimal("-0.0001"), signed=True) == "$0.00"
    assert format_usd(Decimal("1234.5")) == "$1,234.50"
    assert format_usd(Decimal("3.373"), places=3) == "$3.373"


def test_format_rate_shows_per_page_precision():
    assert format_rate(Decimal("0.0045")) == "$0.0045"
    assert format_rate(Decimal("0.004")) == "$0.0040"
    assert format_rate(Decimal("0.00425")) == "$0.00425"
    assert format_rate(Decimal("0.01")) == "$0.0100"
    assert format_rate(0.0045) == "$0.0045"
    assert format_rate(Decimal("0.00450000")) == "$0.0045"
    assert format_rate(Decimal("0.0000000001")) == "$0.0000000001"


def test_format_percent_and_breakeven():
    assert format_percent(0.7) == "70.0%"
    assert format_percent(0.7, places=0) == "70%"
    assert format_percent(0.185096) == "18.5%"
    assert format_breakeven(1.801816) == "180.2%"
    assert format_breakeven(None) == "n/a"


def test_build_report_has_expected_shape(sample_result):
    report = build_report(sample_result)
    assert report["tool"] == {"name": "kenp-estimator", "version": "1.0.0"}
    assert report["currency"] == "USD"
    assert "not financial advice" in report["disclaimer"]

    assumptions = report["assumptions"]
    assert assumptions["word_count"] == 68000
    assert assumptions["formatting"]["trim"] == "5x8"
    assert assumptions["formatting"]["font"] == "Georgia"
    assert assumptions["formatting"]["font_size_pt"] == 11.0
    assert assumptions["formatting"]["margins_in"] == {
        "inside": 0.75,
        "outside": 0.5,
        "top": 0.75,
        "bottom": 0.75,
    }
    assert assumptions["layout_model"]["words_per_print_page"] == 207.42
    assert assumptions["layout_model"]["baseline_words_per_print_page"] == 305.1
    assert assumptions["kenp_model"]["model"] == "layout_proxy"
    assert assumptions["kenp_model"]["words_per_kenp_page"] == 163.37
    assert assumptions["kenp_rate_usd"] == 0.0045
    assert assumptions["royalty_rules"]["delivery_cost_usd"] == 0.12
    assert assumptions["price_points_usd"] == [0.99, 2.99, 4.99, 5.99]
    assert assumptions["read_through_rates"] == [0.25, 0.5, 0.7, 1.0]

    estimate = report["estimate"]
    assert estimate["estimated_print_pages"] == 328
    assert estimate["estimated_kenp_pages"] == 416
    assert estimate["billable_kenp_pages"] == 416
    assert estimate["cap_applied"] is False
    assert estimate["full_read_royalty_usd"] == 1.872

    assert len(report["price_comparison"]) == 4
    assert report["price_comparison"][0] == {
        "list_price_usd": 0.99,
        "royalty_tier": "35%",
        "purchase_royalty_usd": 0.3465,
        "breakeven_read_through": 0.185096,
        "breakeven_attainable": True,
        "full_read_ku_minus_purchase_usd": 1.5255,
    }
    assert report["price_comparison"][1]["breakeven_attainable"] is False
    assert report["price_comparison"][1]["full_read_ku_minus_purchase_usd"] == -0.101

    assert len(report["scenarios"]) == 16
    assert report["scenarios"][0] == {
        "list_price_usd": 0.99,
        "read_through": 0.25,
        "ku_royalty_usd": 0.468,
        "purchase_royalty_usd": 0.3465,
        "ku_minus_purchase_usd": 0.1215,
        "breakeven_read_through": 0.185096,
        "breakeven_attainable": True,
    }
    assert len(report["notes"]) >= 8
    assert any("not financial advice" in note for note in report["notes"])
    assert any("not a live or guaranteed Amazon rate" in note for note in report["notes"])
    assert any("--words-per-kenp-page" in note for note in report["notes"])


def test_report_is_strict_json_serializable(sample_result):
    report = build_report(sample_result)
    encoded = json.dumps(report, allow_nan=False)
    assert json.loads(encoded) == report
    rendered = render_json(sample_result)
    assert rendered.endswith("\n")
    assert json.loads(rendered) == report


def test_text_render_contains_summary_tables_and_assumptions(sample_result):
    text = render_text(sample_result)
    assert text.startswith("KENP Royalty Estimate\n")
    assert text.endswith("\n")
    assert "Manuscript: 68,000 words" in text
    assert "Formatting: 5x8 in trim, Georgia 11pt, 1.15 line spacing" in text
    assert "Estimated print pages: 328" in text
    assert "Estimated KENPC: 416 KENP pages (layout-proxy model; 163.37 words per KENP page)" in text
    assert "Full-read KU royalty: $1.87" in text
    assert "Price comparison" in text
    assert "Price and read-through scenarios" in text
    assert "Assumptions and limits" in text
    assert "$0.99" in text and "$5.99" in text
    assert "18.5%" in text and "180.2%" in text
    assert "+$1.53" in text and "-$1.50" in text
    assert "70% less delivery" in text
    assert "not financial advice" in text
    assert "TODO" not in text
    assert "{" not in text


def test_markdown_render_has_headings_tables_and_footer(sample_result):
    markdown = render_markdown(sample_result)
    assert markdown.startswith("# Kindle Unlimited KENP Royalty Estimate\n")
    assert "- **Manuscript:** 68,000 words" in markdown
    assert "## Price comparison" in markdown
    assert "## Price and read-through scenarios" in markdown
    assert "## Assumptions and limits" in markdown
    assert "| List price | Store royalty tier | Store royalty |" in markdown
    assert "| ---: | ---: | ---: | ---: | ---: |" in markdown
    assert "| $0.99 | 35% | $0.35 | 18.5% | +$1.53 |" in markdown
    assert "| $4.99 | 70% | $1.31 | $3.37 | -$2.06 |" in markdown
    assert "- KENP rate: $0.0045 per page" in markdown
    assert "Generated by kenp-estimator 1.0.0. Planning estimate only; not financial advice." in markdown
    assert markdown.endswith("\n")
    assert "TODO" not in markdown


def test_canonical_font_name_appears_in_output(sample_config):
    from kenp_estimator.estimator import EstimateConfig

    result = estimate_book(
        EstimateConfig(
            words=68000, formatting=Formatting(trim="5x8", font="times")
        )
    )
    assert result.layout.font == "Times New Roman"
    assert "Times New Roman 11pt" in render_text(result)
    assert "Times New Roman" in render_markdown(result)


def test_override_model_notes_and_summary(sample_config):
    result = estimate_book(
        replace(sample_config, words_per_kenp_page_override=200.0)
    )
    report = build_report(result)
    assert report["assumptions"]["kenp_model"]["model"] == "override"
    assert report["assumptions"]["kenp_model"]["words_per_kenp_page_override"] == 200.0
    assert report["estimate"]["estimated_kenp_pages"] == 340
    assert report["estimate"]["full_read_royalty_usd"] == 1.53
    notes = "\n".join(report["notes"])
    assert "--words-per-kenp-page override" in notes
    assert "KENPC proxy" not in notes
    text = render_text(result)
    assert "Estimated KENPC: 340 KENP pages (word override; 200 words per KENP page)" in text
    assert "word override" in render_markdown(result)


def test_cap_applied_changes_notes_and_values(sample_config):
    result = estimate_book(replace(sample_config, words=1_000_000))
    report = build_report(result)
    assert report["estimate"]["estimated_kenp_pages"] == 6121
    assert report["estimate"]["billable_kenp_pages"] == 3000
    assert report["estimate"]["cap_applied"] is True
    assert report["estimate"]["full_read_royalty_usd"] == 13.5
    notes = "\n".join(report["notes"])
    assert "exceeds the 3,000-page cap" in notes
    text = render_text(result)
    assert "Billable KENP per borrow: 3,000 (cap 3,000 per title per customer; cap applied)" in text
    assert "Full-read KU royalty: $13.50" in text


def test_exact_cap_gets_its_own_note(sample_config):
    result = estimate_book(
        replace(sample_config, words=3000 * 187, words_per_kenp_page_override=187.0)
    )
    notes = "\n".join(build_report(result)["notes"])
    assert "at the 3,000-page per-title, per-customer cap" in notes
    assert "cap applied" not in notes


def test_custom_cap_appears_in_output(sample_config):
    result = estimate_book(replace(sample_config, kenp_cap=100))
    text = render_text(result)
    assert "Billable KENP per borrow: 100 (cap 100 per title per customer; cap applied)" in text
    assert "exceeds the 100-page cap" in text
    assert "$0.45" in text


def test_report_notes_include_custom_royalty_inputs(sample_config):
    result = estimate_book(
        replace(
            sample_config,
            kenp_rate=Decimal("0.005"),
            file_size_mb=Decimal("1.2"),
            delivery_per_mb=Decimal("0.10"),
        )
    )
    notes = "\n".join(build_report(result)["notes"])
    assert "$0.0050 per page" in notes
    assert "$0.10/MB delivery on a 1.2 MB file ($0.12 at this size)" in notes
    assert "68,000 words / 200 words per KENP page" not in notes
