# Cashflow XIRR Audit

**One set of cashflows. Two equally valid IRRs. Which one did your spreadsheet return?**

Find and explain candidate date-aware internal rates of return without silently selecting a single root. Inspect the cashflow history, search bounds, numerical brackets and NPV curve. All calculations run locally using Python's standard library.

![Synthetic cashflow project NPV curve: orange root brackets at 10% and 20%, teal curve crosses zero twice](example-curve.svg)

[Example report (offline HTML)](example-report.html) · [Extended JSON example](example-diagnostics.json) · [Original summary JSON](example-output.json)

## Why build an ambiguity audit?

Imagine a **synthetic** project with an upfront investment, a positive operating cashflow one year later and a mandatory closure cost after another year.

| Date | Cashflow | Explanation |
|---|---:|---|
| 2021-01-01 | −100 | Initial project cost |
| 2022-01-01 | +230 | Operating inflow |
| 2023-01-01 | −132 | Closure cost |

For these 365-day-spaced dates, NPV(r) = −100 + 230/(1+r) − 132/(1+r)², whose zeros are **10% and 20%**. A single solver guess can obscure the ambiguity. This project surfaces both candidates, their original sign-change brackets, scaled numerical residuals, netted and original cashflows, and a local, shareable audit trail. Do not arbitrarily pick the larger candidate.

## Quick start

Python 3.10+; no pip dependencies.

```sh
git clone https://github.com/1samyak/cashflow-xirr-audit.git
cd cashflow-xirr-audit

# Original summary API, JSON on stdout
python xirr_audit.py example.json

# Extended JSON plus a visual audit, opening the report locally
python xirr_audit.py example.csv --diagnostics --html report.html --title "Synthetic project: two IRRs"

# Investigate a specific rate range
python xirr_audit.py example.csv --min-rate 0 --max-rate 0.5

# Test all numerical and CLI contracts
python -m unittest -v
```

The report is a single HTML document with SVG charts and numeric HTML tables, no scripts or remote resources. Open it in a modern browser.

## Input

### CSV

```csv
date,amount,label
2021-01-01,-100,Initial project cost
2022-01-01,230,Operating inflow
2023-01-01,-132,Closure cost
```

- UTF-8 comma-delimited, with required date and amount columns; optional label, useful for audit trails. Header columns may be in any order; UTF-8 BOM and blank rows are accepted. Standard CSV quoting works.
- Dates must be ISO calendar dates (YYYY-MM-DD); amounts are finite decimal numbers with no currency symbols or thousands-separator formatting. All amounts must use a single currency.
- Duplicate headers, unknown columns and wrong-width rows fail with diagnostics. Repeated dates are valid and netted; zero-net days are omitted from search.
- A .csv path is automatically recognized; use --format csv for stdin.

### JSON (unchanged)

```json
{
  "cashflows": [
    {"date": "2021-01-01", "amount": -100},
    {"date": "2022-01-01", "amount": 230},
    {"date": "2023-01-01", "amount": -132}
  ],
  "min_rate": "-0.999",
  "max_rate": "10000"
}
```

Optional bounds are fractional rates, not percentage points. Default range: **−99.9% to +1,000,000%**. The first nonzero netted date is the reference date; signs are from the investor perspective (negative outflow, positive inflow). JSON rows can also include a display-only label. Command-line bounds override JSON bounds.

## Integrate with a data pipeline

```python
from xirr_audit import load_csv, analyze, audit
from xirr_report import render_report

with open("example.csv", encoding="utf-8-sig", newline="") as file:
    data = load_csv(file)

summary = analyze(data)   # same API and keys as the original release
detail = audit(data)      # extended report data, including root brackets
print(summary["status"])  # ambiguous
for root in detail["root_detections"]:
    print(root["rate"], root["initial_bracket_low"], root["initial_bracket_high"])
with open("report.html", "w", encoding="utf-8") as file:
    file.write(render_report(data, "Synthetic XIRR audit"))
```

```sh
cat example.csv | python xirr_audit.py - --format csv --diagnostics > audit.json
```

| Interface | Contract |
|---|---|
| analyze(data) | Original summary, candidates ordered by ascending rate |
| audit(data) or --diagnostics | Summary, candidate methods/brackets, scaled residuals, decimal cashflow text and search metadata |
| --html FILE | Offline HTML report in addition to JSON stdout; cannot target input path |
| Exit code 0 | Input and computation succeeded (including ambiguous/no-root status) |
| Exit code 2 | Invalid or unreadable input, invalid bounds, or output failure; diagnostic on stderr |

**Do not interpret exit code 0 as a successful unique IRR.** Check status explicitly. The status values are ambiguous, one_root_found, and no_root_found. For example:

```python
from xirr_audit import analyze
if analyze(data)["status"] != "one_root_found":
    print("Needs manual numerical review")
```

One candidate still does not establish uniqueness.

## Numerical method and limits

```text
NPV(r) = sum(amount_i / (1 + r)^((date_i - date_0).days / 365))
r > -1
```

1. Net by date, sort, and reject schedules lacking two distinct nonzero dates or opposite signs.
2. Normalize by the largest absolute netted amount and scan **1,600 intervals** evenly spaced in t = log(1+r).
3. Evaluate a sign-equivalent NPV function by removing the largest exponent. This improves stability without shifting exact roots.
4. Bisect each observed sign-change bracket, up to 80 iterations. Retain the original bracket; near-zero grid samples are labeled separately and do **not** imply sign changes.
5. Report candidate rates and scaled residuals. The near-zero threshold is 1e−13 and candidate merge tolerance is 1e−8.

For readability, the root neighborhood plots NPV divided by the largest absolute net flow where finite. The full search uses sign(NPV) × ln(1+|NPV/scale|) on the vertical axis, explicitly labeled, to visualize large magnitudes. Both horizontally use log-rate spacing; root table rates remain percentages. Display plots sample 400 intervals, rather than the solver's full 1,600.

This is bounded **candidate search**, not globally certified root isolation. Roots outside the interval, tangent roots without sign changes, very close roots, ill-conditioned cashflows or numerical underflow/rounding can be missed. Amounts are parsed using Decimal and netted under the active context (default 28 significant digits); the root search is floating point. The scaled residual is not cash NPV; it is divided by the normalization scale and an additional positive exponent factor. Inputs with several orders of magnitude in amounts or more than 28 significant digits warrant extra review.

The tool does not forecast returns, choose investments, handle currency conversion, prepare tax filings or make trades. No network, brokerage, market data, or proprietary inputs.

## Example files

All example inputs are synthetic and not investment performance. Regenerate the exact example HTML, JSON and SVG:

```sh
python xirr_audit.py example.csv --diagnostics --html example-report.html --title 'Synthetic project: two IRRs' > example-diagnostics.json
python - <<'PY'
from pathlib import Path
from xirr_audit import load_csv
from xirr_report import render_curve
with open("example.csv", encoding="utf-8") as f:
    Path("example-curve.svg").write_text(render_curve(load_csv(f)) + "\n")
PY
```

## Reference and license

The [Microsoft XIRR documentation](https://support.microsoft.com/en-us/excel/functions/xirr-function) describes the 365-day convention. The audit, synthetic dataset and visualization are original source.

MIT. See [LICENSE](LICENSE).
