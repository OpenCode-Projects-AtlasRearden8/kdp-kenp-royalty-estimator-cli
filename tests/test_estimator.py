from __future__ import annotations

from dataclasses import replace
from decimal import Decimal

import pytest

from kenp_estimator.estimator import EstimateConfig, estimate_book
from kenp_estimator.layout import Formatting


def test_sample_estimate_matches_pinned_values(sample_config, sample_result):
    result = sample_result
    assert result.config == sample_config
    assert result.version == "1.0.0"
    assert result.kenp_model == "layout_proxy"
    assert result.estimated_print_pages == 328
    assert result.estimated_kenp_pages == 416
    assert result.billable_kenp_pages == 416
    assert result.cap_applied is False
    assert result.words_per_kenp_page == pytest.approx(163.3730829)
    assert result.full_read_royalty == Decimal("1.8720")
    assert len(result.price_comparison) == 4
    assert len(result.scenarios) == 16


def test_smaller_trim_produces_more_print_pages_and_kenp(sample_config):
    wide = estimate_book(replace(sample_config, formatting=Formatting(trim="6x9")))
    narrow = estimate_book(sample_config)

    assert wide.estimated_print_pages < narrow.estimated_print_pages
    assert wide.estimated_kenp_pages < narrow.estimated_kenp_pages
    assert wide.full_read_royalty < narrow.full_read_royalty
    assert wide.price_comparison[0].breakeven_read_through > (
        narrow.price_comparison[0].breakeven_read_through
    )
    assert narrow.estimated_kenp_pages == 416


def test_larger_font_and_looser_spacing_increase_kenp(sample_config):
    normal = estimate_book(sample_config)
    large = estimate_book(
        replace(
            sample_config,
            formatting=Formatting(
                trim="5x8", font_size_pt=14.0, line_spacing=1.5
            ),
        )
    )
    assert large.estimated_print_pages > normal.estimated_print_pages
    assert large.estimated_kenp_pages > normal.estimated_kenp_pages
    assert large.full_read_royalty > normal.full_read_royalty


def test_zero_sensitivity_gives_normalized_word_count(sample_config):
    result = estimate_book(replace(sample_config, formatting_sensitivity=0.0))
    assert result.words_per_kenp_page == pytest.approx(187.0)
    assert result.estimated_kenp_pages == 364
    assert result.full_read_royalty == Decimal("1.6380")


def test_words_per_kenp_page_override_bypasses_layout_proxy(sample_config):
    result = estimate_book(
        replace(sample_config, words_per_kenp_page_override=200.0)
    )
    assert result.kenp_model == "override"
    assert result.words_per_kenp_page == 200.0
    assert result.estimated_kenp_pages == 340
    assert result.billable_kenp_pages == 340
    assert result.full_read_royalty == Decimal("1.5300")
    assert result.estimated_print_pages == 328


def test_kenp_cap_reduces_billable_pages_for_huge_manuscript(sample_config):
    result = estimate_book(replace(sample_config, words=1_000_000))
    assert result.estimated_print_pages == 4822
    assert result.estimated_kenp_pages == 6121
    assert result.billable_kenp_pages == 3000
    assert result.cap_applied is True
    assert result.full_read_royalty == Decimal("13.5000")
    full_read_rows = [
        row for row in result.scenarios if row.read_through == 1.0
    ]
    assert all(row.ku_royalty == Decimal("13.5000") for row in full_read_rows)


def test_exact_cap_is_not_flagged_as_capped():
    result = estimate_book(
        EstimateConfig(words=561000, words_per_kenp_page_override=187.0)
    )
    assert result.estimated_kenp_pages == 3000
    assert result.billable_kenp_pages == 3000
    assert result.cap_applied is False
    assert result.full_read_royalty == Decimal("13.5000")


def test_custom_cap_and_custom_rate(sample_config):
    result = estimate_book(
        replace(sample_config, kenp_cap=100, kenp_rate=Decimal("0.005"))
    )
    assert result.billable_kenp_pages == 100
    assert result.cap_applied is True
    assert result.full_read_royalty == Decimal("0.500")


