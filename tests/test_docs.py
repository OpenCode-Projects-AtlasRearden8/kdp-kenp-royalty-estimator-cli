from __future__ import annotations

import re
from pathlib import Path

from kenp_estimator.estimator import EstimateConfig, estimate_book
from kenp_estimator.layout import Formatting
from kenp_estimator.render import render_json, render_markdown, render_text

ROOT = Path(__file__).resolve().parents[1]
README = ROOT / "README.md"
LICENSE = ROOT / "LICENSE"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_readme_has_required_usage_and_credit():
    text = _read(README)
    assert "## Usage" in text
    assert "python3 -m kenp_estimator estimate --words 68000" in text
    assert "python3 -m kenp_estimator ask --words 68000" in text
    assert "python3 -m pytest" in text
    assert "Asdale Dynamics, LLC" in text
    assert "## Who this is for" in text
    assert "--kenp-cap" in text
    assert "### Exit codes" in text
    assert "not financial advice" in text.lower()
    assert "[MIT License](LICENSE)" in text


def test_readme_local_links_resolve():
    text = _read(README)
    targets = re.findall(r"\[[^\]]+\]\(([^)]+)\)", text)
    local_targets = [
        target
        for target in targets
        if not target.startswith(("http://", "https://", "#"))
    ]
    assert local_targets, "README should link to local project files"
    for target in local_targets:
        path_part = target.split("#", 1)[0]
        if not path_part:
            continue
        assert (ROOT / path_part).exists(), f"broken README link: {target}"


def test_readme_code_fences_are_balanced():
    text = _read(README)
    assert text.count("```") % 2 == 0
    assert text.count("```bash") >= 8


def test_readme_quick_estimate_excerpt_matches_current_output():
    text = _read(README)
    marker = "The command prints a report like this abridged excerpt:"
    assert marker in text
    section = text.split(marker, 1)[1]
    match = re.search(r"```text\n(.*?)```", section, re.DOTALL)
    assert match is not None
    excerpt = match.group(1).rstrip("\n")

    result = estimate_book(
        EstimateConfig(words=68000, formatting=Formatting(trim="5x8"))
    )
    output = render_text(result)
    for line in excerpt.splitlines():
        assert line in output, f"README excerpt is stale: {line!r}"


def test_license_is_mit_with_exact_copyright_line():
    text = _read(LICENSE)
    assert text.startswith("MIT License\n\n")
    lines = text.splitlines()
    assert lines[2] == "Copyright (c) 2026 Asdale Dynamics, LLC"
    assert "Permission is hereby granted" in text
    assert 'THE SOFTWARE IS PROVIDED "AS IS"' in text


def test_checked_in_examples_match_current_output():
    result = estimate_book(
        EstimateConfig(words=68000, formatting=Formatting(trim="5x8"))
    )
    assert _read(ROOT / "examples" / "sample-estimate.md") == render_markdown(result)
    assert _read(ROOT / "examples" / "sample-estimate.json") == render_json(result)


def test_idea_gate_file_has_required_lines():
    text = _read(ROOT / "idea.md")
    lines = text.splitlines()
    expected_prefixes = [
        "Problem: ",
        "Who: ",
        "Today: ",
        "Alternatives: ",
        "Why this wins: ",
    ]
    assert len(lines) == 6
    for line, prefix in zip(lines[:5], expected_prefixes, strict=True):
        assert line.startswith(prefix)
        assert len(line) > len(prefix) + 20
    assert lines[-1] == "VERDICT: BUILD"
