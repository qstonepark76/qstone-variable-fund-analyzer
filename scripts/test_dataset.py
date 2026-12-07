import unittest
from datetime import date
from build_dataset import build

def row(d, v, **overrides):
    return dict(series_id="sample", name="Synthetic test only", kind="fund", currency="KRW",
                date=d, value=str(v), source_url="https://example.org/", public_use="approved", **{}) | overrides

class DatasetTests(unittest.TestCase):
    def test_three_years(self):
        out=build([row("2022-12-30",900),row("2023-12-29",1000),row("2024-01-02",1010),
                   row("2025-12-31",1200),row("2026-01-02",1260)], date(2026,12,7))
        self.assertEqual(out["years"], [2024,2025,2026])
        series=out["series"][0]
        self.assertEqual(series["observations"][0]["date"],"2024-01-02")
        self.assertEqual(out["history_start"],"2024-01-01")
        self.assertEqual(series["annual"]["2024"]["basis"],"first_observation")
        self.assertEqual(series["annual"]["2024"]["base_date"],"2024-01-02")
        self.assertEqual(series["annual"]["2024"]["points"][0]["return_pct"],0)
        self.assertEqual(series["annual"]["2026"]["points"][0]["return_pct"],5)
    def test_no_pre_2024_only_series(self):
        self.assertEqual(build([row("2023-12-29",1000)],date(2026,12,7))["series"],[])
    def test_no_approval(self):
        with self.assertRaises(ValueError):
            build([row("2025-01-02",100,public_use="pending")],date(2026,12,7))
    def test_future(self):
        with self.assertRaises(ValueError):
            build([row("2027-01-02",100)],date(2026,12,7))
    def test_empty(self):
        self.assertEqual(build([],date(2026,12,7))["status"],"no_data")
    def test_metadata_conflict(self):
        with self.assertRaises(ValueError):
            build([row("2025-01-02",100),row("2025-01-03",101,currency="USD")],date(2026,12,7))
    def test_conflict(self):
        with self.assertRaises(ValueError):
            build([row("2025-01-02",100),row("2025-01-02",101)],date(2026,12,7))

if __name__=="__main__":
    unittest.main()
