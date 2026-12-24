import json,re
from datetime import date
from kis_benchmark import issue_token,request
import os,market_sources as M,daily_release as R
cal=json.loads(R.CALENDAR.read_text());end=date.fromisoformat(json.loads(R.MARKET.read_text())["as_of"])
tok=issue_token(os.environ["KIS_FUND_APP_KEY"],os.environ["KIS_FUND_APP_SECRET"])
want=R.expected_sessions(cal,"SP500",date(2024,1,1),end)
calls=[];names=set()
def fetch(p,q,h):
    r=request(p,q,h);calls.append(1);names.add(str((r[0].get("output1") or {}).get("hts_kor_isnm")));return r
try:
    got=M.nasdaq100(date(2024,1,1),end,want,tok,fetch)
    print("NDX sessions",len(got),"expected",len(want),min(got),max(got),"calls",len(calls))
finally:print("index names in responses:",names)
