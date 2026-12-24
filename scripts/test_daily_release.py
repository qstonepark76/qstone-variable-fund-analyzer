"""Offline checks: replays already published days and simulates the 2027 rollover."""
import copy,json,os,unittest
from datetime import date,datetime,timedelta,timezone
from decimal import Decimal
from unittest.mock import patch
import daily_release as R
import market_sources as M
from refresh_guard import approved
CAL=json.loads(R.CALENDAR.read_text(encoding="utf-8"))
DASH=json.loads(R.DASHBOARD.read_text(encoding="utf-8"))
MARKET=json.loads(R.MARKET.read_text(encoding="utf-8"))
D=date.fromisoformat

def rollback(data,day):
    data=copy.deepcopy(data)
    for s in data["series"]:
        s["observations"]=[o for o in s["observations"] if o["date"]<=day]
        s["latest_date"]=s["observations"][-1]["date"]
        for y,a in list(s["annual"].items()):
            a["points"]=[p for p in a["points"] if p["date"]<=day]
            if not a["points"] and y>day[:4]:del s["annual"][y]
    data["as_of"]=day
    return data

def raw_from(*files,start):
    """Source-like values: rebased series are put on another scale."""
    return {s["id"]:{D(o["date"]):Decimal(str(o["value"]))*(1 if s["id"] in R.LEVELS else Decimal("13.7"))
        for o in s["observations"] if o["date"]>=start} for f in files for s in f["series"]}

def future(end):
    raw=raw_from(DASH,MARKET,start=(D(DASH["as_of"])-timedelta(days=7)).isoformat())
    for f in (DASH,MARKET):
        for s in f["series"]:
            prev=D(DASH["as_of"]);value=raw[s["id"]][max(raw[s["id"]])]
            want=R.days(prev,end) if s["kind"]=="fund" else sorted(R.expected_sessions(CAL,s["id"],prev,end))
            for i,d in enumerate(x for x in want if x>prev):raw[s["id"]][d]=value*(1+Decimal(i%5)/1000)
    return raw

class DailyRelease(unittest.TestCase):
    def setUp(self):
        self.end=DASH["as_of"]
        self.old=(D(self.end)-timedelta(days=6)).isoformat()
        self.start=(D(self.old)-timedelta(days=7)).isoformat()
        self.raw=raw_from(DASH,MARKET,start=self.start)
    def build(self,raw=None):
        return R.build(rollback(DASH,self.old),rollback(MARKET,self.old),raw or self.raw,D(self.end),CAL)
    def close(self,a,b,path=""):
        if isinstance(a,dict):
            self.assertEqual(set(a),set(b),path)
            for k in a:self.close(a[k],b[k],path+"/"+k)
        elif isinstance(a,list):
            self.assertEqual(len(a),len(b),path)
            for i,(x,y) in enumerate(zip(a,b)):self.close(x,y,f"{path}[{i}]")
        elif isinstance(a,float) or isinstance(b,float):self.assertLess(abs(a-b),2e-6,path)
        else:self.assertEqual(a,b,path)
    def test_replay_reproduces_published_files(self):
        if self.old[:4]!=self.end[:4]:self.skipTest("replay window crosses a year")
        new=self.build();self.close(new[0],DASH);self.close(new[1],MARKET)
    def test_inputs_not_modified(self):
        a,b=rollback(DASH,self.old),rollback(MARKET,self.old);x,y=copy.deepcopy(a),copy.deepcopy(b)
        R.build(a,b,self.raw,D(self.end),CAL);self.assertEqual((a,b),(x,y))
    def test_revised_source_rejected(self):
        for sid in ("KLVL7268055","KOSPI","GOLD","USDKRW","US10Y"):
            raw=copy.deepcopy(self.raw);raw[sid][min(raw[sid])]*=Decimal("1.001")
            with self.assertRaisesRegex(ValueError,sid):self.build(raw)
    def test_missing_new_day_rejected(self):
        for s in DASH["series"]+MARKET["series"]:
            raw=copy.deepcopy(self.raw);del raw[s["id"]][D(s["latest_date"])]
            with self.assertRaisesRegex(ValueError,s["id"]):self.build(raw)
    def test_year_rollover(self):
        dash,market=R.build(DASH,MARKET,future(date(2027,1,5)),date(2027,1,5),CAL)
        self.assertEqual(dash["years"],[2025,2026,2027])
        for s in dash["series"]:
            self.assertEqual(set(s["annual"]),{"2025","2026","2027"})
            self.assertEqual(s["annual"]["2027"]["base_date"][:4],"2026")
            self.assertTrue(s["annual"]["2027"]["points"])
        fx=next(s for s in market["series"] if s["id"]=="USDKRW")
        self.assertEqual([p["date"] for a in fx["annual"].values() for p in a["points"]],[o["date"] for o in fx["observations"]])
    def test_new_year_day_has_no_index_points(self):
        dash,_=R.build(DASH,MARKET,future(date(2027,1,1)),date(2027,1,1),CAL)
        k=next(s for s in dash["series"] if s["id"]=="KOSPI")
        self.assertEqual(k["annual"]["2027"],{"status":"no_observations","base_date":"2026-12-30","basis":"prior_year_close","points":[]})
    def test_approval_recorded(self):self.assertTrue(approved(R.APPROVAL))

