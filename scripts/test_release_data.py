import unittest,json,copy
from check_release_data import audit,ROOT
DAY="2024-01-02"
def fixtures():
    cfg=json.loads((ROOT/"config/target-funds.json").read_text(encoding="utf-8"))
    series=[{"id":f["fund_code"],"name":f["name"],"kind":"fund","currency":"KRW"} for f in cfg["funds"]]
    series += [{"id":"KOSPI","name":"KOSPI","kind":"benchmark","currency":"KRW"},{"id":"SP500","name":"S&P 500","kind":"benchmark","currency":"USD"}]
    for s in series:s["observations"]=[{"date":DAY,"value":"100"}]
    d={"as_of":DAY,"history_start":"2024-01-01","series":series}
    c={k:{"as_of":DAY,"source":"synthetic test only","dates":[DAY]} for k in ("fund","KOSPI","SP500")}
    return d,c
class ReleaseTests(unittest.TestCase):
    def test_complete(self):
        d,c=fixtures();self.assertTrue(audit(d,c)["passed"])
    def test_missing_series(self):
        d,c=fixtures();d["series"].pop();self.assertFalse(audit(d,c)["passed"])
    def test_missing_day(self):
        d,c=fixtures();d["series"][0]["observations"]=[];self.assertFalse(audit(d,c)["passed"])
    def test_calendar(self):
        d,c=fixtures();del c["SP500"];self.assertFalse(audit(d,c)["passed"])
    def test_duplicate(self):
        d,c=fixtures();d["series"][0]["observations"]*=2
        with self.assertRaises(ValueError):audit(d,c)
if __name__=="__main__":unittest.main()
