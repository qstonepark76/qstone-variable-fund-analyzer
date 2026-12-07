"""Targeted counts-only diagnostic. No prices or tokens persisted."""
import json,os,time
from datetime import date,timedelta
from kis_benchmark import ROOT,issue_token,request,parse
MISSING="2024-01-29 2024-02-26 2024-04-22 2024-04-23 2024-04-24 2024-09-09 2024-09-10 2024-09-11 2024-09-12 2024-09-13 2024-10-07 2025-01-27 2025-01-28 2025-01-29 2025-02-24 2025-04-21 2025-04-22 2025-04-23 2025-05-19 2025-09-08 2025-10-06 2025-10-07 2025-10-08 2025-10-09 2026-01-26 2026-01-27 2026-02-23 2026-04-20 2026-04-21 2026-05-18 2026-07-13 2026-08-10 2026-09-08 2026-10-05 2026-10-06"
def main():
    wanted={date.fromisoformat(x) for x in MISSING.split()}
    key=os.environ["KIS_FUND_APP_KEY"];secret=os.environ["KIS_FUND_APP_SECRET"]
    token=issue_token(key,secret)
    s=next(x for x in json.loads((ROOT/"config/benchmark-sources.json").read_text())["series"] if x["id"]=="SP500")
    headers={"authorization":"Bearer "+token,"appkey":key,"appsecret":secret,"tr_id":s["tr_id"],"custtype":"P","content-type":"application/json"}
    recovered=set();pending=set(wanted)
    while pending:
        first=min(pending);last=first+timedelta(days=6)
        targets={d for d in pending if first<=d<=last}
        params={"FID_COND_MRKT_DIV_CODE":s["market"],"FID_INPUT_ISCD":s["symbol"],"FID_INPUT_DATE_1":first.strftime("%Y%m%d"),"FID_INPUT_DATE_2":last.strftime("%Y%m%d"),"FID_PERIOD_DIV_CODE":"D"}
        payload,cont=request(s["api_path"],params,headers)
        if cont in ("M","F"):raise ValueError("Unexpected pagination")
        import re
        name=re.sub(r"[^A-Z0-9]","",str(payload.get("output1",{}).get("hts_kor_isnm","")).upper())
        if "SP500" not in name and "SANDP500" not in name:raise ValueError("Wrong index identity")
        rows=parse(payload,s["close_field"],first,last)
        recovered.update(targets&set(rows));pending-=targets
        time.sleep(1)
    missing=wanted-recovered
    print(json.dumps({"targeted_audit":"SP500","target":len(wanted),"recovered":len(recovered),"missing_dates":[d.isoformat() for d in sorted(missing)],"combined_matched":700+len(recovered),"expected":735,"coverage_pct":round(100*(700+len(recovered))/735,4)}),flush=True)
    if (700+len(recovered))/735<.99:raise SystemExit(1)
if __name__=="__main__":main()
