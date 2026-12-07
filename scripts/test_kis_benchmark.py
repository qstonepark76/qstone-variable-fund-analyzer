import unittest
from datetime import date
from kis_benchmark import parse,windows,compare_calendar
class TestKis(unittest.TestCase):
    def test_both_fields(self):
        for field in ("bstp_nmix_prpr","ovrs_nmix_prpr"):
            data={"rt_cd":"0","output2":[{"stck_bsop_date":"20240102",field:"100.25"},{"stck_bsop_date":""}]}
            self.assertEqual(str(parse(data,field,date(2024,1,1),date(2024,1,31))[date(2024,1,2)]),"100.25")
    def test_bad_close(self):
        for val in ("0","NaN","-1",""):
            with self.assertRaises(ValueError):
                parse({"rt_cd":"0","output2":[{"stck_bsop_date":"20240102","close":val}]},"close",date(2024,1,1),date(2024,1,31))
    def test_duplicate(self):
        row={"stck_bsop_date":"20240102","close":"10"}
        with self.assertRaises(ValueError):parse({"rt_cd":"0","output2":[row,row]},"close",date(2024,1,1),date(2024,1,31))
    def test_windows(self):
        a=list(windows(date(2024,1,1),date(2026,12,4)))
        self.assertEqual(sum((e-s).days+1 for s,e in a),1069)
        self.assertTrue(all((e-s).days<28 for s,e in a))
    def test_calendar_holiday_and_missing(self):
        seen={date(2024,1,2),date(2024,1,4),date(2024,1,5)}
        r=compare_calendar(seen,date(2024,1,1),date(2024,1,7),["2024-01-01"])
        self.assertEqual(r["expected"],4)
        self.assertEqual(r["missing_dates"],["2024-01-03"])
        self.assertEqual(r["coverage_pct"],75)
        self.assertFalse(r["passed"])
    def test_equal_count_wrong_dates(self):
        r=compare_calendar({date(2024,1,1),date(2024,1,3)},date(2024,1,1),date(2024,1,3),["2024-01-01"])
        self.assertEqual(r["expected"],2)
        self.assertEqual(r["matched"],1)
        self.assertEqual(r["unexpected_dates"],["2024-01-01"])
        self.assertFalse(r["passed"])
    def test_calendar_pass(self):
        r=compare_calendar({date(2024,1,2),date(2024,1,3)},date(2024,1,1),date(2024,1,3),["2024-01-01"])
        self.assertEqual(r["coverage_pct"],100)
        self.assertTrue(r["passed"])
    def test_failed_api(self):
        with self.assertRaises(ValueError):parse({"rt_cd":"1"},"close",date(2024,1,1),date(2024,1,31))
if __name__=="__main__":unittest.main()
