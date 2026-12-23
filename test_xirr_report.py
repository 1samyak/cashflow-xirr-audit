import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

from xirr_audit import analyze, audit, load_csv
from xirr_report import render_curve, render_report, render_timeline

HERE=Path(__file__).parent
SCRIPT=HERE/"xirr_audit.py"
CSV="date,amount,label\n2021-01-01,-100,Initial project cost\n2022-01-01,230,Operating inflow\n2023-01-01,-132,Closure cost\n"


class TestCSV(unittest.TestCase):
    def csv(self, s):
        return load_csv(io.StringIO(s))

    def test_numeric_precision_and_csv_quoting(self):
        data=self.csv('amount,label,date\n"12.123456789","Clause, A",2026-01-01\n-2,,2026-02-01\n')
        self.assertEqual(data["cashflows"][0]["amount"],"12.123456789")
        self.assertEqual(data["cashflows"][0]["label"],"Clause, A")

    def test_bom_and_blank_lines(self):
        self.assertEqual(len(self.csv("\ufeffdate,amount\n\n2021-01-01,-100\n2022-01-01,110\n")["cashflows"]),2)

    def test_duplicate_headers(self):
        with self.assertRaisesRegex(ValueError,"headers"):
            self.csv("date,amount,amount\n2021-01-01,-100,10\n")

    def test_unexpected_header(self):
        with self.assertRaisesRegex(ValueError,"headers"):
            self.csv("date,amount,currency\n2021-01-01,-100,USD\n")

    def test_date_error_with_line(self):
        with self.assertRaisesRegex(ValueError,r"line 2"):
            self.csv("date,amount\n2021-02-29,1\n")

    def test_amount_error_with_line(self):
        with self.assertRaisesRegex(ValueError,r"line 2"):
            self.csv("date,amount\n2021-01-01,NaN\n")

    def test_column_count(self):
        with self.assertRaisesRegex(ValueError,r"line 2"):
            self.csv("date,amount\n2021-01-01,-100,unexpected\n")

    def test_empty(self):
        with self.assertRaisesRegex(ValueError,"no cashflow rows"):
            self.csv("date,amount\n\n")

    def test_netted_rows(self):
        data=self.csv("date,amount\n2021-01-01,-60\n2021-01-01,-40\n2022-01-01,110\n")
        self.assertEqual(audit(data)["netted_cashflows"][0]["amount"],"-100")
        self.assertAlmostEqual(analyze(data)["roots"][0],.1)


class TestReport(unittest.TestCase):
    def setUp(self):
        self.data=load_csv(io.StringIO(CSV))

    def test_root_brackets(self):
        d=audit(self.data)
        self.assertEqual(d["summary"],analyze(self.data))
        self.assertEqual(len(d["root_detections"]),2)
        for det in d["root_detections"]:
            self.assertLess(det["initial_bracket_low"],det["rate"])
            self.assertLess(det["rate"],det["initial_bracket_high"])
            self.assertEqual(det["method"],"sign_change_bisection")
            self.assertLess(abs(det["scaled_residual"]),1e-10)

    def test_near_zero_sample_not_bracket(self):
        d=audit({"cashflows":[{"date":"2021-01-01","amount":-100},{"date":"2022-01-01","amount":110}],"min_rate":.1,"max_rate":.2})
        x=d["root_detections"][0]
        self.assertEqual(x["method"],"near_zero_grid_sample")
        self.assertEqual(x["initial_bracket_low"],x["initial_bracket_high"])

    def test_escaping(self):
        self.data["cashflows"][0]["label"]='"><script>alert(1)</script>&'
        title='<img src=x onerror="alert(1)">'
        html=render_report(self.data,title)
        self.assertNotIn("<script>", html)
        self.assertNotIn("<img src=x", html)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;&amp;",html)
        self.assertIn("&lt;img src=x onerror=&quot;alert(1)&quot;&gt;",html)

    def test_offline_deterministic_accessible(self):
        a=render_report(self.data)
        self.assertEqual(a,render_report(self.data))
        self.assertNotIn("<script",a)
        self.assertNotIn("https://",a)
        self.assertIn('Content-Security-Policy',a)
        self.assertIn('role="img"',a)
        self.assertIn('<th scope="col">',a)
        self.assertIn("<caption>Original source rows",a)
        self.assertIn("Multiple candidate IRRs found",a)

    def test_svg_wellformed(self):
        for svg in (render_curve(self.data),render_curve(self.data,focus=False),render_timeline(self.data)):
            tree=ET.fromstring(svg)
            self.assertEqual(tree.attrib["role"],"img")
            self.assertGreater(len(tree),5)

    def test_no_root(self):
        data={"cashflows":[{"date":"2021-01-01","amount":-100},{"date":"2022-01-01","amount":150}],
              "min_rate":0,"max_rate":.2}
        self.assertIn("No candidate root found",render_report(data))

    def test_very_long_period(self):
        data={"cashflows":[{"date":"0001-01-01","amount":-100},{"date":"9999-01-01","amount":110}]}
        html=render_report(data)
        self.assertNotIn("nan,",html.lower())
        self.assertNotIn("inf,",html.lower())
        self.assertIn('sign(NPV) × ln',html)


class TestCLI(unittest.TestCase):
    def cli(self,*args,stdin=None):
        return subprocess.run([sys.executable,str(SCRIPT),*args],input=stdin,text=True,capture_output=True)

    def test_original_json_exact(self):
        p=self.cli(str(HERE/"example.json"))
        self.assertEqual(p.returncode,0,p.stderr)
        self.assertEqual(p.stdout,(HERE/"example-output.json").read_text())

    def test_csv_equivalence(self):
        p=self.cli("-","--format","csv",stdin=CSV)
        self.assertEqual(p.returncode,0,p.stderr)
        self.assertEqual(json.loads(p.stdout),json.loads((HERE/"example-output.json").read_text()))

    def test_auto_csv_diagnostics_and_html(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/"output.html"
            p=self.cli(str(HERE/"example.csv"),"--html",str(path),"--diagnostics")
            self.assertEqual(p.returncode,0,p.stderr)
            self.assertEqual(len(json.loads(p.stdout)["root_detections"]),2)
            self.assertIn("Multiple candidate IRRs found",path.read_text())

    def test_bounds_override(self):
        p=self.cli("-", "--format", "csv","--max-rate",".05","--min-rate","0",stdin=CSV)
        self.assertEqual(p.returncode,0,p.stderr)
        self.assertEqual(json.loads(p.stdout)["status"],"no_root_found")

    def test_bad_input(self):
        p=self.cli("-","--format","csv",stdin="date,amount\n2021-01-01,broken\n")
        self.assertEqual(p.returncode,2)
        self.assertIn("CSV line 2",p.stderr)
        self.assertEqual(p.stdout,"")

    def test_no_input_overwrite(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/"input.csv"
            path.write_text(CSV)
            p=self.cli(str(path),"--html",str(path))
            self.assertEqual(p.returncode,2)
            self.assertEqual(path.read_text(),CSV)


if __name__=="__main__":
    unittest.main()
