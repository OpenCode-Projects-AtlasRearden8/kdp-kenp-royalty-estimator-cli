"""Core estimation engine for Kindle Unlimited page-read royalties."""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal

from . import __version__
from .layout import (
    BASELINE_WORDS_PER_PRINT_PAGE,
    Formatting,
    LayoutMetrics,
    layout_metrics,
)
from .pricing import (
    PriceComparison,
    Scenario,
    build_price_comparison,
    build_scenarios,
)

DEFAULT_KENP_RATE = Decimal("0.0045")
DEFAULT_PRICES = (Decimal("0.99"), Decimal("2.99"), Decimal("4.99"), Decimal("5.99"))
DEFAULT_READ_THROUGHS = (0.25, 0.50, 0.70, 1.00)
DEFAULT_FILE_SIZE_MB = Decimal("0.8")
DEFAULT_DELIVERY_PER_MB = Decimal("0.15")
DEFAULT_LOW_ROYALTY_RATE = Decimal("0.35")
DEFAULT_HIGH_ROYALTY_RATE = Decimal("0.70")
DEFAULT_PRICE_FLOOR = Decimal("2.99")
DEFAULT_PRICE_CEILING = Decimal("9.99")
DEFAULT_KENP_BASE_WORDS_PER_PAGE = 187.0
DEFAULT_FORMATTING_SENSITIVITY = 0.35
DEFAULT_KENP_CAP = 3000

_ONE = Decimal(1)
_SIX_PLACES = Decimal("0.000001")


@dataclass(frozen=True)
class EstimateConfig:
    """All user-visible inputs to one estimate."""

    words: int
    formatting: Formatting = field(default_factory=Formatting)
    kenp_rate: Decimal = DEFAULT_KENP_RATE
    prices: tuple[Decimal, ...] = DEFAULT_PRICES
    read_throughs: tuple[float, ...] = DEFAULT_READ_THROUGHS
    file_size_mb: Decimal = DEFAULT_FILE_SIZE_MB
    delivery_per_mb: Decimal = DEFAULT_DELIVERY_PER_MB
    low_royalty_rate: Decimal = DEFAULT_LOW_ROYALTY_RATE
    high_royalty_rate: Decimal = DEFAULT_HIGH_ROYALTY_RATE
    price_floor: Decimal = DEFAULT_PRICE_FLOOR
    price_ceiling: Decimal = DEFAULT_PRICE_CEILING
    kenp_base_words_per_page: float = DEFAULT_KENP_BASE_WORDS_PER_PAGE
    formatting_sensitivity: float = DEFAULT_FORMATTING_SENSITIVITY
    words_per_kenp_page_override: float | None = None
    kenp_cap: int = DEFAULT_KENP_CAP


@dataclass(frozen=True)
class EstimateResult:
    """Derived estimate, price comparison, and full scenario grid."""

    config: EstimateConfig
    layout: LayoutMetrics
    kenp_model: str
    words_per_kenp_page: float
    estimated_print_pages: int
    estimated_kenp_pages: int
    billable_kenp_pages: int
    cap_applied: bool
    full_read_royalty: Decimal
    price_comparison: tuple[PriceComparison, ...]
    scenarios: tuple[Scenario, ...]
    version: str = __version__


def _check_decimal(
    name: str,
    value: Decimal,
    *,
    minimum: Decimal | None = None,
    maximum: Decimal | None = None,
    exclusive_minimum: bool = False,
) -> Decimal:
    if not isinstance(value, Decimal):
        raise ValueError(f"{name} must be a Decimal value")
    if not value.is_finite():
        raise ValueError(f"{name} must be finite")
    if minimum is not None:
        if exclusive_minimum and value <= minimum:
            raise ValueError(f"{name} must be greater than {minimum}")
        if not exclusive_minimum and value < minimum:
            raise ValueError(f"{name} must be at least {minimum}")
    if maximum is not None and value > maximum:
        raise ValueError(f"{name} must be at most {maximum}")
    return value


def _check_float(
    name: str,
    value: float,
    *,
    low: float,
    high: float,
) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number")
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite")
    if not (low <= number <= high):
        raise ValueError(f"{name} must be between {low:g} and {high:g}")
    return number


