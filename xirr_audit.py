"""Detect date-aware IRR ambiguity and audit discounted cash-flow roots."""
import argparse
import json
import math
import sys
from datetime import date
from decimal import Decimal, InvalidOperation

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

from collections import defaultdict

def analyze(data):
    aggregate = defaultdict(Decimal)
    for row in data["cashflows"]:
        aggregate[iso(row["date"])] += num(row["amount"])
    flows = sorted((d,a) for d,a in aggregate.items() if a)
    if len(flows)<2 or not any(x[1]<0 for x in flows) or not any(x[1]>0 for x in flows):
        raise ValueError("at least two distinct dates and opposite-signed net flows required")
    start = flows[0][0]
    scale = max(abs(x[1]) for x in flows)
    pairs = [((d-start).days/365, float(a/scale)) for d,a in flows]
    low, high = map(float, (num(data.get("min_rate","-0.999")),num(data.get("max_rate","10000"))))
    if not -1 < low < high or not math.isfinite(high):
        raise ValueError("rate range must satisfy -1 < min_rate < max_rate")
    # The transformed function preserves sign while avoiding exponential overflow.
    def f(t):
        powers=[-y*t for y,_ in pairs]
        m=max(powers)
        return math.fsum(a*math.exp(p-m) for p,(_,a) in zip(powers,pairs))
    lo,hi=math.log1p(low),math.log1p(high)
    roots=[]
    def add(t):
        r=math.expm1(t)
        if not roots or abs(r-roots[-1])>1e-8*max(1,abs(r)):
            roots.append(r)
    n=1600
    prev_t,prev=lo,f(lo)
    if abs(prev)<1e-13:add(lo)
    for i in range(1,n+1):
        t=lo+(hi-lo)*i/n
        val=f(t)
        if abs(val)<1e-13:add(t)
        elif prev*val <0:
            a,b=prev_t,t
            fa=prev
            for _ in range(80):
                c=(a+b)/2
                fc=f(c)
                if fc==0 or abs(b-a)<1e-13:
                    a=b=c;break
                if fa*fc<0:b=c
                else:a,fa=c,fc
            add((a+b)/2)
        prev_t,prev=t,val
    changes=sum(a[1]*b[1]<0 for a,b in zip(flows,flows[1:]))
    return {"roots":roots,"status":"ambiguous" if len(roots)>1 else "one_root_found" if roots else "no_root_found",
            "cashflow_sign_changes":changes,"netted_date_count":len(flows),"basis_days":365,
            "min_rate":low,"max_rate":high,"grid_intervals":n,
            "warning":"Grid search detects sign changes; tangent or extremely close roots may be missed. One root found is not proof of uniqueness."}

def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.strip())
    p.add_argument("input", help="JSON path, or - for stdin")
    args = p.parse_args(argv)
    try:
        if args.input == "-":
            data = json.load(sys.stdin, object_pairs_hook=unique_keys)
        else:
            with open(args.input, encoding="utf-8") as f:
                data = json.load(f, object_pairs_hook=unique_keys)
        result = analyze(data)
        print(json.dumps(result, indent=2, sort_keys=True, default=str, allow_nan=False))
        return 0
    except (ValueError, KeyError, TypeError, AttributeError, IndexError, ArithmeticError, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2

if __name__ == "__main__":
    raise SystemExit(main())
