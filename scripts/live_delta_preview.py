"""Read-only actual-data increment rehearsal; no source values saved or exported."""
import argparse,json,os,re,time
from datetime import date,timedelta,datetime
from urllib.request import build_opener,HTTPCookieProcessor
from http.cookiejar import CookieJar
from fund_range import fetch as fetch_fund,TARGETS,ROOT as FUND_URL
from kis_benchmark import ROOT,issue_token,request,parse
from integration_preview import records,days
from daily_refresh import prepare_refresh
from refresh_guard import run_with_retry
from reference_date import plan,SEOUL

class DeltaSource:
    def __init__(self,calendar):
        self.calendar=calendar
        self.config=json.loads((ROOT/"config/benchmark-sources.json").read_text())
        self.opener=build_opener(HTTPCookieProcessor(CookieJar()))
        self.key=os.environ["KIS_FUND_APP_KEY"]
        self.secret=os.environ["KIS_FUND_APP_SECRET"]
        self.token=None
    def fetch(self,start,end):
        if not date.fromisoformat(self.calendar["start"])<=start<=end<=date.fromisoformat(self.calendar["end"]):
            raise ValueError("Verified calendar does not cover refresh")
        out=[]
        for t in TARGETS:
            rows,invalid=fetch_fund(self.opener,t,start,end)
            if invalid or set(rows)!=set(days(start,end)):raise ValueError("Fund delta incomplete: "+t["name"])
            out.extend(records(rows,t["fund_code"],t["name"],"fund","KRW",FUND_URL+"list.do"))
            time.sleep(2)
        if not self.token:self.token=issue_token(self.key,self.secret)
        for s in self.config["series"]:
            closed={date.fromisoformat(x) for x in self.calendar[s["id"]]["closures"]}
            expected={d for d in days(start,end) if d.weekday()<5 and d not in closed}
            if not expected:continue
            if (end-start).days>14:raise ValueError("Delta range exceeds supported window")
            headers={"authorization":"Bearer "+self.token,"appkey":self.key,"appsecret":self.secret,"tr_id":s["tr_id"],"custtype":"P","content-type":"application/json"}
            result={}
            for offset in (0,3,7):
                first=max(date.fromisoformat(self.calendar["start"]),start-timedelta(days=offset))
                params={"FID_COND_MRKT_DIV_CODE":s["market"],"FID_INPUT_ISCD":s["symbol"],"FID_INPUT_DATE_1":first.strftime("%Y%m%d"),"FID_INPUT_DATE_2":end.strftime("%Y%m%d"),"FID_PERIOD_DIV_CODE":"D"}
                payload,cont=request(s["api_path"],params,headers)
                if cont in ("M","F"):raise ValueError("Unexpected pagination")
                if s["id"]=="SP500":
                    name=re.sub(r"[^A-Z0-9]","",str(payload.get("output1",{}).get("hts_kor_isnm","")).upper())
                    if "SP500" not in name and "SANDP500" not in name:raise ValueError("Wrong index identity")
                for d,v in parse(payload,s["close_field"],first,end).items():
                    if d<start:continue
                    if d not in expected:raise ValueError("Unexpected benchmark date")
                    if d in result and result[d]!=v:raise ValueError("Conflicting benchmark delta")
                    result[d]=v
                time.sleep(1)
                if set(result)==expected:break
            if set(result)!=expected:raise ValueError("Benchmark delta incomplete: "+s["id"])
            out.extend(records(result,s["id"],s["name"],"benchmark",s["currency"],"https://apiportal.koreainvestment.com/apiservice-category"))
        return out
def main():
    cal=json.loads((ROOT/"config/benchmark-calendar-2024-2026.json").read_text())
    p=argparse.ArgumentParser()
    p.add_argument("--run-at",default="2026-12-07T07:00:00+09:00")
    p.add_argument("--previous",default="2026-12-04",type=date.fromisoformat)
    a=p.parse_args()
    run_at=datetime.fromisoformat(a.run_at)
    cutoff=plan(run_at,cal)
    end=date.fromisoformat(cutoff["comparison_date"])
    start=date(2026,12,1);previous_day=a.previous
    if not start<=previous_day<end<datetime.now(SEOUL).date():raise ValueError("Historical rehearsal only")
    print(json.dumps({"comparison_plan":cutoff}),flush=True)
    source=DeltaSource(cal)
    previous={"as_of":previous_day.isoformat(),"records":source.fetch(start,previous_day)}
    calendars={}
    for k in ("fund","KOSPI","SP500"):
        closures={date.fromisoformat(x) for x in cal[k]["closures"]} if k!="fund" else set()
        expected=[d.isoformat() for d in days(start,end) if k=="fund" or (d.weekday()<5 and d not in closures)]
        calendars[k]={"source":"bounded historical rehearsal, verified exchange calendar" if k!="fund" else "observed KLIA daily rows, publication frequency unverified","as_of":end.isoformat(),"dates":expected}
    before=json.dumps(previous,sort_keys=True)
    result=[]
    def runner(_):
        try:
            state,report=prepare_refresh(previous,end,calendars,source.fetch,preview=True)
            if state["dashboard"]["status"]!="private_preview_only":raise ValueError("Invalid preview mode")
            for s in state["dashboard"]["series"]:
                expected=cutoff["fund_date"] if s["kind"]=="fund" else cutoff[s["id"]]
                if s["latest_date"]!=expected:raise ValueError("Cutoff source date mismatch")
            if json.dumps(previous,sort_keys=True)!=before:raise ValueError("Old state mutated")
            result.append(report)
            return 0
        except Exception as exc:
            print("Delta attempt failed: "+type(exc).__name__,flush=True)
            return 1
    outcome=run_with_retry(["live-preview"],runner)
    print(json.dumps({"stage14_live_delta":outcome,"report":result[-1] if result else None,"scope":f"{start} to {end}; in memory, no storage or publication"}),flush=True)
    if outcome["status"]!="success":
        print("::error::Stage 14 preview failed after three attempts",flush=True)
        raise SystemExit(1)
if __name__=="__main__":main()
