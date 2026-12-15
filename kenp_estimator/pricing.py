"""Royalty arithmetic for Kindle Unlimited page reads and ebook purchases."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

_SIX_PLACES = Decimal("0.000001")


@dataclass(frozen=True)
class PurchaseRoyalty:
    """Estimated KDP store royalty for one ebook sale."""

    amount: Decimal
    tier: str


@dataclass(frozen=True)
class PriceComparison:
    """Store royalty and break-even read-through for one list price."""

    list_price: Decimal
    purchase: PurchaseRoyalty
    breakeven_read_through: float | None
    breakeven_attainable: bool
    full_read_ku_minus_purchase: Decimal


@dataclass(frozen=True)
class Scenario:
    """KU and store royalties for one list price and read-through pair."""

    list_price: Decimal
    read_through: float
    purchase: PurchaseRoyalty
    ku_royalty: Decimal
    ku_minus_purchase: Decimal
    breakeven_read_through: float | None
    breakeven_attainable: bool


def percent_label(rate: Decimal) -> str:
    """Format a decimal fraction such as 0.70 as ``70%``."""

    value = (rate * Decimal(100)).normalize()
    return f"{value:f}%"


def purchase_royalty(
    price: Decimal,
    *,
    file_size_mb: Decimal,
    delivery_per_mb: Decimal,
    low_royalty_rate: Decimal,
    high_royalty_rate: Decimal,
    price_floor: Decimal,
    price_ceiling: Decimal,
) -> PurchaseRoyalty:
    """Estimate one store sale royalty using the configured KDP-style tiers.

    Inside the high-royalty price band, the high percentage applies and the
    per-MB delivery cost is subtracted. Outside that band, the low percentage
    applies with no delivery deduction. Royalties never go below zero.
    """

    if price_floor <= price <= price_ceiling:
        amount = price * high_royalty_rate - file_size_mb * delivery_per_mb
        tier = f"{percent_label(high_royalty_rate)} less delivery"
    else:
        amount = price * low_royalty_rate
        tier = percent_label(low_royalty_rate)
    return PurchaseRoyalty(amount=max(amount, Decimal(0)), tier=tier)


def breakeven_read_through(
    purchase_amount: Decimal,
    full_read_royalty: Decimal,
) -> float | None:
    """Return the read-through share needed for one KU borrow to match a sale."""

    if full_read_royalty <= 0:
        return None
    value = purchase_amount / full_read_royalty
    return float(value.quantize(_SIX_PLACES, rounding=ROUND_HALF_UP))


def _is_attainable(value: float | None) -> bool:
    return value is not None and 0.0 <= value <= 1.0


def build_price_comparison(
    prices: tuple[Decimal, ...],
    *,
    full_read_royalty: Decimal,
    file_size_mb: Decimal,
    delivery_per_mb: Decimal,
    low_royalty_rate: Decimal,
    high_royalty_rate: Decimal,
    price_floor: Decimal,
    price_ceiling: Decimal,
) -> tuple[PriceComparison, ...]:
    """Build one comparison row per list price."""

    rows: list[PriceComparison] = []
    for price in prices:
        purchase = purchase_royalty(
            price,
            file_size_mb=file_size_mb,
            delivery_per_mb=delivery_per_mb,
            low_royalty_rate=low_royalty_rate,
            high_royalty_rate=high_royalty_rate,
            price_floor=price_floor,
            price_ceiling=price_ceiling,
        )
        breakeven = breakeven_read_through(purchase.amount, full_read_royalty)
        rows.append(
            PriceComparison(
                list_price=price,
                purchase=purchase,
                breakeven_read_through=breakeven,
                breakeven_attainable=_is_attainable(breakeven),
                full_read_ku_minus_purchase=full_read_royalty - purchase.amount,
            )
        )
    return tuple(rows)


def build_scenarios(
    prices: tuple[Decimal, ...],
    read_throughs: tuple[float, ...],
    *,
    billable_kenp_pages: int,
    kenp_rate: Decimal,
    file_size_mb: Decimal,
    delivery_per_mb: Decimal,
    low_royalty_rate: Decimal,
    high_royalty_rate: Decimal,
    price_floor: Decimal,
    price_ceiling: Decimal,
) -> tuple[Scenario, ...]:
    """Build the full list-price by read-through scenario grid."""

    full_read_royalty = Decimal(billable_kenp_pages) * kenp_rate
    rows: list[Scenario] = []
    for price in prices:
        purchase = purchase_royalty(
            price,
            file_size_mb=file_size_mb,
            delivery_per_mb=delivery_per_mb,
            low_royalty_rate=low_royalty_rate,
            high_royalty_rate=high_royalty_rate,
            price_floor=price_floor,
            price_ceiling=price_ceiling,
        )
        breakeven = breakeven_read_through(purchase.amount, full_read_royalty)
        attainable = _is_attainable(breakeven)
        for read_through in read_throughs:
            ku_royalty = (
                Decimal(billable_kenp_pages)
                * Decimal(str(read_through))
                * kenp_rate
            )
            rows.append(
                Scenario(
                    list_price=price,
                    read_through=read_through,
                    purchase=purchase,
                    ku_royalty=ku_royalty,
                    ku_minus_purchase=ku_royalty - purchase.amount,
                    breakeven_read_through=breakeven,
                    breakeven_attainable=attainable,
                )
            )
    return tuple(rows)
