"""Counts-only retry of unresolved sessions. No closing prices or credentials persisted."""
import json,os,re,time
from datetime import date,timedelta
from kis_benchmark import ROOT,issue_token,request,parse
DATES="2024-02-26 2024-10-07 2025-01-27 2025-01-28 2025-01-29 2025-10-06 2025-10-07 2025-10-08 2025-10-09 2026-07-13 2026-10-05 2026-10-06"
def main():
    wanted={date.fromisoformat(x) for x in DATES.split()}
    key=os.environ["KIS_FUND_APP_KEY"];secret=os.environ["KIS_FUND_APP_SECRET"]
    token=issue_token(key,secret)
    s=next(x for x in json.loads((ROOT/"config/benchmark-sources.json").read_text())["series"] if x["id"]=="SP500")
    headers={"authorization":"Bearer "+token,"appkey":key,"appsecret":secret,"tr_id":s["tr_id"],"custtype":"P","content-type":"application/json"}
    recovered=set()
    for offset,width in [(5,10),(2,5),(8,16)]:
        pending=wanted-recovered
        if not pending:break
        while pending:
            anchor=min(pending);first=anchor-timedelta(days=offset);last=first+timedelta(days=width)
            targets={d for d in pending if first<=d<=last}
            params={"FID_COND_MRKT_DIV_CODE":s["market"],"FID_INPUT_ISCD":s["symbol"],"FID_INPUT_DATE_1":first.strftime("%Y%m%d"),"FID_INPUT_DATE_2":last.strftime("%Y%m%d"),"FID_PERIOD_DIV_CODE":"D"}
            payload,cont=request(s["api_path"],params,headers)
            if cont in ("M","F"):raise ValueError("Unexpected pagination")
            name=re.sub(r"[^A-Z0-9]","",str(payload.get("output1",{}).get("hts_kor_isnm","")).upper())
            if "SP500" not in name and "SANDP500" not in name:raise ValueError("Wrong index identity")
            rows=parse(payload,s["close_field"],first,last)
            found=targets&set(rows);recovered.update(found);pending-=targets
            print(json.dumps({"window":[first.isoformat(),last.isoformat()],"target_dates":sorted(d.isoformat() for d in targets),"returned_dates":sorted(d.isoformat() for d in rows),"recovered_dates":sorted(d.isoformat() for d in found)}),flush=True)
            time.sleep(1)
    missing=wanted-recovered
    combined=723+len(recovered)
    print(json.dumps({"retry_audit":"SP500","target":len(wanted),"recovered":len(recovered),"missing_dates":sorted(d.isoformat() for d in missing),"combined_matched":combined,"expected":735,"coverage_pct":round(100*combined/735,4),"passed":combined/735>=.99}),flush=True)
    if combined/735<.99:raise SystemExit(1)
if __name__=="__main__":main()
