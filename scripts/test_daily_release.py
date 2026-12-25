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

def synthetic(sid,start,end):
    """Test values only; real closes are never stored in tests."""
    base={"NASDAQ100":16000,"ACWI":15000}[sid]
    return {d:Decimal(base+i*7+(i*i)%311) for i,d in enumerate(sorted(R.expected_sessions(CAL,sid,start,end)))}
for info in R.FILLED:
    if all(s["id"]!=info["id"] for s in MARKET["series"]):
        MARKET=R.add_filled(MARKET,info,synthetic(info["id"],R.HISTORY_START,D(MARKET["as_of"])),CAL)
def without(market,sid):
    market=copy.deepcopy(market);market["series"]=[s for s in market["series"] if s["id"]!=sid];return market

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
        for sid in ("KLVL7268055","KOSPI","NASDAQ100","ACWI","GOLD","USDKRW","US10Y"):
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
        for sid in ("USDKRW","NASDAQ100","ACWI"):
            s=next(s for s in market["series"] if s["id"]==sid)
            self.assertEqual([p["date"] for a in s["annual"].values() for p in a["points"]],[o["date"] for o in s["observations"]])
            self.assertEqual(s["annual"]["2027"]["base_date"],"2026-12-30" if sid=="USDKRW" else "2026-12-31")
    def test_new_year_day_has_no_index_points(self):
        dash,_=R.build(DASH,MARKET,future(date(2027,1,1)),date(2027,1,1),CAL)
        k=next(s for s in dash["series"] if s["id"]=="KOSPI")
        self.assertEqual(k["annual"]["2027"],{"status":"no_observations","base_date":"2026-12-30","basis":"prior_year_close","points":[]})
    def test_token_retries_dropped_connection_only(self):
        import kis_benchmark
        drop=SystemExit("KIS token connection failed")
        with patch.dict(os.environ,{"KIS_FUND_APP_KEY":"T","KIS_FUND_APP_SECRET":"T"}),patch.object(kis_benchmark,"issue_token") as issue:
            issue.side_effect=[drop,"token"];cache=[]
            self.assertEqual((R.kis_token(cache,lambda s:None),R.kis_token(cache),issue.call_count),("token","token",2))
            for error,calls in ((drop,3),(SystemExit("KIS token HTTP 403"),1)):
                issue.reset_mock();issue.side_effect=error
                with self.assertRaises(SystemExit):R.kis_token([],lambda s:None)
                self.assertEqual(issue.call_count,calls)
    def test_first_fill(self):
        end=D(MARKET["as_of"]);order=[s["id"] for s in MARKET["series"]]
        self.assertEqual(order[:2],["NASDAQ100","ACWI"])
        for info in R.FILLED:
            sid=info["id"];bare=without(MARKET,sid);raw=synthetic(sid,R.HISTORY_START,end)
            new=R.add_filled(bare,info,raw,CAL);s=next(s for s in new["series"] if s["id"]==sid)
            self.assertEqual([s["id"] for s in new["series"]],order)
            self.assertEqual(len(bare["series"]),5)
            self.assertEqual((s["observations"][0],s["latest_date"]),({"date":"2024-01-02","value":100.0},max(raw).isoformat()))
            self.assertEqual({y:(a["base_date"],a["basis"]) for y,a in s["annual"].items() if y<="2026"},{"2024":("2024-01-02","first_observation"),"2025":("2024-12-31","previous_year_end"),"2026":("2025-12-31","previous_year_end")})
            self.assertNotIn(float(raw[min(raw)]),[o["value"] for o in s["observations"]])
            del raw[D("2025-06-10")]
            with self.assertRaisesRegex(ValueError,"does not match"):R.add_filled(bare,info,raw,CAL)
            with self.assertRaisesRegex(ValueError,"already published"):R.add_filled(MARKET,info,raw,CAL)
    def test_first_fill_then_new_day(self):
        """A fill up to the published day continues with the ordinary daily step."""
        for info in R.FILLED:
            sid=info["id"];source=synthetic(sid,R.HISTORY_START,D(self.end))
            market=R.add_filled(without(rollback(MARKET,self.old),sid),info,{d:v for d,v in source.items() if d<=D(self.old)},CAL)
            raw=dict(self.raw);raw[sid]={d:v for d,v in source.items() if d.isoformat()>=self.start}
            s=next(s for s in R.build(rollback(DASH,self.old),market,raw,D(self.end),CAL)[1]["series"] if s["id"]==sid)
            for o in s["observations"]:self.assertAlmostEqual(o["value"],float(source[D(o["date"])]/source[min(source)]*100),6)
    def test_publication_needs_approval(self):
        """Nothing may be written or fetched for release until the public-use check is recorded."""
        import sys,tempfile
        from pathlib import Path
        for sid in ("NASDAQ100","ACWI"):
            record=json.loads(R.APPROVAL.read_text(encoding="utf-8"));record[sid]={"public_use":"pending","evidence":""}
            with tempfile.TemporaryDirectory() as t:
                path=Path(t)/"approval.json";path.write_text(json.dumps(record),encoding="utf-8")
                with patch.object(R,"APPROVAL",path),patch.object(sys,"argv",["daily_release.py","--write"]),patch.object(R,"fetch_filled",side_effect=AssertionError),patch.object(R,"collect",side_effect=AssertionError):
                    with self.assertRaisesRegex(SystemExit,sid):R.main()
    def test_approval_recorded(self):self.assertTrue(approved(R.APPROVAL))

