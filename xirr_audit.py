"""Detect date-aware IRR ambiguity and audit discounted cash-flow roots."""
import argparse
import csv
import json
import math
import sys
from collections import defaultdict
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

GRID_INTERVALS = 1600
ZERO_TOLERANCE = 1e-13
MERGE_TOLERANCE = 1e-8
WARNING = ("Grid search detects sign changes; tangent or extremely close roots "
           "may be missed. One root found is not proof of uniqueness.")


def num(x):
    if isinstance(x, bool) or x is None:
        raise ValueError("expected a finite number")
    try:
        d = Decimal(str(x))
    except (InvalidOperation, ValueError):
        raise ValueError(f"invalid number: {x!r}") from None
    if not d.is_finite():
        raise ValueError("expected a finite number")
    return d


def iso(s):
    if not isinstance(s, str):
        raise ValueError("expected ISO calendar date (YYYY-MM-DD)")
    d = date.fromisoformat(s)
    if d.isoformat() != s:
        raise ValueError("expected ISO calendar date (YYYY-MM-DD)")
    return d


def unique_keys(mapping):
    out = {}
    for k, v in mapping:
        if k in out:
            raise ValueError(f"duplicate JSON key: {k}")
        out[k] = v
    return out


def load_csv(stream):
    """Read strict, comma-delimited date,amount[,label] data from a text stream."""
    reader = csv.reader(stream, strict=True)
    try:
        header = next(reader)
    except StopIteration:
        raise ValueError("CSV is empty") from None
    if header:
        header[0] = header[0].removeprefix("\ufeff")
    header = [v.strip() for v in header]
    if len(set(header)) != len(header) or set(header) not in (
        {"date", "amount"}, {"date", "amount", "label"}
    ):
        raise ValueError("CSV headers must be date,amount and optionally label (in any order)")
    rows = []
    for values in reader:
        if not values or all(not v.strip() for v in values):
            continue
        if len(values) != len(header):
            raise ValueError(f"CSV line {reader.line_num}: expected {len(header)} fields")
        row = dict(zip(header, values))
        try:
            row["date"] = iso(row["date"].strip()).isoformat()
            # Retain original decimal precision and avoid conversion through float.
            row["amount"] = str(num(row["amount"].strip()))
        except ValueError as e:
            raise ValueError(f"CSV line {reader.line_num}: {e}") from None
        rows.append(row)
    if not rows:
        raise ValueError("CSV has no cashflow rows")
    return {"cashflows": rows}


def _parameters(data):
    aggregate = defaultdict(Decimal)
    source_rows = []
    for row in data["cashflows"]:
        when, amount = iso(row["date"]), num(row["amount"])
        aggregate[when] += amount
        source_rows.append((when, amount, str(row.get("label", ""))))
    flows = sorted((d, a) for d, a in aggregate.items() if a)
    if len(flows) < 2 or not any(a < 0 for _, a in flows) or not any(a > 0 for _, a in flows):
        raise ValueError("at least two distinct dates and opposite-signed net flows required")
    start = flows[0][0]
    scale = max(abs(a) for _, a in flows)
    pairs = [((d-start).days/365, float(a/scale)) for d,a in flows]
    low, high = map(float, (num(data.get("min_rate","-0.999")),num(data.get("max_rate","10000"))))
    if not -1 < low < high or not math.isfinite(high):
        raise ValueError("rate range must satisfy -1 < min_rate < max_rate")
    return flows, source_rows, scale, pairs, low, high


def _scaled_npv(pairs, t):
    powers = [-years*t for years,_ in pairs]
    m = max(powers)
    value = math.fsum(a*math.exp(p-m) for p,(_,a) in zip(powers,pairs))
    return value, m


