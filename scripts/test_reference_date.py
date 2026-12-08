import json,unittest
from datetime import datetime
from pathlib import Path
from reference_date import plan,comparison_date
CAL=json.loads((Path(__file__).resolve().parents[1]/"config/benchmark-calendar-2024-2026.json").read_text())
def p(s):return plan(datetime.fromisoformat(s),CAL)
class CutoffTests(unittest.TestCase):
    def test_monday(self):
        self.assertEqual(p("2026-12-07T07:00:00+09:00"),{"comparison_date":"2026-12-06","fund_date":"2026-12-06","KOSPI":"2026-12-04","SP500":"2026-12-04"})
    def test_winter(self):
        self.assertEqual(p("2026-12-09T07:00:00+09:00"),{"comparison_date":"2026-12-08","fund_date":"2026-12-08","KOSPI":"2026-12-08","SP500":"2026-12-08"})
    def test_summer(self):
        self.assertEqual(p("2026-08-12T07:00:00+09:00")["SP500"],"2026-08-11")
    def test_asymmetric_holidays(self):
        self.assertEqual(p("2025-10-09T07:00:00+09:00"),{"comparison_date":"2025-10-08","fund_date":"2025-10-08","KOSPI":"2025-10-02","SP500":"2025-10-08"})
    def test_retry_same_day(self):
        self.assertEqual(p("2026-12-07T07:00:00+09:00"),p("2026-12-07T08:00:00+09:00"))
    def test_utc(self):
        self.assertEqual(p("2026-12-06T22:00:00+00:00"),p("2026-12-07T07:00:00+09:00"))
    def test_before_seven(self):
        with self.assertRaises(ValueError):p("2026-12-07T06:59:00+09:00")
    def test_year_end_closures(self):
        self.assertEqual(p("2026-12-28T08:45:00+09:00")["SP500"],"2026-12-24")
        self.assertEqual(p("2026-12-28T08:45:00+09:00")["KOSPI"],"2026-12-24")
    def test_unverified_future_calendar(self):
        with self.assertRaises(ValueError):p("2027-01-04T07:00:00+09:00")
if __name__=="__main__":unittest.main()