def validate_config(config: EstimateConfig) -> None:
    """Raise ValueError when any config value is outside its useful range."""

    if isinstance(config.words, bool) or not isinstance(config.words, int):
        raise ValueError("word count must be a whole number")
    if config.words < 1:
        raise ValueError("word count must be at least 1")
    if config.words > 100_000_000:
        raise ValueError("word count must be at most 100,000,000")

    _check_decimal(
        "KENP rate",
        config.kenp_rate,
        minimum=Decimal(0),
        maximum=Decimal("1000"),
        exclusive_minimum=True,
    )
    _check_decimal(
        "file size",
        config.file_size_mb,
        minimum=Decimal(0),
        maximum=Decimal("100000"),
    )
    _check_decimal(
        "delivery per MB",
        config.delivery_per_mb,
        minimum=Decimal(0),
        maximum=Decimal("10000"),
    )
    _check_decimal(
        "low royalty rate",
        config.low_royalty_rate,
        minimum=Decimal(0),
        maximum=_ONE,
    )
    _check_decimal(
        "high royalty rate",
        config.high_royalty_rate,
        minimum=config.low_royalty_rate,
        maximum=_ONE,
    )
    _check_decimal(
        "70% price floor",
        config.price_floor,
        minimum=Decimal(0),
        maximum=Decimal("1000000"),
    )
    _check_decimal(
        "70% price ceiling",
        config.price_ceiling,
        minimum=config.price_floor,
        maximum=Decimal("1000000"),
    )

    if not config.prices:
        raise ValueError("at least one list price is required")
    for price in config.prices:
        _check_decimal(
            "list price",
            price,
            minimum=Decimal(0),
            maximum=Decimal("1000000"),
        )

    if not config.read_throughs:
        raise ValueError("at least one read-through value is required")
    for value in config.read_throughs:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError("read-through values must be numbers")
        number = float(value)
        if not math.isfinite(number) or not (0.0 <= number <= 1.0):
            raise ValueError("read-through values must be between 0 and 1")

    _check_float(
        "base words per KENP page",
        config.kenp_base_words_per_page,
        low=1.0,
        high=2000.0,
    )
    _check_float(
        "formatting sensitivity",
        config.formatting_sensitivity,
        low=0.0,
        high=1.0,
    )
    if config.words_per_kenp_page_override is not None:
        _check_float(
            "words per KENP page override",
            config.words_per_kenp_page_override,
            low=1.0,
            high=2000.0,
        )
    if isinstance(config.kenp_cap, bool) or not isinstance(config.kenp_cap, int):
        raise ValueError("KENP cap must be a whole number")
    if config.kenp_cap < 1:
        raise ValueError("KENP cap must be at least 1")
    if config.kenp_cap > 1_000_000:
        raise ValueError("KENP cap must be at most 1,000,000")

    layout_metrics(config.formatting)


def estimate_book(config: EstimateConfig) -> EstimateResult:
    """Validate inputs and estimate pages, KU payouts, and price scenarios."""

    validate_config(config)
    layout = layout_metrics(config.formatting)

    if config.words_per_kenp_page_override is not None:
        words_per_kenp_page = float(config.words_per_kenp_page_override)
        kenp_model = "override"
    else:
        density_ratio = layout.words_per_print_page / BASELINE_WORDS_PER_PRINT_PAGE
        words_per_kenp_page = config.kenp_base_words_per_page * (
            density_ratio ** config.formatting_sensitivity
        )
        kenp_model = "layout_proxy"

    print_pages = int(
        (Decimal(config.words) / Decimal(str(layout.words_per_print_page))).quantize(
            _ONE, rounding=ROUND_CEILING
        )
    )
    estimated_print_pages = max(1, print_pages)

    kenp_pages = int(
        (Decimal(config.words) / Decimal(str(words_per_kenp_page))).quantize(
            _ONE, rounding=ROUND_HALF_UP
        )
    )
    estimated_kenp_pages = max(1, kenp_pages)
    billable_kenp_pages = min(estimated_kenp_pages, config.kenp_cap)
    full_read_royalty = Decimal(billable_kenp_pages) * config.kenp_rate
    read_throughs = tuple(float(value) for value in config.read_throughs)

    common = {
        "full_read_royalty": full_read_royalty,
        "file_size_mb": config.file_size_mb,
        "delivery_per_mb": config.delivery_per_mb,
        "low_royalty_rate": config.low_royalty_rate,
        "high_royalty_rate": config.high_royalty_rate,
        "price_floor": config.price_floor,
        "price_ceiling": config.price_ceiling,
    }
    price_comparison = build_price_comparison(config.prices, **common)
    scenarios = build_scenarios(
        config.prices,
        read_throughs,
        billable_kenp_pages=billable_kenp_pages,
        kenp_rate=config.kenp_rate,
        file_size_mb=config.file_size_mb,
        delivery_per_mb=config.delivery_per_mb,
        low_royalty_rate=config.low_royalty_rate,
        high_royalty_rate=config.high_royalty_rate,
        price_floor=config.price_floor,
        price_ceiling=config.price_ceiling,
    )

    return EstimateResult(
        config=config,
        layout=layout,
        kenp_model=kenp_model,
        words_per_kenp_page=words_per_kenp_page,
        estimated_print_pages=estimated_print_pages,
        estimated_kenp_pages=estimated_kenp_pages,
        billable_kenp_pages=billable_kenp_pages,
        cap_applied=estimated_kenp_pages > config.kenp_cap,
        full_read_royalty=full_read_royalty,
        price_comparison=price_comparison,
        scenarios=scenarios,
    )


def money_float(value: Decimal) -> float:
    """Round a Decimal money amount to six places for stable JSON output."""

    return float(value.quantize(_SIX_PLACES, rounding=ROUND_HALF_UP))