def _solve(pairs, low, high):
    """Same public search procedure; retain initial brackets and detection evidence."""
    def f(t):
        return _scaled_npv(pairs,t)[0]
    lo, hi = math.log1p(low), math.log1p(high)
    roots, detections = [], []
    def add(t, a, b, method):
        r = math.expm1(t)
        if not roots or abs(r-roots[-1]) > MERGE_TOLERANCE*max(1,abs(r)):
            roots.append(r)
            detections.append({
                "rate": r, "initial_bracket_low": math.expm1(a),
                "initial_bracket_high": math.expm1(b), "method": method,
                "scaled_residual": f(t),
            })
    prev_t, prev = lo, f(lo)
    if abs(prev) < ZERO_TOLERANCE:
        add(lo, lo, lo, "near_zero_grid_sample")
    for i in range(1, GRID_INTERVALS+1):
        t = lo+(hi-lo)*i/GRID_INTERVALS
        val = f(t)
        if abs(val) < ZERO_TOLERANCE:
            add(t, t, t, "near_zero_grid_sample")
        elif prev*val < 0:
            a, b = prev_t, t
            fa = prev
            for _ in range(80):
                c = (a+b)/2
                fc = f(c)
                if fc == 0 or abs(b-a) < ZERO_TOLERANCE:
                    a=b=c
                    break
                if fa*fc < 0:
                    b=c
                else:
                    a,fa=c,fc
            add((a+b)/2, prev_t, t, "sign_change_bisection")
        prev_t, prev = t, val
    return roots, detections


def _result(flows, roots, low, high):
    changes = sum(a[1]*b[1]<0 for a,b in zip(flows,flows[1:]))
    return {"roots":roots,"status":"ambiguous" if len(roots)>1 else "one_root_found" if roots else "no_root_found",
            "cashflow_sign_changes":changes,"netted_date_count":len(flows),"basis_days":365,
            "min_rate":low,"max_rate":high,"grid_intervals":GRID_INTERVALS,"warning":WARNING}


def analyze(data):
    """Original public API; returns the same summary keys and search result."""
    flows, _, _, pairs, low, high = _parameters(data)
    roots, _ = _solve(pairs, low, high)
    return _result(flows, roots, low, high)


def audit(data):
    """Extended diagnostic API, including brackets and decimal netted amounts."""
    flows, source_rows, scale, pairs, low, high = _parameters(data)
    roots, detections = _solve(pairs, low, high)
    return {
        "summary": _result(flows, roots, low, high),
        "root_detections": detections,
        "normalization_scale": str(scale),
        "netted_cashflows": [{"date": d.isoformat(), "amount": str(a)} for d,a in flows],
        "source_cashflows": [{"date": d.isoformat(), "amount": str(a), "label": lab}
                             for d,a,lab in source_rows],
        "search": {"coordinate": "log1p(rate)", "grid_intervals": GRID_INTERVALS,
                   "bisection_max_iterations": 80, "near_zero_scaled_tolerance": ZERO_TOLERANCE,
                   "root_merge_relative_tolerance": MERGE_TOLERANCE,
                   "scaled_residual": "NPV / max(abs(netted cashflows)) / exp(max(-years*log1p(rate)))"},
    }


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.strip())
    p.add_argument("input", help="JSON/CSV path, or - for stdin (JSON unless --format csv)")
    p.add_argument("--format", choices=("auto", "json", "csv"), default="auto",
                   help="auto detects .csv extension; stdin defaults to JSON")
    p.add_argument("--min-rate", help="override lower search bound; decimal rate")
    p.add_argument("--max-rate", help="override upper search bound; decimal rate")
    p.add_argument("--diagnostics", action="store_true", help="emit extended audit JSON with root brackets")
    p.add_argument("--html", metavar="PATH", help="also create an offline HTML audit report")
    p.add_argument("--title", default="Cashflow XIRR audit", help="HTML report title")
    args = p.parse_args(argv)
    try:
        fmt = args.format
        if fmt == "auto":
            fmt = "csv" if args.input.lower().endswith(".csv") else "json"
        def read(f):
            return load_csv(f) if fmt == "csv" else json.load(f, object_pairs_hook=unique_keys)
        if args.input == "-":
            data=read(sys.stdin)
        else:
            with open(args.input, encoding="utf-8-sig", newline="") as f:
                data=read(f)
        if args.min_rate is not None:
            data["min_rate"]=args.min_rate
        if args.max_rate is not None:
            data["max_rate"]=args.max_rate
        if args.html:
            from xirr_report import render_report
            path=Path(args.html)
            if args.input != "-" and path.resolve() == Path(args.input).resolve():
                raise ValueError("HTML output cannot overwrite its input")
            output=render_report(data, args.title)
            path.write_text(output, encoding="utf-8")
        result = audit(data) if args.diagnostics else analyze(data)
        print(json.dumps(result, indent=2, sort_keys=True, default=str, allow_nan=False))
        return 0
    except (ValueError, KeyError, TypeError, AttributeError, IndexError,
            ArithmeticError, OSError, csv.Error) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
