# Cashflow XIRR Audit

An XIRR calculation can return more than one valid answer. This tool searches for candidate rates and shows the numerical evidence instead of silently choosing one.

All calculations are local. The report is a single HTML file with SVG charts and accessible tables, without scripts or remote resources.

![NPV curve for the synthetic cashflow example; crossings at 10% and 20%](example-curve.svg)

[Offline report (download and open locally)](example-report.html) · [Diagnostic JSON](example-diagnostics.json) · [Original summary JSON](example-output.json)

## Try the two-root case

A synthetic project incurs an opening cost, pays an operating inflow a year later, then incurs a mandatory closure cost.

| Date | Cashflow | Label |
|---|---:|---|
| 2021-01-01 | -100 | Initial project cost |
| 2022-01-01 | +230 | Operating inflow |
| 2023-01-01 | -132 | Closure cost |

The equation is NPV(r) = -100 + 230/(1+r) - 132/(1+r)². Both 10% and 20% solve it. A solver started at one estimate might return only one candidate; selecting the larger number would not resolve the ambiguity.

Python 3.10+, standard library only.

```sh
git clone https://github.com/1samyak/cashflow-xirr-audit.git
cd cashflow-xirr-audit
python xirr_audit.py example.json
python xirr_audit.py example.csv --diagnostics --html report.html --title "Synthetic project: two IRRs"
python xirr_audit.py example.csv --min-rate 0 --max-rate 0.5
```

Open report.html in your browser. It includes the root neighborhood, the compressed full-range scan, original search brackets, residuals, a dated cashflow timeline and raw/netted input rows.

## Data and API

The [CSV fixture](example.csv) has required date and amount headers, plus an optional label. Headers may be in any order; an optional UTF-8 BOM, blank rows and standard CSV quoting are supported. Dates are strict YYYY-MM-DD. Amounts must be finite decimals in the same currency, without symbols or thousands separators. Duplicate/unknown headers and wrong-width rows fail. Repeated dates net, and zero-net dates are dropped. File extension detects CSV; use --format csv for stdin.

The original [JSON fixture](example.json) and summary keys still work. Bounds (optional min_rate and max_rate in JSON) are decimal rates; CLI overrides them. Defaults are -0.999 and 10000 (-99.9% to +1,000,000%). Negative amounts represent investor outflows; positive amounts represent inflows. JSON rows may have an optional display label.

```python
from xirr_audit import load_csv, analyze, audit
from xirr_report import render_report

with open("example.csv", encoding="utf-8-sig", newline="") as file:
    data = load_csv(file)

summary = analyze(data)
print(summary["status"])   # ambiguous
for root in audit(data)["root_detections"]:
    print(root["rate"], root["initial_bracket_low"], root["initial_bracket_high"])

with open("report.html", "w", encoding="utf-8") as file:
    file.write(render_report(data, "Synthetic XIRR audit"))
```

```sh
cat example.csv | python xirr_audit.py - --format csv --diagnostics > audit.json
```

Default output is JSON. Use --diagnostics for the summary, root methods/brackets, scaled residuals, decimal cashflow text and search parameters. --html FILE also writes an offline report and refuses to overwrite its input.

Exit 0 means valid input and a completed computation, **not** necessarily a unique IRR. Read status: ambiguous, one_root_found or no_root_found. Exit 2 means invalid/unreadable input, range or output failure.

```python
if analyze(data)["status"] != "one_root_found":
    print("Needs manual numerical review")
```

Even one candidate does not establish uniqueness.

## Search details

The equation is the sum of amount_i / (1 + r)^((date_i - date_0).days / 365) = 0, r > -1. The reference date is the first nonzero net cashflow. At least two distinct dates and opposite net signs are required.

The solver normalizes by the largest absolute net amount and scans 1,600 intervals in t = log(1+r). Each evaluation removes the largest exponent to improve stability while preserving the sign. Sign-change intervals are bisected up to 80 iterations. Near-zero grid samples (tolerance 1e-13) are separately labeled, not treated as sign-change brackets. Root merge tolerance is 1e-8 relative to max(1, |r|).

The focused chart shows NPV divided by the largest absolute net flow when finite. The full chart uses sign(NPV) × ln(1+|NPV/scale|). Both horizontal axes use log-rate spacing and plot 400 intervals rather than the solver's 1,600. The scaled residual divides NPV by the input normalization scale and an additional positive exponent factor; it is not cash NPV.

This is a bounded candidate search rather than certified root isolation. Tangent, tightly spaced, out-of-range and ill-conditioned roots can be missed. Amounts are parsed with Decimal and netted under the active context (normally 28 significant digits); search is floating point. Very large amount ratios or precision beyond that context deserve extra review.

No forecasts, investment selection, tax filings, FX conversion or trade placement. All fixtures are synthetic.

## Tests and sample regeneration

```sh
python -m unittest -v
python xirr_audit.py example.csv --diagnostics --html example-report.html --title 'Synthetic project: two IRRs' > example-diagnostics.json
python - <<'PYTHON'
from pathlib import Path
from xirr_audit import load_csv
from xirr_report import render_curve
with open("example.csv", encoding="utf-8") as f:
    Path("example-curve.svg").write_text(render_curve(load_csv(f)) + "\n")
PYTHON
```

The [Microsoft XIRR documentation](https://support.microsoft.com/en-us/excel/functions/xirr-function) describes the 365-day convention. The audit, fixture and visualization are original. [MIT License](LICENSE).
