# KENP Royalty Estimator

A local-first Python CLI for indie authors who want a straight answer to a practical question: **what might Kindle Unlimited pay for this book, and how does that compare with selling it at different list prices?**

Built and maintained by **Asdale Dynamics, LLC**.

> **Independent planning tool.** This project is not affiliated with, endorsed by, or connected to Amazon.com, Inc. or Kindle Direct Publishing. It produces estimates, not guarantees or financial advice. Amazon sets your actual KENPC and the monthly KENP rate. See [Limits and not financial advice](#limits-and-not-financial-advice).

## Why this exists

Suppose you have a 68,000-word cozy mystery formatted for a 5x8-inch page at 11-point Georgia. You want to know whether a $0.99 launch price or a $4.99 list price makes more sense for a book enrolled in Kindle Unlimited, especially if a typical borrower reads 70% of it.

A single words-to-pages rule of thumb cannot answer that. The answer depends on your formatting, the KENP rate you assume, how far readers get, whether a store sale pays 35% or 70%, and the per-megabyte delivery deduction inside the 70% band. Rebuilding those assumptions in a spreadsheet every launch gets old, and the spreadsheet rarely explains itself.

This tool keeps the arithmetic small enough to check by hand, writes down every assumption, compares list prices and read-through scenarios side by side, and exports Markdown and JSON for your author notes. The core estimate runs completely offline. An optional `ask` command can send only the numeric estimate to a local Ollama model and ask for plain-English pricing questions to think through.

## Who this is for

- Self-published KDP authors comparing a launch price with a Kindle Unlimited strategy.
- Small press editors and author-service providers who need a transparent royalty sanity check.
- Authors who want a local, inspectable estimate before uploading a manuscript or trusting a calculator whose assumptions are hidden.

## What it does

- Estimates print-style pages and a Kindle Edition Normalized Page Count (KENPC) from word count, trim size, font, font size, line spacing, and margins.
- Accepts any KENP rate you want to test, with a clearly labeled illustrative default of `$0.0045` per page.
- Models the 70% store royalty band (with per-MB delivery cost) and the 35% band.
- Applies the 3,000-page per-title, per-customer KENP payout cap when the estimated KENPC exceeds it.
- Compares list prices against read-through scenarios, computes break-even read-through, and shows the difference between a KU borrow and a store sale.
- Explains the formulas and assumptions in the report itself.
- Exports Markdown and JSON.
- Optionally asks an OpenAI-compatible chat endpoint, defaulting to a local Ollama server, for plain-English pricing questions.
- Uses no runtime dependencies, no accounts, no telemetry, and no API keys unless you explicitly name an environment variable for a remote endpoint.

## Requirements

- Python 3.10 or newer.
- `pytest` to run the test suite.
- Ollama or another OpenAI-compatible chat endpoint only if you want to use `ask`.

The estimator has no third-party runtime dependencies.

## Install

### Run directly from the checkout

This is the zero-install path. From the project folder:

```bash
python3 -m kenp_estimator --version
```

You should see:

```text
kenp-estimator 1.0.0
```

### Optional editable install

If you want the shorter `kenp-estimator` command:

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -e .
kenp-estimator --version
```

On Windows, activate the environment with `.venv\Scripts\activate` instead. The usage examples below use `python3 -m kenp_estimator` so they work without installing anything.

## Usage

### Quick estimate

```bash
python3 -m kenp_estimator estimate --words 68000 --trim 5x8 --rate 0.0045
```

The command prints a report like this abridged excerpt:

```text
KENP Royalty Estimate
=====================

Manuscript: 68,000 words
Formatting: 5x8 in trim, Georgia 11pt, 1.15 line spacing
Estimated print pages: 328
Estimated KENPC: 416 KENP pages (layout-proxy model; 163.37 words per KENP page)
Billable KENP per borrow: 416 (cap 3,000 per title per customer)
KENP rate input: $0.0045 per page (illustrative, not a live rate)
Full-read KU royalty: $1.87

Price comparison
----------------
List price  Store royalty tier  Store royalty  Breakeven RT  Full KU minus store
----------  ------------------  -------------  ------------  -------------------
     $0.99                 35%          $0.35         18.5%               +$1.53
     $2.99   70% less delivery          $1.97        105.4%               -$0.10
     $4.99   70% less delivery          $3.37        180.2%               -$1.50
     $5.99   70% less delivery          $4.07        217.6%               -$2.20
```

`RT` means read-through. A positive "Full KU minus store" value means one full KU read pays more than one store sale at that list price; a negative value means the store sale pays more. The full text report continues with the price-by-read-through scenario grid and an "Assumptions and limits" section.

### Compare prices and read-through scenarios, then export both formats

```bash
python3 -m kenp_estimator estimate \
  --words 68000 \
  --trim 5x8 \
  --font Georgia \
  --font-size 11 \
  --line-spacing 1.15 \
  --rate 0.0045 \
  --prices 0.99,2.99,4.99,5.99 \
  --read-through 25%,50%,70%,100% \
  --file-mb 0.8 \
  --delivery-per-mb 0.15 \
  --markdown reports/estimate.md \
  --json reports/estimate.json
```

Missing parent folders are created automatically. Read-through values can be fractions from `0` to `1` or percentages such as `70%`. Duplicate prices and read-through values are removed while preserving order.

The complete output from this command is checked in as real, generated examples:

- [examples/sample-estimate.md](examples/sample-estimate.md)
- [examples/sample-estimate.json](examples/sample-estimate.json)

### Use a KENPC or normalized model you already know

If KDP already shows your KENPC, divide your word count by that number and pass the result as `--words-per-kenp-page`. For example, if KDP reports 391 KENPC pages for a 68,000-word book, `68,000 / 391 = 173.9`:

```bash
python3 -m kenp_estimator estimate --words 68000 --trim 5x8 --words-per-kenp-page 173.9 --json reports/known-length.json
```

If you would rather ignore the layout proxy and use the simple normalized rule of 187 words per KENP page, set formatting sensitivity to zero:

```bash
python3 -m kenp_estimator estimate --words 68000 --trim 5x8 --formatting-sensitivity 0 --json reports/normalized.json
```

Both commands are fully offline.

### Ask a local model for plain-English pricing questions

The `ask` command computes the same estimate, then sends only the numeric assumptions and results to an OpenAI-compatible chat completions endpoint. The default is a local Ollama server at `http://localhost:11434/v1/chat/completions` using the model `llama3.2`.

Pull the default model once, then run the command:

```bash
ollama pull llama3.2
python3 -m kenp_estimator ask --words 68000 --trim 5x8 --rate 0.0045
```

If Ollama is not already running as a background service, start it in another terminal first:

```bash
ollama serve
```

The estimate is printed immediately, followed by five suggested pricing questions from the model. A model reply is brainstorming material, not a forecast, and can be wrong. The estimator does not send your manuscript, title, name, or any file contents; the prompt contains only numeric estimate details and your chosen price and read-through assumptions.

To use another OpenAI-compatible endpoint, pass `--endpoint` and `--model`. If that endpoint requires a Bearer token, name an environment variable with `--api-key-env`; the token is read from the environment at run time and is never stored or written into a report. For example, the flag usage looks like `--endpoint http://localhost:8080/v1/chat/completions --model my-model --api-key-env MY_LLM_KEY`. No API key is needed for the default local Ollama setup.

### See every option

```bash
python3 -m kenp_estimator estimate --help
python3 -m kenp_estimator ask --help
```

### Exit codes

| Code | Meaning |
| ---: | --- |
| `0` | Success. |
| `1` | `ask` could not reach or read the model endpoint, or an export could not be written. The estimate is still printed when possible. |
| `2` | Invalid command-line input or configuration. |

### Run the tests

```bash
python3 -m pytest
```

The suite is offline: every HTTP call used by the `ask` tests is mocked, and no test contacts Ollama, Amazon, or any other service.

## Reading the output

| Field | What it means |
| --- | --- |
| Estimated print pages | A print-style page count from the layout model: word count divided by estimated words per print page, rounded up. |
| Estimated KENPC | The estimated number of Kindle Edition Normalized pages in the book. This is the page count Amazon would multiply by read-through percentage. |
| Billable KENP per borrow | `min(estimated KENPC, 3,000)`. If the cap applied, the report says so. |
| KENP rate input | The per-page rate used in this run. The default `$0.0045` is illustrative, not a live Amazon rate. |
| Full-read KU royalty | `billable KENP x KENP rate`: one borrow read all the way through. |
| Store royalty tier | `35%` outside the high-royalty price band, or `70% less delivery` inside it. |
| Break-even read-through | The share of a full KU read needed for one borrow to pay the same as one store sale at that list price. |
| Price and read-through scenarios | For each list price and each read-through case: KU royalty per borrow, store royalty, and `KU minus store`. A positive number favors KU for that comparison; a negative number favors the store sale. |

A break-even value above 100% means a single KU borrow cannot match a store sale at that list price even at full read-through. That does not automatically make one strategy better: KU borrows and store sales are different volumes, and this tool does not forecast how many of either you will get.

## How the estimate is calculated

### 1. Layout and print pages

The layout model treats the manuscript as a block of text. It does not read a PDF or EPUB, count images, or know your actual chapter breaks.

1. `usable width = trim width - inside margin - outside margin`
2. `usable height = trim height - top margin - bottom margin - 0.30 in header/footer allowance`
3. `characters per line = usable width in points / (font size in points x font width factor)`
4. `lines per page = usable height in points / (font size in points x 1.2 base line height x line spacing)`
5. `words per print page = characters per line x lines per page / 5.8 x 0.90 fill ratio`
6. `estimated print pages = ceil(word count / words per print page)`

The defaults are 6x9 trim, Georgia at 11 pt, 1.15 line spacing, 0.75 in inside margin, 0.50 in outside margin, 0.75 in top and bottom margins, a 0.30 in header/footer allowance, and a 0.90 fill ratio. The 0.90 fill ratio leaves room for paragraph breaks, scene breaks, and chapter openings. The 5.8 figure is an average of characters per word including spaces.

For the 68,000-word, 5x8 example:

```text
usable width  = 5.00 - 0.75 - 0.50 = 3.75 in
usable height = 8.00 - 0.75 - 0.75 - 0.30 = 6.20 in
chars/line    = (3.75 x 72) / (11 x 0.54) = 45.45
lines/page    = (6.20 x 72) / (11 x 1.2 x 1.15) = 29.41
words/page    = (45.45 x 29.41 / 5.8) x 0.90 = 207.42
print pages   = ceil(68,000 / 207.42) = 328
```

Supported font names and glyph-width factors are:

| Font | Width factor |
| --- | ---: |
| Garamond | 0.50 |
| Times New Roman | 0.50 |
| Palatino | 0.53 |
| Georgia | 0.54 |
| Helvetica | 0.54 |
| Arial | 0.55 |
| Verdana | 0.60 |
| Courier New | 0.60 |

These are planning approximations, not measurements from font files. The default trim and margin baseline (6x9, Georgia 11 pt, 1.15 line spacing, default margins) produces about 305.10 words per print page.

### 2. KENPC proxy and its limits

KENPC is Amazon's normalized page count for the ebook file, not your paperback page count. Amazon calculates it from the ebook and publishes the result only after enrollment. Print trim size does not directly set it, and Amazon does not publish the exact formula.

To make formatting an adjustable planning input, this tool uses a damped layout proxy:

```text
density ratio        = layout words per print page / baseline words per print page
words per KENP page  = 187 x (density ratio ^ formatting sensitivity)
estimated KENPC      = round(word count / words per KENP page)
```

With the defaults, formatting sensitivity is `0.35`. That means denser layout lowers the words-per-KENP-page figure, but by much less than a fully proportional rule would. For the 5x8 example:

```text
187 x (207.42 / 305.10) ^ 0.35 = 163.37 words per KENP page
68,000 / 163.37 = 416.23 -> 416 KENPC pages
```

Treat this as a rough planning estimate. You have three honest ways to replace it:

- Set `--formatting-sensitivity 0` to ignore layout and use the base 187 words per KENP page.
- Set `--words-per-kenp-page` to a value you prefer.
- Once KDP shows your real KENPC, divide word count by that KENPC and pass the result to `--words-per-kenp-page`.

The `--words-per-kenp-page` override leaves the print page estimate alone and changes only the KENP side.

### 3. Store royalty

The default store royalty rules follow the commonly cited KDP structure for the US marketplace:

- List price from `$2.99` to `$9.99` inclusive: `70% x list price - file size in MB x delivery rate per MB`.
- Any other list price: `35% x list price`, with no delivery deduction.
- Royalty is never less than `$0.00`.

The default delivery inputs are a 0.80 MB file and `$0.15` per MB, for a `$0.12` deduction inside the 70% band. Those are planning inputs, not quotes. KDP delivery costs and actual ebook file sizes vary by marketplace and manuscript. Changing `--file-mb` or `--delivery-per-mb` changes only store royalties inside the 70% band.

For example:

```text
$0.99 -> 0.99 x 0.35 = $0.3465
$2.99 -> 2.99 x 0.70 - 0.80 x 0.15 = $1.9730
$4.99 -> 4.99 x 0.70 - 0.80 x 0.15 = $3.3730
```

### 4. KU payout and the KENP cap

```text
billable KENP per borrow = min(estimated KENPC, KENP cap)
full-read KU royalty      = billable KENP x KENP rate
KU royalty at read-through r = billable KENP x r x KENP rate
```

The 3,000-page cap is Amazon's limit on payable pages per title per customer. Set a different cap with `--kenp-cap` if your assumptions call for one; the default is 3,000. The Python API exposes the same setting. If the estimated KENPC is above the cap, the report says the cap applied. The 68,000-word example is below the cap, so all 416 estimated pages are billable.

Read-through is modeled as a percentage of a full-read payout. Real readers stop at different points and may skip around; rereads are not modeled. The scenario grid is a set of "what if" cases, not a prediction.

### 5. Break-even read-through

```text
break-even read-through = store royalty / full-read KU royalty
```

At the defaults, a `$0.99` sale pays `$0.3465` and a full KU read pays `$1.872`, so the break-even read-through is about 18.5%. At `$4.99`, the sale pays `$3.373`, so one borrow would need about 180.2% read-through to match it, which is impossible for a single borrow. The scenario grid still shows the dollar difference at each tested read-through so you can see how far apart the two are.

### Defaults at a glance

| Assumption | Default | CLI flag |
| --- | --- | --- |
| KENP rate | `$0.0045` per page (illustrative, not live) | `--rate` |
| List prices | `0.99,2.99,4.99,5.99` | `--prices` |
| Read-through scenarios | `25%,50%,70%,100%` | `--read-through` |
| Ebook file size | `0.8` MB | `--file-mb` |
| Delivery deduction | `$0.15` per MB | `--delivery-per-mb` |
| Low / high store royalty | `35%` / `70%` | Python API only |
| High-royalty price band | `$2.99` to `$9.99` inclusive | Python API only |
| KENP cap per title per customer | `3,000` pages | `--kenp-cap` |
| Base words per KENP page | `187` | `--words-per-kenp-page` overrides directly |
| Formatting sensitivity | `0.35` | `--formatting-sensitivity` |
| Header/footer allowance, fill ratio | `0.30` in, `0.90` | Python API only |

## Export formats

### Markdown

The Markdown report has a title, a summary block, two tables (price comparison and price/read-through scenarios), an "Assumptions and limits" list, and a footer with the version and disclaimer. It is meant to be pasted into author notes, a book bible, or an issue.

### JSON

The JSON report contains no timestamps, file paths, or personal data, so repeated runs with the same inputs produce identical output. Top-level keys are:

- `tool`: name and version.
- `currency`: always `USD` in this release.
- `disclaimer`: short planning-only notice.
- `assumptions`: word count, formatting inputs, derived layout metrics, KENP model settings, rate, royalty rules, price points, and read-through rates.
- `estimate`: estimated print pages, estimated KENPC, billable KENP, cap flag, and full-read KU royalty.
- `price_comparison`: one row per list price with tier, store royalty, break-even read-through, attainability flag, and full-read KU minus store.
- `scenarios`: one row per list price and read-through pair with KU royalty, store royalty, difference, and break-even values.
- `notes`: the same assumption and limitation bullets shown in the text and Markdown reports.

Money values in JSON are rounded to six decimal places; text and Markdown displays round to cents. The checked-in [sample JSON](examples/sample-estimate.json) shows the exact shape.

## Privacy and local-first design

- `estimate` makes no network calls.
- `ask` contacts only the endpoint you configure. The default endpoint is on `localhost`.
- The model prompt contains numeric estimate details and assumptions, not manuscript text or file contents. If you point `--endpoint` at a remote service, those numeric details are sent to that service.
- API keys are optional. When you pass `--api-key-env`, the token is read from that environment variable and used only as a Bearer header for that request. It is not written to disk, printed, or included in reports. Never commit API keys, and prefer an HTTPS endpoint for any non-local service.
- Reports contain only the inputs and results shown in the sample. No analytics, telemetry, accounts, or update checks are included.

## Limits and not financial advice

This is an independent planning tool. It is **not financial advice, tax advice, legal advice, or a guarantee of Amazon royalties**.

Keep these limits in mind:

- The default KENP rate is an illustrative planning value. Amazon's monthly KENP rate changes and is announced after the month ends. Use a rate you have chosen for your own scenario.
- Estimated KENPC is a heuristic. Amazon assigns the real KENPC from the ebook file, and the result can differ from the layout proxy. Use `--words-per-kenp-page` once you have real data.
- Estimated print pages do not read your actual manuscript file. They do not account for images, tables, blank pages, front matter, or unusual chapter layouts.
- The tool does not forecast borrows, sales, reviews, ad spend, taxes, or author revenue. It shows per-borrow and per-sale comparisons at the assumptions you supply.
- Store royalty rules, delivery costs, price bands, and caps are modeled on commonly cited US KDP terms and can change. The defaults are configurable in the Python API and through several CLI flags, but this release does not apply automatic marketplace-specific rates, currency conversion, VAT, or other marketplaces.
- The optional model questions are brainstorming prompts. A language model can be wrong, and its reply is not checked by this tool.

## Project layout

```text
kenp_estimator/
  cli.py          command-line parsing and dispatch
  estimator.py    config validation and the estimate pipeline
  layout.py       trim, margins, font metrics, and print page model
  pricing.py      store royalties, KU scenarios, and break-even math
  render.py       text, Markdown, and JSON rendering
  llm.py          optional OpenAI-compatible questions request
examples/
  sample-estimate.md
  sample-estimate.json
tests/
  test_cli.py
  test_estimator.py
  test_layout.py
  test_llm.py
  test_pricing.py
  test_render.py
  test_docs.py
idea.md           short product rationale from the initial quality gate
STATUS.md         build summary, verification results, and known gaps
```

## Development

Install the optional development tools in a local virtual environment:

```bash
python3 -m venv .venv
source .venv/bin/activate
python3 -m pip install -e ".[dev]"
```

Then run the test suite, linter, and type checker from the project root:

```bash
python3 -m pytest
ruff check .
mypy kenp_estimator --ignore-missing-imports
```

`pytest`, `ruff`, and `mypy` are development-only dependencies; the installed CLI still has no third-party runtime dependencies. Tests cover the layout model, royalty math, scenario generation, formatting of all three outputs, CLI validation and exports, documentation consistency, and the optional model client with a mocked HTTP opener. Export tests use `tmp_path` and do not write into the project tree. The suite does not require Ollama or network access.

If you change the example inputs, regenerate the two files in `examples/` with the export command shown under [Usage](#usage) and update any quoted numbers in this README.

## Credit and license

Created and maintained by **Asdale Dynamics, LLC**, which focuses on beginner-friendly AI education, practical books and guides, and local-first tools for authors and small businesses.

Copyright (c) 2026 Asdale Dynamics, LLC.

Released under the [MIT License](LICENSE). See [LICENSE](LICENSE) for the full text.
