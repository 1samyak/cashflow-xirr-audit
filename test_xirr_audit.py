import unittest
import copy
from decimal import Decimal
from xirr_audit import analyze

class TestAudit(unittest.TestCase):
    def f(self,*pairs):
        return analyze({"cashflows":[{"date":d,"amount":a} for d,a in pairs]})
    def test_ambiguous(self):
        r=self.f(("2021-01-01",-100),("2022-01-01",230),("2023-01-01",-132))
        self.assertEqual(r["status"],"ambiguous")
        self.assertAlmostEqual(r["roots"][0],.1,places=7)
        self.assertAlmostEqual(r["roots"][1],.2,places=7)
    def test_unique(self): self.assertAlmostEqual(self.f(("2021-01-01",-250),("2022-01-01",300))["roots"][0],.2,places=7)
    def test_negative(self): self.assertAlmostEqual(self.f(("2021-01-01",-100),("2022-01-01",75))["roots"][0],-.25,places=7)
    def test_netted(self): self.assertAlmostEqual(self.f(("2021-01-01",-60),("2021-01-01",-40),("2022-01-01",110))["roots"][0],.1,places=7)
    def test_no_opposite(self):
        with self.assertRaises(ValueError):self.f(("2021-01-01",50),("2022-01-01",110))
    def test_invalid_date(self):
        with self.assertRaises(ValueError):self.f(("2021-02-30",-100),("2022-01-01",110))
    def test_no_root_in_bounds(self):
        self.assertEqual(analyze({"cashflows":[{"date":"2021-01-01","amount":-100},{"date":"2022-01-01","amount":200}],"min_rate":0,"max_rate":.5})["status"],"no_root_found")

if __name__ == "__main__":
    unittest.main()