class Sources(unittest.TestCase):
    def test_ecos(self):
        row={"STAT_CODE":"817Y002","ITEM_CODE1":"010210000","TIME":"20261222","DATA_VALUE":"3.651"}
        with patch.dict(os.environ,{"ECOS_API_KEY":"TEST"}):
            f=lambda rows:lambda url:json.dumps(rows).encode()
            self.assertEqual(M.ecos("KR10Y",D("2026-12-20"),D("2026-12-22"),f({"StatisticSearch":{"row":[row]}})),{D("2026-12-22"):Decimal("3.651")})
            with self.assertRaisesRegex(ValueError,"INFO-100"):M.ecos("KR10Y",D("2026-12-20"),D("2026-12-22"),f({"RESULT":{"CODE":"INFO-100"}}))
        with patch.dict(os.environ,{"ECOS_API_KEY":""}),self.assertRaisesRegex(ValueError,"not registered"):M.ecos("KR10Y",D("2026-12-20"),D("2026-12-22"))
    def test_nasdaq100_identity(self):
        for name in ("나스닥 100","NASDAQ 100","나스닥100지수"):self.assertTrue(M.is_nasdaq100(name),name)
        for name in ("","나스닥 종합","나스닥 종합지수","NASDAQ COMPOSITE","나스닥 100 선물","나스닥 100 동일가중","S&P 100","나스닥 1000"):self.assertFalse(M.is_nasdaq100(name),name)
    def nasdaq(self,name="나스닥 100",hide=(),always=(),drops=0):
        """Fake KIS: `hide` days are left out of wide windows, `always` days never appear."""
        start,end=D("2026-11-02"),D("2026-12-23");want=R.expected_sessions(CAL,"NASDAQ100",start,end)
        left=[drops]
        def fetch(path,params,headers):
            if left[0]:left[0]-=1;raise TimeoutError()
            a,b=(datetime.strptime(params[k],"%Y%m%d").date() for k in ("FID_INPUT_DATE_1","FID_INPUT_DATE_2"))
            rows=[{"stck_bsop_date":f"{d:%Y%m%d}","ovrs_nmix_prpr":"100"} for d in R.days(a,b) if d in want and d.isoformat() not in always and not (d.isoformat() in hide and (b-a).days>10)]
            return {"rt_cd":"0","output1":{"hts_kor_isnm":name},"output2":rows},""
        with patch.dict(os.environ,{"KIS_FUND_APP_KEY":"T","KIS_FUND_APP_SECRET":"T"}):
            return want,M.nasdaq100(start,end,want,"T",fetch,lambda s:None)
    def test_nasdaq100_reads_every_session(self):
        want,got=self.nasdaq(hide=("2026-11-10","2026-12-22"));self.assertEqual(set(got),want)
        want,got=self.nasdaq(drops=2);self.assertEqual(set(got),want)
        with self.assertRaisesRegex(ValueError,"connection failed 3 times"):self.nasdaq(drops=3)
        with self.assertRaisesRegex(ValueError,"missing: 2026-11-10"):self.nasdaq(always=("2026-11-10",))
        with self.assertRaisesRegex(ValueError,"not Nasdaq 100"):self.nasdaq(name="나스닥 종합")
    def acwi(self,code="DNASACWI",drops=0,change=None):
        """Fake KIS: 100 rows a page, newest first, reaching further back than asked."""
        start,end=D("2026-06-01"),D("2026-12-23");want=R.expected_sessions(CAL,"ACWI",start,end)
        table={d:"100" for d in R.expected_sessions(CAL,"ACWI",D("2026-01-02"),end)};(change or (lambda t:None))(table);left=[drops]
        def fetch(path,params,headers):
            if left[0]:left[0]-=1;raise TimeoutError()
            self.assertEqual((params["SYMB"],params["MODP"]),("ACWI","0"))
            last=datetime.strptime(params["BYMD"],"%Y%m%d").date()
            rows=[{"xymd":f"{d:%Y%m%d}","clos":table[d]} for d in sorted(table,reverse=True) if d<=last][:100]
            return {"rt_cd":"0","output1":{"rsym":code},"output2":rows},""
        with patch.dict(os.environ,{"KIS_FUND_APP_KEY":"T","KIS_FUND_APP_SECRET":"T"}):
            return want,M.acwi(start,end,want,"T",fetch,lambda s:None)
    def test_acwi_reads_every_session(self):
        for drops in (0,2):
            want,got=self.acwi(drops=drops);self.assertEqual(set(got),want)
        with self.assertRaisesRegex(ValueError,"connection failed 3 times"):self.acwi(drops=3)
        with self.assertRaisesRegex(ValueError,"identity"):self.acwi(code="DNASACWX")
        with self.assertRaisesRegex(ValueError,"missing: 2026-11-10"):self.acwi(change=lambda t:t.pop(D("2026-11-10")))
        with self.assertRaisesRegex(ValueError,"outside the US calendar: 2026-11-08"):self.acwi(change=lambda t:t.update({D("2026-11-08"):"100"}))
        with self.assertRaisesRegex(ValueError,"share split"):self.acwi(change=lambda t:t.update({d:"50" for d in t if d>=D("2026-12-01")}))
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
