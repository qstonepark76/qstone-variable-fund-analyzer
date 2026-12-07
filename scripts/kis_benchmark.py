"""Read-only KIS benchmark diagnostics. No values persisted or logged.
Credentials must be supplied independently; no other repository access.
"""
import argparse,json,os,time,re
from datetime import date,timedelta
from decimal import Decimal,InvalidOperation
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.parse import urlencode
from urllib.error import HTTPError,URLError
ROOT=Path(__file__).resolve().parents[1]
BASE="https://openapi.koreainvestment.com:9443"
START=date(2024,1,1)
def parse(payload,field,start,end):
    if str(payload.get("rt_cd"))!="0":raise ValueError("KIS response unsuccessful")
    rows=payload.get("output2")
    if not isinstance(rows,list):raise ValueError("Missing output2")
    out={}
    for row in rows:
        if not row or not row.get("stck_bsop_date"):continue
        raw=row["stck_bsop_date"]
        if not re.fullmatch(r"[0-9]{8}",raw):raise ValueError("Invalid date")
        d=date(int(raw[:4]),int(raw[4:6]),int(raw[6:]))
        if not start<=d<=end:raise ValueError("Date outside requested window")
        try:v=Decimal(str(row[field]))
        except (KeyError,InvalidOperation):raise ValueError("Invalid close") from None
        if not v.is_finite() or v<=0 or d in out:raise ValueError("Invalid or duplicate close")
        out[d]=v
    return out
def windows(start,end):
    while start<=end:
        last=min(end,start+timedelta(days=27))
        yield start,last
        start=last+timedelta(days=1)
def request(path,params,headers):
    req=Request(BASE+path+"?"+urlencode(params),headers=headers)
    with urlopen(req,timeout=30) as res:return json.load(res),res.headers.get("tr_cont","")
def issue_token(key,secret):
    req=Request(BASE+"/oauth2/tokenP",data=json.dumps({"grant_type":"client_credentials","appkey":key,"appsecret":secret}).encode(),headers={"Content-Type":"application/json"},method="POST")
    try:
        with urlopen(req,timeout=30) as res:payload=json.load(res)
    except HTTPError as exc:raise SystemExit("KIS token HTTP "+str(exc.code)) from None
    except (URLError,TimeoutError):raise SystemExit("KIS token connection failed") from None
    token=payload.get("access_token")
    if not isinstance(token,str) or not token:raise SystemExit("KIS token not returned")
    print("KIS authentication succeeded; token not logged or saved",flush=True)
    return token
def compare_calendar(seen,start,end,closures):
    expected=set()
    day=start
    holidays={date.fromisoformat(x) for x in closures}
    while day<=end:
        if day.weekday()<5 and day not in holidays:expected.add(day)
        day+=timedelta(days=1)
    missing=expected-seen
    unexpected=seen-expected
    return {"expected":len(expected),"matched":len(seen&expected),"missing_dates":[x.isoformat() for x in sorted(missing)],"unexpected_dates":[x.isoformat() for x in sorted(unexpected)],"coverage_pct":round(100*len(seen&expected)/len(expected),4) if expected else 0,"passed":bool(expected) and not unexpected and len(seen&expected)/len(expected)>=.99 and max(expected) in seen}
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--start",type=date.fromisoformat,default=START)
    p.add_argument("--end",type=date.fromisoformat,required=True)
    p.add_argument("--calendar-file")
    a=p.parse_args()
    calendar=json.loads(Path(a.calendar_file).read_text()) if a.calendar_file else None
    if calendar and not (calendar["start"]<=a.start.isoformat()<=a.end.isoformat()<=calendar["end"]):raise SystemExit("Calendar range mismatch")
    passed=True
    if not START<=a.start<=a.end<date.today():raise SystemExit("Use completed historical dates from 2024 onward")
    key=os.environ.get("KIS_FUND_APP_KEY")
    secret=os.environ.get("KIS_FUND_APP_SECRET")
    token=os.environ.get("KIS_FUND_ACCESS_TOKEN")
    symbol=os.environ.get("KIS_FUND_SP500_SYMBOL") or "SPX"
    if not all((key,secret)):raise SystemExit("KIS repository secrets missing")
    if not token:token=issue_token(key,secret)
    cfg=json.loads((ROOT/"config/benchmark-sources.json").read_text())
    for s in cfg["series"]:
        code=s["symbol"] or symbol
        headers={"authorization":"Bearer "+token,"appkey":key,"appsecret":secret,"tr_id":s["tr_id"],"custtype":"P","content-type":"application/json"}
        seen=set()
        for first,last in windows(a.start,a.end):
            params={"FID_COND_MRKT_DIV_CODE":s["market"],"FID_INPUT_ISCD":code,"FID_INPUT_DATE_1":first.strftime("%Y%m%d"),"FID_INPUT_DATE_2":last.strftime("%Y%m%d"),"FID_PERIOD_DIV_CODE":"D"}
            payload,cont=request(s["api_path"],params,headers)
            if cont in ("M","F"):raise ValueError("Unexpected pagination; coverage not proven")
            if s["id"]=="SP500":
                meta=payload.get("output1",{})
                if not isinstance(meta,dict):raise ValueError("Missing index identity")
                name=re.sub(r"[^A-Z0-9]","",str(meta.get("hts_kor_isnm","")).upper())
                if "SP500" not in name and "SANDP500" not in name:raise ValueError("S&P 500 identity not verified")
            rows=parse(payload,s["close_field"],first,last)
            if not rows:raise ValueError("Empty historical window")
            if seen.intersection(rows):raise ValueError("Duplicate across windows")
            seen.update(rows)
            time.sleep(1)
        print(json.dumps({"series":s["id"],"observations":len(seen),"first":min(seen).isoformat(),"last":max(seen).isoformat(),"mode":"counts_only"}),flush=True)
        if calendar:
            report=compare_calendar(seen,a.start,a.end,calendar[s["id"]]["closures"])
            print(json.dumps({"calendar_audit":s["id"],**report},ensure_ascii=False),flush=True)
            passed=passed and report["passed"]
    if not passed:raise SystemExit("Calendar coverage gate failed")
if __name__=="__main__":main()
