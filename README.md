# cashflow-xirr-audit

Detect date-aware IRR ambiguity and audit discounted cash-flow roots.

This zero-dependency Python tool is designed for analysts, data engineers, and developers working with explicit, local finance data. It makes no network calls, does not place orders, and is not investment, legal or tax advice.

## Quick start

Python 3.10+; no package installation required.

```sh
git clone https://github.com/1samyak/cashflow-xirr-audit.git
cd cashflow-xirr-audit
python xirr_audit.py example.json
python -m unittest -v
```

Use `-` to read JSON from stdin. Successful output is JSON; malformed or unsupported input returns exit status 2 and a diagnostic to stderr. Decimal results are represented as strings to avoid float rounding.

## Input and output

```json
{
  "cashflows": [
    {
      "date": "2021-01-01",
      "amount": -100
    },
    {
      "date": "2022-01-01",
      "amount": 230
    },
    {
      "date": "2023-01-01",
      "amount": -132
    }
  ]
}
```

The included [example output](example-output.json) is generated from this synthetic fixture.

Input `cashflows` is a set of date/amount rows; dates on the same day are netted and sorted. Amount signs reflect the investor's viewpoint (negative outflows, positive inflows), and all amounts must use a common currency. The equation is Σ(cashflow / (1+r)^((date-first date)/365)) = 0 with r > -1.
The solver brackets sign changes on an evenly spaced log(1+r) grid, then bisects. The example intentionally has 10% and 20% roots: returning only one would hide ambiguity. Bounds are optional decimal rates; roots outside the range, tangent roots and very closely spaced roots can be missed. This is an audit, not a globally complete root enumerator.

## Reference

[Microsoft XIRR documentation](https://support.microsoft.com/en-us/excel/functions/xirr-function) describes the 365-day convention. Algorithm and fixture here are original.

## License

MIT. See [LICENSE](LICENSE).
