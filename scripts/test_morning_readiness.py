import json,unittest
from datetime import datetime
from morning_readiness import check,ROOT,TARGETS
CAL=json.loads((ROOT/"config/benchmark-calendar-2024-2026.json").read_text())
class Source:
    def __init__(self,calendar):pass
    def fetch(self,start,end):
        self.start=start;self.end=end
        return [{"series_id":t["fund_code"],"date":str(end)} for t in TARGETS]+[{"series_id":k,"date":str(start)} for k in ("KOSPI","SP500")]
class Missing(Source):
    def fetch(self,start,end):return super().fetch(start,end)[:-1]
class ReadinessTests(unittest.TestCase):
    def test_weekday(self):
        r=check(datetime.fromisoformat("2026-12-08T07:00:00+09:00"),CAL,Source)
        self.assertEqual(r["comparison_date"],"2026-12-07")
        self.assertEqual(r["ready_series"],32)
        self.assertTrue(r["passed"])
    def test_monday(self):
        r=check(datetime.fromisoformat("2026-12-07T07:00:00+09:00"),CAL,Source)
        self.assertEqual(r["source_dates"]["SP500"],"2026-12-04")
        self.assertEqual(r["ready_series"],32)
    def test_missing(self):
        r=check(datetime.fromisoformat("2026-12-08T07:00:00+09:00"),CAL,Missing)
        self.assertFalse(r["passed"])
        self.assertEqual(r["missing_series"],["SP500"])
if __name__=="__main__":unittest.main()
