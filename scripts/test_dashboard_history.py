import unittest
from datetime import date
from decimal import Decimal
from build_dataset import build
from returns import period
class DashboardHistoryTests(unittest.TestCase):
    def records(self):
        return [dict(series_id="KOSPI",name="KOSPI",kind="benchmark",currency="KRW",date=d,value=v,source_url="https://example.com/source",public_use="approved") for d,v in [("2024-01-02","2500"),("2024-12-30","2600"),("2025-12-30","2800"),("2026-12-30","2900"),("2027-01-04","3000")]]
    def test_history_retained_and_normalized(self):
        data=build(self.records(),date(2027,1,4));s=data["series"][0]
        self.assertEqual(data["years"],[2025,2026,2027])
        self.assertEqual(s["observation_basis"],"first_observation_100")
        self.assertEqual(s["observations"][0]["date"],"2024-01-02")
        self.assertEqual(Decimal(s["observations"][0]["value"]),100)
        self.assertEqual(Decimal(s["observations"][-1]["value"]),120)
        self.assertEqual(period([(x["date"],x["value"]) for x in s["observations"]],date(2024,1,4),date(2027,1,4))["return_pct"],20)
    def test_unapproved_still_rejected(self):
        rows=self.records();rows[0]["public_use"]="pending"
        with self.assertRaises(ValueError):build(rows,date(2027,1,4))
if __name__=="__main__":unittest.main()
