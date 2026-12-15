from __future__ import annotations

from decimal import Decimal

import pytest

from kenp_estimator.estimator import (
    DEFAULT_HIGH_ROYALTY_RATE,
    DEFAULT_LOW_ROYALTY_RATE,
    DEFAULT_PRICE_CEILING,
    DEFAULT_PRICE_FLOOR,
)
from kenp_estimator.pricing import (
    breakeven_read_through,
    build_price_comparison,
    build_scenarios,
    percent_label,
    purchase_royalty,
)

D = Decimal


def make_purchase(
    price: str,
    *,
    file_size_mb: str = "0.8",
    delivery_per_mb: str = "0.15",
    low_rate: str = "0.35",
    high_rate: str = "0.70",
    floor: str = "2.99",
    ceiling: str = "9.99",
):
    return purchase_royalty(
        D(price),
        file_size_mb=D(file_size_mb),
        delivery_per_mb=D(delivery_per_mb),
        low_royalty_rate=D(low_rate),
        high_royalty_rate=D(high_rate),
        price_floor=D(floor),
        price_ceiling=D(ceiling),
    )


@pytest.mark.parametrize(
    ("price", "expected"),
    [
        ("0.99", "0.3465"),
        ("1.99", "0.6965"),
        ("2.98", "1.043"),
        ("10.00", "3.500"),
        ("0.00", "0"),
    ],
)
def test_purchase_royalty_below_or_above_high_band(price, expected):
    result = make_purchase(price)
    assert result.amount == D(expected)
    assert result.tier == "35%"


@pytest.mark.parametrize(
    ("price", "expected"),
    [
        ("2.99", "1.973"),
        ("4.99", "3.373"),
        ("9.99", "6.873"),
    ],
)
def test_purchase_royalty_inside_high_band_includes_delivery(price, expected):
    result = make_purchase(price)
    assert result.amount == D(expected)
    assert result.tier == "70% less delivery"


def test_purchase_royalty_band_boundaries_and_custom_tiers():
    assert make_purchase("2.99").tier == "70% less delivery"
    assert make_purchase("9.99").tier == "70% less delivery"
    assert make_purchase("2.989").tier == "35%"
    assert make_purchase("9.991").tier == "35%"

    custom = make_purchase(
        "9.99",
        file_size_mb="2.5",
        delivery_per_mb="0.10",
        low_rate="0.30",
        high_rate="0.65",
        floor="2.00",
        ceiling="12.00",
    )
    assert custom.amount == D("9.99") * D("0.65") - D("2.5") * D("0.10")
    assert custom.tier == "65% less delivery"


def test_purchase_royalty_never_negative():
    result = make_purchase("2.99", file_size_mb="100", delivery_per_mb="0.15")
    assert result.amount == D("0")
    assert result.tier == "70% less delivery"


def test_zero_delivery_keeps_full_high_royalty():
    result = make_purchase("4.99", file_size_mb="12.5", delivery_per_mb="0")
    assert result.amount == D("4.99") * D("0.70")


def test_breakeven_read_through_rounds_and_handles_zero_payout():
    assert breakeven_read_through(D("0.3465"), D("1.872")) == pytest.approx(0.185096)
    assert breakeven_read_through(D("0"), D("1.872")) == 0.0
    assert breakeven_read_through(D("1"), D("0")) is None
    assert breakeven_read_through(D("1"), D("-1")) is None


def test_percent_label_formats_decimals():
    assert percent_label(D("0.70")) == "70%"
    assert percent_label(D("0.35")) == "35%"
    assert percent_label(D("0.333")) == "33.3%"


def test_build_price_comparison_rows():
    rows = build_price_comparison(
        (D("0.99"), D("2.99"), D("4.99"), D("5.99")),
        full_read_royalty=D("1.872"),
        file_size_mb=D("0.8"),
        delivery_per_mb=D("0.15"),
        low_royalty_rate=DEFAULT_LOW_ROYALTY_RATE,
        high_royalty_rate=DEFAULT_HIGH_ROYALTY_RATE,
        price_floor=DEFAULT_PRICE_FLOOR,
        price_ceiling=DEFAULT_PRICE_CEILING,
    )
    assert [row.list_price for row in rows] == [D("0.99"), D("2.99"), D("4.99"), D("5.99")]
    assert rows[0].purchase.amount == D("0.3465")
    assert rows[0].breakeven_read_through == pytest.approx(0.185096)
    assert rows[0].breakeven_attainable is True
    assert rows[0].full_read_ku_minus_purchase == D("1.5255")

    assert rows[1].purchase.amount == D("1.9730")
    assert rows[1].breakeven_read_through == pytest.approx(1.053953)
    assert rows[1].breakeven_attainable is False
    assert rows[1].full_read_ku_minus_purchase == D("-0.1010")


def test_build_scenarios_orders_price_then_read_through():
    rows = build_scenarios(
        (D("0.99"), D("4.99")),
        (0.25, 0.70),
        billable_kenp_pages=416,
        kenp_rate=D("0.0045"),
        file_size_mb=D("0.8"),
        delivery_per_mb=D("0.15"),
        low_royalty_rate=DEFAULT_LOW_ROYALTY_RATE,
        high_royalty_rate=DEFAULT_HIGH_ROYALTY_RATE,
        price_floor=DEFAULT_PRICE_FLOOR,
        price_ceiling=DEFAULT_PRICE_CEILING,
    )
    assert [(row.list_price, row.read_through) for row in rows] == [
        (D("0.99"), 0.25),
        (D("0.99"), 0.70),
        (D("4.99"), 0.25),
        (D("4.99"), 0.70),
    ]
    first = rows[0]
    assert first.purchase.amount == D("0.3465")
    assert first.ku_royalty == D("0.468000")
    assert first.ku_minus_purchase == D("0.121500")

    last = rows[-1]
    assert last.purchase.amount == D("3.3730")
    assert last.ku_royalty == D("1.31040")
    assert last.ku_minus_purchase == D("-2.06260")
    assert last.breakeven_read_through == pytest.approx(1.801816)
    assert last.breakeven_attainable is False


def test_build_scenarios_respects_billable_page_cap_input():
    rows = build_scenarios(
        (D("4.99"),),
        (0.5, 1.0),
        billable_kenp_pages=3000,
        kenp_rate=D("0.0045"),
        file_size_mb=D("0.8"),
        delivery_per_mb=D("0.15"),
        low_royalty_rate=DEFAULT_LOW_ROYALTY_RATE,
        high_royalty_rate=DEFAULT_HIGH_ROYALTY_RATE,
        price_floor=DEFAULT_PRICE_FLOOR,
        price_ceiling=DEFAULT_PRICE_CEILING,
    )
    assert rows[0].ku_royalty == D("6.75000")
    assert rows[1].ku_royalty == D("13.5000")
    assert rows[1].ku_minus_purchase == D("10.1270")
