"""Read-only KIS benchmark diagnostics. No values persisted or logged.
Credentials must be supplied independently; no other repository access.
"""
import argparse,json,os,time,re
from datetime import date,timedelta
from decimal import Decimal,InvalidOperation
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.parse import urlencode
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
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--start",type=date.fromisoformat,default=START)
    p.add_argument("--end",type=date.fromisoformat,required=True)
    a=p.parse_args()
    if not START<=a.start<=a.end<date.today():raise SystemExit("Use completed historical dates from 2024 onward")
    key=os.environ.get("KIS_FUND_APP_KEY")
    secret=os.environ.get("KIS_FUND_APP_SECRET")
    token=os.environ.get("KIS_FUND_ACCESS_TOKEN")
    symbol=os.environ.get("KIS_FUND_SP500_SYMBOL")
    if not all((key,secret,token,symbol)):raise SystemExit("Independent KIS credentials and verified overseas index symbol required")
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
if __name__=="__main__":main()
