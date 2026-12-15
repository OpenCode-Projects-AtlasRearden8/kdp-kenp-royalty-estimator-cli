from __future__ import annotations

import math

import pytest

from kenp_estimator.layout import (
    BASELINE_WORDS_PER_PRINT_PAGE,
    Formatting,
    layout_metrics,
    normalize_font,
    parse_trim,
)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("5x8", (5.0, 8.0)),
        ("5.5 x 8.5", (5.5, 8.5)),
        ("6×9", (6.0, 9.0)),
        (" 6 X 9 ", (6.0, 9.0)),
        ("8.5x11", (8.5, 11.0)),
    ],
)
def test_parse_trim_accepts_common_forms(text, expected):
    assert parse_trim(text) == expected


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("6by9", "could not read trim"),
        ("", "could not read trim"),
        ("2x8", "width must be between"),
        ("10x8", "width must be between"),
        ("5x3", "height must be between"),
        ("5x13", "height must be between"),
        ("8x6", "height must be greater"),
        ("6x6", "height must be greater"),
    ],
)
def test_parse_trim_rejects_bad_values(text, message):
    with pytest.raises(ValueError, match=message):
        parse_trim(text)


def test_parse_trim_rejects_non_text():
    with pytest.raises(ValueError, match="trim must be text"):
        parse_trim(69)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("alias", "canonical"),
    [
        ("Georgia", "Georgia"),
        ("  times  ", "Times New Roman"),
        ("TIMES_NEW_ROMAN", "Times New Roman"),
        ("courier-new", "Courier New"),
        ("garamond", "Garamond"),
        ("Helvetica", "Helvetica"),
    ],
)
def test_normalize_font_aliases(alias, canonical):
    name, factor = normalize_font(alias)
    assert name == canonical
    assert 0.45 <= factor <= 0.65


def test_normalize_font_rejects_unknown_name():
    with pytest.raises(ValueError, match="unsupported font"):
        normalize_font("Wingdings")


def test_default_layout_metrics_are_stable():
    metrics = layout_metrics(Formatting())
    assert metrics.trim == "6x9"
    assert metrics.font == "Georgia"
    assert metrics.usable_width_in == pytest.approx(4.75)
    assert metrics.usable_height_in == pytest.approx(7.2)
    assert metrics.chars_per_line == pytest.approx(342.0 / (11.0 * 0.54))
    assert metrics.lines_per_page == pytest.approx(518.4 / (11.0 * 1.2 * 1.15))
    assert metrics.words_per_print_page == pytest.approx(305.1036465)
    assert BASELINE_WORDS_PER_PRINT_PAGE == pytest.approx(
        metrics.words_per_print_page
    )
    assert math.isfinite(BASELINE_WORDS_PER_PRINT_PAGE)


def test_smaller_trim_reduces_words_per_page():
    wide = layout_metrics(Formatting(trim="6x9"))
    narrow = layout_metrics(Formatting(trim="5x8"))
    assert narrow.words_per_print_page < wide.words_per_print_page
    assert narrow.usable_width_in < wide.usable_width_in
    assert narrow.usable_height_in < wide.usable_height_in


def test_larger_font_and_looser_spacing_reduce_density():
    normal = layout_metrics(Formatting(trim="5x8"))
    large = layout_metrics(
        Formatting(trim="5x8", font_size_pt=14.0, line_spacing=1.5)
    )
    assert large.words_per_print_page < normal.words_per_print_page
    assert large.chars_per_line < normal.chars_per_line
    assert large.lines_per_page < normal.lines_per_page


def test_wider_font_reduces_density():
    georgia = layout_metrics(Formatting(trim="5x8", font="Georgia"))
    verdana = layout_metrics(Formatting(trim="5x8", font="Verdana"))
    assert verdana.words_per_print_page < georgia.words_per_print_page


@pytest.mark.parametrize(
    ("formatting", "message"),
    [
        (Formatting(trim="5x8", margin_inside_in=3.0, margin_outside_in=3.0), "no width"),
        (
            Formatting(
                trim="4x5",
                margin_inside_in=0.5,
                margin_outside_in=0.5,
                margin_top_in=3.0,
                margin_bottom_in=3.0,
            ),
            "no height",
        ),
        (Formatting(font_size_pt=5.0), "font size"),
        (Formatting(font_size_pt=25.0), "font size"),
        (Formatting(line_spacing=0.5), "line spacing"),
        (Formatting(line_spacing=3.5), "line spacing"),
        (Formatting(fill_ratio=0.4), "fill ratio"),
        (Formatting(fill_ratio=1.2), "fill ratio"),
        (Formatting(header_footer_in=2.0), "header/footer"),
        (Formatting(margin_inside_in=-0.1), "inside margin"),
        (Formatting(font_size_pt=float("nan")), "finite"),
        (Formatting(font_size_pt=float("inf")), "finite"),
    ],
)
def test_layout_metrics_reject_invalid_formatting(formatting, message):
    with pytest.raises(ValueError, match=message):
        layout_metrics(formatting)


def test_layout_accepts_custom_trim_and_minimum_valid_options():
    metrics = layout_metrics(
        Formatting(
            trim="5.5x8.5",
            font="Garamond",
            font_size_pt=6.0,
            line_spacing=0.8,
            margin_inside_in=0.0,
            margin_outside_in=0.0,
            margin_top_in=0.0,
            margin_bottom_in=0.0,
            header_footer_in=0.0,
            fill_ratio=1.0,
        )
    )
    assert metrics.trim == "5.5x8.5"
    assert metrics.font == "Garamond"
    assert metrics.words_per_print_page > 0
