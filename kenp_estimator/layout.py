"""Layout assumptions used to turn manuscript formatting into page estimates.

The page model is deliberately simple and inspectable. It estimates a print-style
text block from trim size, margins, font metrics, line spacing, and an allowance
for paragraph and chapter whitespace. Kindle's actual KENPC is assigned by Amazon
from the ebook file, so this layout is used as a planning proxy (see estimator.py).
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

POINTS_PER_INCH = 72.0
BASE_LINE_HEIGHT = 1.2
AVG_CHARS_PER_WORD = 5.8

DEFAULT_TRIM = "6x9"
DEFAULT_FONT = "Georgia"
DEFAULT_FONT_SIZE_PT = 11.0
DEFAULT_LINE_SPACING = 1.15
DEFAULT_MARGIN_INSIDE_IN = 0.75
DEFAULT_MARGIN_OUTSIDE_IN = 0.5
DEFAULT_MARGIN_TOP_IN = 0.75
DEFAULT_MARGIN_BOTTOM_IN = 0.75
DEFAULT_HEADER_FOOTER_IN = 0.30
DEFAULT_FILL_RATIO = 0.90

# Average glyph width as a fraction of an em. These are planning estimates, not
# font-file measurements; they make font choice a visible, adjustable assumption.
FONT_WIDTH_FACTORS: dict[str, tuple[str, float]] = {
    "georgia": ("Georgia", 0.54),
    "garamond": ("Garamond", 0.50),
    "times new roman": ("Times New Roman", 0.50),
    "times": ("Times New Roman", 0.50),
    "palatino": ("Palatino", 0.53),
    "arial": ("Arial", 0.55),
    "helvetica": ("Helvetica", 0.54),
    "verdana": ("Verdana", 0.60),
    "courier new": ("Courier New", 0.60),
    "courier": ("Courier New", 0.60),
}

_TRIM_RE = re.compile(r"(\d+(?:\.\d+)?)\s*[x×]\s*(\d+(?:\.\d+)?)")


@dataclass(frozen=True)
class Formatting:
    """Print-style layout inputs for the page estimator."""

    trim: str = DEFAULT_TRIM
    font: str = DEFAULT_FONT
    font_size_pt: float = DEFAULT_FONT_SIZE_PT
    line_spacing: float = DEFAULT_LINE_SPACING
    margin_inside_in: float = DEFAULT_MARGIN_INSIDE_IN
    margin_outside_in: float = DEFAULT_MARGIN_OUTSIDE_IN
    margin_top_in: float = DEFAULT_MARGIN_TOP_IN
    margin_bottom_in: float = DEFAULT_MARGIN_BOTTOM_IN
    header_footer_in: float = DEFAULT_HEADER_FOOTER_IN
    fill_ratio: float = DEFAULT_FILL_RATIO


@dataclass(frozen=True)
class LayoutMetrics:
    """Derived layout values for one formatting profile."""

    trim: str
    trim_width_in: float
    trim_height_in: float
    font: str
    font_width_factor: float
    font_size_pt: float
    line_spacing: float
    margin_inside_in: float
    margin_outside_in: float
    margin_top_in: float
    margin_bottom_in: float
    header_footer_in: float
    fill_ratio: float
    usable_width_in: float
    usable_height_in: float
    chars_per_line: float
    lines_per_page: float
    words_per_print_page: float


def parse_trim(trim: str) -> tuple[float, float]:
    """Parse a trim such as ``5x8``, ``5.5 x 8.5``, or ``6×9`` into inches."""

    if not isinstance(trim, str):
        raise ValueError("trim must be text such as 5x8 or 6x9")
    match = _TRIM_RE.fullmatch(trim.strip().lower())
    if not match:
        raise ValueError(
            f"could not read trim {trim!r}; use width x height in inches, such as 5x8 or 5.5x8.5"
        )
    width = float(match.group(1))
    height = float(match.group(2))
    if not (3.0 <= width <= 9.0):
        raise ValueError("trim width must be between 3 and 9 inches")
    if not (4.0 <= height <= 12.0):
        raise ValueError("trim height must be between 4 and 12 inches")
    if height <= width:
        raise ValueError("trim height must be greater than width (portrait orientation)")
    return width, height


def _normalize_font_name(font: str) -> str:
    if not isinstance(font, str):
        raise ValueError("font must be a font name such as Georgia or Garamond")
    return " ".join(font.strip().lower().replace("_", " ").replace("-", " ").split())


def normalize_font(font: str) -> tuple[str, float]:
    """Return the canonical font name and glyph-width factor."""

    key = _normalize_font_name(font)
    if key not in FONT_WIDTH_FACTORS:
        supported = ", ".join(
            sorted({display for display, _ in FONT_WIDTH_FACTORS.values()})
        )
        raise ValueError(f"unsupported font {font!r}; choose one of: {supported}")
    return FONT_WIDTH_FACTORS[key]


def _number_in_range(name: str, value: float, low: float, high: float) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{name} must be a number")
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"{name} must be finite")
    if not (low <= number <= high):
        raise ValueError(f"{name} must be between {low:g} and {high:g}")
    return number


def layout_metrics(formatting: Formatting) -> LayoutMetrics:
    """Validate formatting and derive page-layout metrics."""

    width, height = parse_trim(formatting.trim)
    canonical_font, font_width_factor = normalize_font(formatting.font)
    font_size = _number_in_range("font size", formatting.font_size_pt, 6.0, 24.0)
    line_spacing = _number_in_range("line spacing", formatting.line_spacing, 0.8, 3.0)
    margin_inside = _number_in_range(
        "inside margin", formatting.margin_inside_in, 0.0, 3.0
    )
    margin_outside = _number_in_range(
        "outside margin", formatting.margin_outside_in, 0.0, 3.0
    )
    margin_top = _number_in_range("top margin", formatting.margin_top_in, 0.0, 3.0)
    margin_bottom = _number_in_range(
        "bottom margin", formatting.margin_bottom_in, 0.0, 3.0
    )
    header_footer = _number_in_range(
        "header/footer allowance", formatting.header_footer_in, 0.0, 1.5
    )
    fill_ratio = _number_in_range("fill ratio", formatting.fill_ratio, 0.5, 1.0)

    usable_width = width - margin_inside - margin_outside
    if usable_width <= 0:
        raise ValueError("inside and outside margins leave no width for text")

    usable_height = height - margin_top - margin_bottom - header_footer
    if usable_height <= 0:
        raise ValueError(
            "top, bottom, and header/footer allowances leave no height for text"
        )

    char_width_pt = font_size * font_width_factor
    line_height_pt = font_size * BASE_LINE_HEIGHT * line_spacing
    chars_per_line = (usable_width * POINTS_PER_INCH) / char_width_pt
    lines_per_page = (usable_height * POINTS_PER_INCH) / line_height_pt
    words_per_print_page = (
        chars_per_line * lines_per_page / AVG_CHARS_PER_WORD * fill_ratio
    )

    return LayoutMetrics(
        trim=f"{width:g}x{height:g}",
        trim_width_in=width,
        trim_height_in=height,
        font=canonical_font,
        font_width_factor=font_width_factor,
        font_size_pt=font_size,
        line_spacing=line_spacing,
        margin_inside_in=margin_inside,
        margin_outside_in=margin_outside,
        margin_top_in=margin_top,
        margin_bottom_in=margin_bottom,
        header_footer_in=header_footer,
        fill_ratio=fill_ratio,
        usable_width_in=usable_width,
        usable_height_in=usable_height,
        chars_per_line=chars_per_line,
        lines_per_page=lines_per_page,
        words_per_print_page=words_per_print_page,
    )


BASELINE_FORMATTING = Formatting()
BASELINE_WORDS_PER_PRINT_PAGE = layout_metrics(BASELINE_FORMATTING).words_per_print_page