class Sources(unittest.TestCase):
    def test_ecos(self):
        row={"STAT_CODE":"817Y002","ITEM_CODE1":"010210000","TIME":"20261222","DATA_VALUE":"3.651"}
        with patch.dict(os.environ,{"ECOS_API_KEY":"TEST"}):
            f=lambda rows:lambda url:json.dumps(rows).encode()
            self.assertEqual(M.ecos("KR10Y",D("2026-12-20"),D("2026-12-22"),f({"StatisticSearch":{"row":[row]}})),{D("2026-12-22"):Decimal("3.651")})
            with self.assertRaisesRegex(ValueError,"INFO-100"):M.ecos("KR10Y",D("2026-12-20"),D("2026-12-22"),f({"RESULT":{"CODE":"INFO-100"}}))
        with patch.dict(os.environ,{"ECOS_API_KEY":""}),self.assertRaisesRegex(ValueError,"not registered"):M.ecos("KR10Y",D("2026-12-20"),D("2026-12-22"))
    def test_retries_dropped_connection(self):
        import io
        from urllib.error import URLError
        calls=[]
        def opener(req,timeout):
            calls.append(1)
            if len(calls)<3:raise URLError(TimeoutError())
            return io.BytesIO(b"ok")
        self.assertEqual(M.get("https://example.com/",opener=opener,sleep=lambda s:None),b"ok")
        def down(req,timeout):raise URLError(TimeoutError())
        with self.assertRaisesRegex(ValueError,"failed 5 times"):M.get("https://example.com/",opener=down,sleep=lambda s:None)
    def test_treasury(self):
        xml=b'<feed xmlns:d="http://schemas.microsoft.com/ado/2007/08/dataservices" xmlns:m="http://schemas.microsoft.com/ado/2007/08/dataservices/metadata"><m:properties><d:NEW_DATE>2026-12-01T00:00:00</d:NEW_DATE><d:BC_10YEAR>5.06</d:BC_10YEAR></m:properties></feed>'
        self.assertEqual(M.treasury(D("2026-12-01"),D("2026-12-03"),lambda u:xml),{D("2026-12-01"):Decimal("5.06")})
    def test_gold_waits_for_close(self):
        def reply(at):return lambda u:json.dumps({"symbol":"XAUUSD","interval":"daily","currency":"USD","unit":"troy_oz","updated_at":at,"points":[{"d":"2026-12-22","c":3599.39},{"d":"2026-12-23","c":3624.84},{"d":"2026-12-24","c":3625.48}]}).encode()
        self.assertEqual(max(M.gold(D("2026-12-22"),D("2026-12-23"),reply("2026-12-23T22:01:03.159Z"))),D("2026-12-23"))
        with self.assertRaisesRegex(ValueError,"not final"):M.gold(D("2026-12-22"),D("2026-12-23"),reply("2026-12-23T20:01:03.159Z"))
    def test_bond_holidays(self):
        for d in ("2024-10-14","2024-11-11","2025-10-13","2025-11-11","2026-10-12","2026-11-11"):self.assertTrue(M.us_bond_holiday(D(d)))
        self.assertFalse(M.us_bond_holiday(D("2026-12-23")))
if __name__=="__main__":unittest.main()