def test_royalty_scales_with_rate(sample_config):
    low = estimate_book(replace(sample_config, kenp_rate=Decimal("0.004")))
    high = estimate_book(replace(sample_config, kenp_rate=Decimal("0.008")))
    assert high.full_read_royalty == low.full_read_royalty * 2
    assert high.scenarios[0].ku_royalty == low.scenarios[0].ku_royalty * 2


def test_custom_prices_and_read_throughs_drive_scenarios(sample_config):
    result = estimate_book(
        replace(
            sample_config,
            prices=(Decimal("1.99"), Decimal("4.99")),
            read_throughs=(0.5, 0.7),
        )
    )
    assert len(result.price_comparison) == 2
    assert len(result.scenarios) == 4
    assert result.price_comparison[0].purchase.amount == Decimal("0.6965")
    assert result.price_comparison[0].purchase.tier == "35%"
    assert result.price_comparison[1].purchase.amount == Decimal("3.3730")
    assert result.scenarios[0].read_through == 0.5
    assert result.scenarios[1].read_through == 0.7
    assert result.scenarios[2].list_price == Decimal("4.99")
    assert result.scenarios[2].ku_royalty == Decimal("0.93600")


def test_zero_delivery_cost_changes_high_band_royalty(sample_config):
    result = estimate_book(
        replace(sample_config, delivery_per_mb=Decimal("0"), file_size_mb=Decimal("9"))
    )
    assert result.price_comparison[1].purchase.amount == Decimal("2.093")
    assert result.price_comparison[2].purchase.amount == Decimal("3.493")


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"words": 0}, "word count must be at least 1"),
        ({"words": -5}, "word count must be at least 1"),
        ({"words": True}, "word count must be a whole number"),
        ({"words": 100_000_001}, "word count must be at most"),
        ({"kenp_rate": Decimal("0")}, "KENP rate must be greater than 0"),
        ({"kenp_rate": Decimal("-0.001")}, "KENP rate must be greater than 0"),
        ({"kenp_rate": Decimal("NaN")}, "KENP rate must be finite"),
        ({"kenp_rate": Decimal("1001")}, "KENP rate must be at most"),
        ({"file_size_mb": Decimal("-1")}, "file size"),
        ({"file_size_mb": Decimal("100001")}, "file size must be at most"),
        ({"delivery_per_mb": Decimal("-1")}, "delivery per MB"),
        ({"delivery_per_mb": Decimal("10001")}, "delivery per MB must be at most"),
        ({"low_royalty_rate": Decimal("0.8")}, "high royalty rate"),
        ({"high_royalty_rate": Decimal("1.1")}, "high royalty rate"),
        ({"price_floor": Decimal("10"), "price_ceiling": Decimal("9.99")}, "price ceiling"),
        ({"prices": ()}, "at least one list price"),
        ({"prices": (Decimal("-0.01"),)}, "list price"),
        ({"prices": (Decimal("4.99"), Decimal("NaN"))}, "list price must be finite"),
        ({"prices": (Decimal("1000001"),)}, "list price must be at most"),
        ({"read_throughs": ()}, "at least one read-through"),
        ({"read_throughs": (0.5, 1.1)}, "read-through values must be between 0 and 1"),
        ({"read_throughs": (-0.1,)}, "read-through values must be between 0 and 1"),
        ({"read_throughs": (float("nan"),)}, "read-through values must be between 0 and 1"),
        ({"kenp_base_words_per_page": 0}, "base words per KENP page"),
        ({"formatting_sensitivity": -0.1}, "formatting sensitivity"),
        ({"formatting_sensitivity": 1.1}, "formatting sensitivity"),
        ({"words_per_kenp_page_override": 0}, "override"),
        ({"kenp_cap": 0}, "KENP cap must be at least 1"),
        ({"kenp_cap": True}, "KENP cap must be a whole number"),
        ({"kenp_cap": 1_000_001}, "KENP cap must be at most"),
        ({"formatting": Formatting(trim="5x5")}, "trim height must be greater"),
    ],
)
def test_invalid_configs_are_rejected(sample_config, changes, message):
    with pytest.raises(ValueError, match=message):
        estimate_book(replace(sample_config, **changes))


def test_estimate_does_not_mutate_config(sample_config):
    before = replace(sample_config)
    estimate_book(sample_config)
    assert sample_config == before
