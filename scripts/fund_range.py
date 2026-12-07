"""Validate public range response. Full collection requires documented permission."""
import argparse,csv,json,time,re
from datetime import date,timedelta
from decimal import Decimal,InvalidOperation
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request,build_opener,HTTPCookieProcessor
from http.cookiejar import CookieJar
from probe_association import Rows
from probe_metlife import Inspect
from probe_target_mapping import TARGETS,CODE
ROOT="https://pub.insure.or.kr/compareDis/variableInsrn/fundDay/"
START=date(2024,1,1)
def parse(html,start,end):
    p=Inspect();p.feed(html)
    if not all(h in p.headers for h in ("기준일","기준가(원)")):
        raise ValueError("Unexpected response table headers")
    r=Rows();r.feed(html)
    out={};invalid=0
    for row in r.rows:
        cells=row["cells"]
        if not cells:continue
        m=re.fullmatch(r"(20\d{2})[-./](\d{2})[-./](\d{2})",cells[0])
        if not m:continue
        d=date.fromisoformat("-".join(m.groups()))
        if not start<=d<=end:raise ValueError("Out-of-range observation")
        if d in out:raise ValueError("Duplicate date")
        try:
            v=Decimal(cells[2].replace(",","").strip())
            if not v.is_finite() or v<=0:raise ValueError()
        except (IndexError,InvalidOperation,ValueError):
            invalid+=1
            continue
        out[d]=v
    return out,invalid
def fetch(opener,target,start,end):
    args={"memberCd":CODE,"fundCd":target["fund_code"],"search_memberCd":CODE,"search_fundStdStartYmd":start.isoformat(),"search_fundStdEndYmd":end.isoformat(),"search_fundStdType":"D","search_stdYm":""}
    ref=ROOT+"fundProfitAjax.do?"+urlencode({"fundTabId":"fundProfit","stdYmd":end.strftime("%Y%m%d"),"memberCd":CODE,"fundCd":target["fund_code"]})
    req=Request(ROOT+"fundStdAmtAjax.do?"+urlencode(args),headers={"User-Agent":"QStonePark-SourceAudit/0.1","X-Requested-With":"XMLHttpRequest","Referer":ref})
    with opener.open(req,timeout=40) as resp:
        html=resp.read(4_000_000).decode(resp.headers.get_content_charset() or "utf-8",errors="replace")
        return parse(html,start,end)
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--end",required=True,type=date.fromisoformat)
    p.add_argument("--start",default=START,type=date.fromisoformat)
    p.add_argument("--output")
    p.add_argument("--approval-file")
    a=p.parse_args()
    if a.start<START or a.end<a.start or a.end>date.today():raise ValueError("Invalid collection range")
    # Public-use approval is a recorded human determination, not automatic legal clearance.
    if a.output:
        if not a.approval_file:raise ValueError("Documented approval required")
        approval=json.loads(Path(a.approval_file).read_text(encoding="utf-8"))
        if approval.get("provider")!="KLIA" or approval.get("public_use")!="approved" or approval.get("automated_access")!="approved" or not approval.get("evidence"):
            raise ValueError("Approved source and evidence required")
        targets=TARGETS
    else:
        # Read-only diagnostic: one fund, no persisted values.
        targets=TARGETS[:1]
    opener=build_opener(HTTPCookieProcessor(CookieJar()))
    records=[]
    for t in targets:
        rows,invalid=fetch(opener,t,a.start,a.end)
        expected=(a.end-a.start).days+1
        print(json.dumps({"fund":t["name"],"valid":len(rows),"invalid":invalid,"calendar_days":expected,"missing_calendar_dates":expected-len(rows),"first":min(rows).isoformat() if rows else None,"last":max(rows).isoformat() if rows else None},ensure_ascii=False),flush=True)
        if not rows:raise ValueError("No observations")
        if a.output:
            for d,v in sorted(rows.items()):
                records.append({"series_id":t["fund_code"],"name":t["name"],"kind":"fund","currency":"KRW","date":d.isoformat(),"value":str(v),"source_url":ROOT+"list.do","public_use":"approved"})
        time.sleep(3)
    if a.output:
        with open(a.output,"w",encoding="utf-8",newline="") as f:
            w=csv.DictWriter(f,fieldnames=["series_id","name","kind","currency","date","value","source_url","public_use"])
            w.writeheader();w.writerows(records)
if __name__=="__main__":main()
