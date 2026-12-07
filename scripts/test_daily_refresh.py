import json,tempfile,unittest
from pathlib import Path
from datetime import date
from daily_refresh import refresh,merge_records
from check_release_data import ROOT
class DailyRefreshTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        base=Path(self.tmp.name)
        self.state=base/"private.json";self.approval=base/"approval.json"
        self.approval.write_text(json.dumps({"production_enabled":True,**{k:{"public_use":"approved","automated_access":"approved","evidence":"SYNTHETIC TEST ONLY"} for k in ("fund","KOSPI","SP500")}}))
        cfg=json.loads((ROOT/"config/target-funds.json").read_text())
        ids=[(x["fund_code"],x["name"],"fund","KRW") for x in cfg["funds"]]+[("KOSPI","KOSPI","benchmark","KRW"),("SP500","S&P 500","benchmark","USD")]
        self.old=[dict(series_id=i,name=n,kind=k,currency=c,date="2024-01-02",value="100",source_url="https://example.com/test",public_use="approved") for i,n,k,c in ids]
        self.delta=[dict(r,date="2024-01-03",value="101") for r in self.old]
        self.state.write_text(json.dumps({"as_of":"2024-01-02","records":self.old}))
        self.before=self.state.read_bytes()
        self.cal={k:{"source":"SYNTHETIC TEST ONLY","as_of":"2024-01-03","dates":["2024-01-02","2024-01-03"]} for k in ("fund","KOSPI","SP500")}
    def run_refresh(self,rows):
        return refresh(self.state,date(2024,1,3),self.cal,lambda a,b:rows,self.approval)
    def test_success(self):
        r=self.run_refresh(self.delta)
        self.assertEqual(r["series"],32)
        self.assertEqual(r["min_coverage_pct"],100)
        s=json.loads(self.state.read_text())
        self.assertEqual(s["as_of"],"2024-01-03")
        self.assertEqual(len(s["records"]),64)
        self.assertEqual(len(s["dashboard"]["series"]),32)
    def test_missing_preserves_bytes(self):
        with self.assertRaises(ValueError):self.run_refresh(self.delta[:-1])
        self.assertEqual(self.state.read_bytes(),self.before)
    def test_bad_value_preserves_bytes(self):
        with self.assertRaises(ValueError):self.run_refresh([*self.delta[:-1],dict(self.delta[-1],value="0")])
        self.assertEqual(self.state.read_bytes(),self.before)
    def test_unapproved_never_fetches(self):
        self.approval.write_text("{}")
        def fail(*args):self.fail("Network callback invoked")
        with self.assertRaises(ValueError):refresh(self.state,date(2024,1,3),self.cal,fail,self.approval)
        self.assertEqual(self.state.read_bytes(),self.before)
    def test_stale_calendar(self):
        self.cal["SP500"]["as_of"]="2024-01-02"
        with self.assertRaises(ValueError):self.run_refresh(self.delta)
        self.assertEqual(self.state.read_bytes(),self.before)
    def test_conflicting_duplicate(self):
        with self.assertRaises(ValueError):merge_records(self.old,[dict(self.old[0],value="101")])
if __name__=="__main__":unittest.main()
