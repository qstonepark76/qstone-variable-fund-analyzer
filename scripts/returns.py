"""Pure return calculations. No external data and no publishing."""
from bisect import bisect_right
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation

def normalize(rows):
    """Rows: (ISO date, positive NAV/close). Reject conflicting duplicates."""
    out = {}
    for day, value in rows:
        d = date.fromisoformat(day) if isinstance(day, str) else day
        v = Decimal(str(value))
        if not v.is_finite() or v <= 0:
            raise ValueError("Invalid NAV")
        if d in out and out[d] != v:
            raise ValueError("Conflicting duplicate")
        out[d] = v
    return sorted(out.items())

def pct(base, end):
    return (end / base - 1) * 100

def ytd(rows, year, as_of=None, max_base_age_days=10, history_start=None):
    """Return only actual observed points; no forward-filled dates.
    Missing/stale prior-year base means no YTD. Age guard is provisional."""
    values = normalize(rows)
    if history_start is not None:
        values = [(d,v) for d,v in values if d >= history_start]
    first = date(year, 1, 1)
    last = min(date(year, 12, 31), as_of or date.today())
    cutoff = first - timedelta(days=1)
    idx = bisect_right([d for d, _ in values], cutoff) - 1
    basis = "prior_year_close"
    if history_start == first:
        first_rows = [(d,v) for d,v in values if first <= d <= last]
        if not first_rows or (first_rows[0][0]-first).days > max_base_age_days:
            return {"status":"missing_base","base_date":None,"points":[]}
        base_date, base = first_rows[0]
        basis = "first_observation"
    else:
        if idx < 0 or (cutoff - values[idx][0]).days > max_base_age_days:
            return {"status": "missing_base", "base_date": None, "points": []}
        base_date, base = values[idx]
    points = [{"date": d.isoformat(), "return_pct": float(pct(base, v))}
              for d, v in values if first <= d <= last]
    return {"status": "ok" if points else "no_observations",
            "base_date": base_date.isoformat(), "basis": basis, "points": points}

def period(rows, start, end, max_gap_days=10):
    """As-of prices at requested endpoints; return actual observation dates."""
    if start >= end:
        raise ValueError("Start must precede end")
    values = normalize(rows)
    dates = [d for d, _ in values]
    a, b = bisect_right(dates, start)-1, bisect_right(dates, end)-1
    if a < 0 or b <= a or (start-dates[a]).days > max_gap_days or (end-dates[b]).days > max_gap_days:
        return {"status": "insufficient_data", "return_pct": None}
    return {"status": "ok", "start_date": dates[a].isoformat(),
            "end_date": dates[b].isoformat(), "return_pct": float(pct(values[a][1], values[b][1]))}

def comparison_years(as_of):
    return list(range(as_of.year-2, as_of.year+1))

if __name__ == "__main__":
    import unittest
    class TestReturns(unittest.TestCase):
        def setUp(self):
            self.rows = [("2023-12-29", 1000), ("2024-01-02", 1010),
                         ("2024-12-30", 1100), ("2025-01-02", 990),
                         ("2025-12-31", 1200), ("2026-01-02", 1260)]
        def test_ytd(self):
            for year, expected in [(2024, 1), (2025, -10), (2026, 5)]:
                result = ytd(self.rows, year, date(2026,12,7))
                self.assertEqual(result["points"][0]["return_pct"], expected)
        def test_missing_base(self):
            self.assertEqual(ytd(self.rows[1:], 2024)["status"], "missing_base")
            self.assertEqual(ytd(self.rows[:2], 2026)["status"], "missing_base")
        def test_future_cutoff(self):
            self.assertEqual(ytd(self.rows, 2026, date(2026,1,1))["points"], [])
        def test_period(self):
            self.assertEqual(period(self.rows, date(2023,12,31), date(2024,1,2))["return_pct"], 1)
            self.assertEqual(period(self.rows, date(2023,1,1), date(2024,1,2))["status"], "insufficient_data")
        def test_conflicting_duplicate(self):
            with self.assertRaises(ValueError):
                normalize([("2025-01-02", 100), ("2025-01-02", 101)])
        def test_bad_nav(self):
            with self.assertRaises(ValueError):
                normalize([("2025-01-02", 0)])
        def test_rollover(self):
            self.assertEqual(comparison_years(date(2027,1,1)), [2025,2026,2027])
    unittest.main()
