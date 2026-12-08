import json,tempfile,unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from scheduled_refresh import run,build_calendars,ROOT
CAL=json.loads((ROOT/"config/benchmark-calendar-2024-2026.json").read_text())
NOW=datetime.fromisoformat("2026-12-07T08:45:00+09:00")
class ScheduleTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.state=Path(self.tmp.name)/"state.json";self.approval=Path(self.tmp.name)/"approval.json"
        self.state.write_text(json.dumps({"as_of":"2026-12-06","records":[]}))
        self.cfg={"production_enabled":True,"release_approved":True,**{k:{"public_use":"approved","automated_access":"approved","evidence":"SYNTHETIC TEST ONLY"} for k in ("fund","KOSPI","SP500")}}
        self.approval.write_text(json.dumps(self.cfg))
    def no_network(self,*args):self.fail("Unexpected source call")
    def test_idempotent(self):
        self.assertEqual(run(self.state,self.approval,CAL,NOW,self.no_network),{"status":"already_current","as_of":"2026-12-06"})
    def test_before_scheduled_time(self):
        with self.assertRaises(ValueError):run(self.state,self.approval,CAL,datetime.fromisoformat("2026-12-07T08:44:59+09:00"),self.no_network)
    def test_release_gate(self):
        self.cfg["release_approved"]=False;self.approval.write_text(json.dumps(self.cfg))
        with self.assertRaises(ValueError):run(self.state,self.approval,CAL,NOW,self.no_network)
    def test_repository_state_denied(self):
        with self.assertRaises(ValueError):run(ROOT/"data/state.json",self.approval,CAL,NOW,self.no_network)
    def test_real_cutoff_wiring(self):
        self.state.write_text(json.dumps({"as_of":"2026-12-04","records":[]}))
        class Source:
            def fetch(self,start,end):
                return [dict(date=str(end),public_use="pending")]
        def inspect(path,end,cal,fetch,approval):
            self.assertEqual(str(end),"2026-12-06")
            self.assertEqual(cal["fund"]["dates"][-1],"2026-12-06")
            self.assertEqual(cal["KOSPI"]["dates"][-1],"2026-12-04")
            self.assertEqual(cal["SP500"]["dates"][-1],"2026-12-04")
            self.assertEqual(list(fetch(datetime(2026,12,5).date(),end))[0]["public_use"],"approved")
            return {"status":"success"}
        with patch("scheduled_refresh.refresh",side_effect=inspect):
            self.assertEqual(run(self.state,self.approval,CAL,NOW,lambda _:Source()),{"status":"success"})
if __name__=="__main__":unittest.main()
