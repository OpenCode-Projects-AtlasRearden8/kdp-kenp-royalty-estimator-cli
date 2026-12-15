# STATUS

## What was built

A complete, local-first Python CLI named **KENP Royalty Estimator** (version 1.0.0) for indie authors. It estimates Kindle Unlimited KENP page-read royalties from manuscript word count, print-style formatting, and a configurable per-page rate.

The project includes:

- `kenp_estimator/` package with a layout model, store and KU royalty math, scenario generation, text/Markdown/JSON rendering, optional OpenAI-compatible model questions, and an argparse CLI.
- Print-page estimation from trim size, font, font size, line spacing, and four margins.
- A damped layout proxy for KENPC with a normalized-rule option, a words-per-KENP-page override, and a configurable 3,000-page payout cap (`--kenp-cap`).
- Price comparison across the 35% and 70% store royalty bands, including configurable delivery cost, plus a list-price by read-through scenario grid and break-even read-through.
- Plain-text output with an assumptions and limits section.
- Markdown and JSON exports with real generated examples in `examples/`.
- Optional `ask` command for a local Ollama or other OpenAI-compatible chat completions endpoint. Only numeric estimate details are sent. API keys, if needed, are read from a named environment variable and never written to disk.
- 186 pytest tests, all offline, including a documentation test that keeps the README quick-start output in sync with the renderer.
- README with copy-paste usage, a "Who this is for" section, formula explanations, exit codes, privacy notes, limits, development setup, and Asdale Dynamics, LLC credit.
- MIT LICENSE with the required copyright line.
- `idea.md` quality-gate rationale and this STATUS file.

A `.gitignore` covers local env files, keys, caches, build output, and report folders. No network publishing, remote repositories, workflows, secrets, or personal data were added.

## How to run it

From the project root, with Python 3.10 or newer:

```bash
python3 -m kenp_estimator --version
python3 -m kenp_estimator estimate --words 68000 --trim 5x8 --rate 0.0045
```

Export Markdown and JSON:

```bash
python3 -m kenp_estimator estimate \
  --words 68000 \
  --trim 5x8 \
  --rate 0.0045 \
  --prices 0.99,2.99,4.99,5.99 \
  --read-through 25%,50%,70%,100% \
  --markdown reports/estimate.md \
  --json reports/estimate.json
```

Use a known KENPC-derived words-per-page value:

```bash
python3 -m kenp_estimator estimate --words 68000 --trim 5x8 --words-per-kenp-page 173.9 --json reports/known-length.json
```

Change the per-title, per-customer cap if needed:

```bash
python3 -m kenp_estimator estimate --words 68000 --trim 5x8 --kenp-cap 3000
```

Ask a local Ollama model for plain-English pricing questions:

```bash
ollama pull llama3.2
python3 -m kenp_estimator ask --words 68000 --trim 5x8 --rate 0.0045
```

Optional editable install:

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -e .
kenp-estimator --version
```

Run the tests:

```bash
python3 -m pytest
```

## Verification results

Final verification completed successfully:

- `python3 -m pytest` — **186 passed** in about 0.3 seconds. Tests use mocks for every HTTP call; no Ollama, Amazon, or other network service is required.
- `ruff check .` — **All checks passed** with the project's configured lint rules.
- `mypy kenp_estimator --ignore-missing-imports` — **Success: no issues found in 8 source files**.
- Editable package install in an isolated virtual environment with `--no-build-isolation --no-deps` — succeeded; the installed `kenp-estimator --version` command returned `kenp-estimator 1.0.0`.
- Clean sdist and wheel build with `python3 -m build --no-isolation` — succeeded without license-metadata warnings. The wheel contains the package modules, LICENSE, entry point, and `test`/`dev` extras; the sdist also includes the tests. The wheel was installed into a fresh virtual environment and its console script ran a capped estimate successfully.
- README command checks — quick estimate, full export command, known KENPC override, normalized sensitivity override, custom KENP cap, and both help commands ran successfully. A docs test confirms the README quick-start excerpt still matches real renderer output. Regenerated exports matched the checked-in examples byte for byte.
- Local mock OpenAI-compatible HTTP server — the `ask` command completed end to end, sent only numeric estimate data, used the requested model, and printed five returned questions. No Authorization header was sent when no key was configured.
- Default `ask` without a running Ollama server — exited 1 with a clear "could not reach model endpoint" message that suggests `ollama serve` and `ollama pull llama3.2`, with no traceback.
- Input validation and export failures were exercised by the test suite and return documented exit codes without tracebacks.

## Known gaps

- **KENPC is a planning heuristic.** Amazon assigns the real KENPC from the ebook file and does not publish its exact formula. The layout proxy is damped and deliberately approximate. Use `--formatting-sensitivity 0` for a normalized 187-words-per-page rule, or `--words-per-kenp-page` once KDP reports a real KENPC.
- **Default rates and delivery inputs are illustrative.** The default `$0.0045` KENP rate, `$0.15/MB` delivery deduction, `0.8 MB` file size, royalty tiers, price band, and 3,000-page cap are planning assumptions modeled on commonly cited US KDP terms. They are not live quotes and can change.
- **No manuscript file parsing.** The tool uses the supplied word count and layout inputs. It does not read EPUB, DOCX, or PDF files, and it does not account for images, charts, tables, blank pages, front matter, or unusual chapter designs.
- **No demand forecast.** It does not predict borrows, sales, read-through, reviews, advertising results, taxes, or net author income. It compares per-borrow and per-sale payouts under the supplied assumptions.
- **US marketplace only.** This release does not model other marketplaces, currency conversion, VAT, or marketplace-specific delivery rates.
- **Limited configuration surface.** The low/high royalty rates and high-royalty price band are configurable through the Python API but not as dedicated CLI flags. Header/footer allowance and fill ratio are also Python-API settings; the KENP cap is available through `--kenp-cap`.
- **Optional model depends on your endpoint.** The `ask` command needs a running local model or another compatible endpoint. Model responses are unverified brainstorming questions, not forecasts or advice. Use HTTPS for non-local endpoints.
- **Python version coverage.** The package declares Python 3.10 or newer, but final verification in this environment ran on Python 3.13.5 because no other interpreter was installed.
- **Not financial advice.** This is an independent planning tool, not financial, tax, or legal advice, and it is not affiliated with Amazon or KDP.
