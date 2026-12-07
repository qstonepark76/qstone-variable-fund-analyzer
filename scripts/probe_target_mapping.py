"""Read-only mapping audit. Report identities and counts, never NAV values."""
import json
import re
import time
from pathlib import Path
from decimal import Decimal, InvalidOperation
from urllib.parse import urlencode
from urllib.request import Request, build_opener, HTTPCookieProcessor
from http.cookiejar import CookieJar
from probe_association import Rows, URL, CODE

TARGETS = json.loads((Path(__file__).resolve().parents[1]/"config/target-funds.json").read_text(encoding="utf-8"))["funds"]
def norm(s):
    return re.sub(r"\s+", "", s)
PAT = re.compile(r"fn_popupFundOpen\(\s*['\"](\d{8})['\"]\s*,\s*['\"](L\d+)['\"]\s*,\s*['\"]([^'\"]+)['\"]")
def query(opener, day, page):
    params = urlencode({"search_memberCd":CODE,"search_stdYmd":day,"pageIndex":str(page),"pageUnit":"20"})
    req=Request(URL+"?"+params,headers={"User-Agent":"QStonePark-SourceAudit/0.1","Accept":"text/html","Referer":URL})
    with opener.open(req,timeout=25) as resp:
        html=resp.read(3_000_000).decode(resp.headers.get_content_charset() or "utf-8",errors="replace")
    parser=Rows()
    parser.feed(html)
    found={}
    for r in parser.rows:
        matches={m.groups() for a in r["attrs"] for m in PAT.finditer(a)}
        if not matches:
            continue
        if len(matches)!=1:
            raise ValueError("Ambiguous row identity")
        observed, company, code=next(iter(matches))
        if observed!=day.replace("-","") or company!=CODE:
            raise ValueError("Wrong date or company returned")
        cells=r["cells"]
        # Expected columns: selection, insurer, name, inception, NAV.
        if len(cells)<5 or "메트라이프" not in cells[1]:
            raise ValueError("Unexpected fund row columns")
        value=None
        try:
            v=Decimal(cells[4].replace(",","").strip())
            if v.is_finite() and v>0:
                value=v
        except InvalidOperation:
            pass
        found[code]={"name":cells[2],"inception":cells[3],"valid_nav":value is not None}
    return found

def main():
    opener=build_opener(HTTPCookieProcessor(CookieJar()))
    for day in ("2026-12-04","2023-12-29"):
        seen={}
        error=None
        complete=False
        try:
            for page in range(1,16):
                rows=query(opener,day,page)
                if not rows:
                    complete=True
                    break
                if set(rows)&set(seen):
                    raise ValueError("Repeated fund code or page")
                seen.update(rows)
                if len(rows)<20:
                    complete=True
                    break
                time.sleep(1.5)
        except Exception as e:
            error=str(e)[:200]
        mappings=[]
        for target in TARGETS:
            name=target["name"]
            codes=[c for c,r in seen.items() if norm(r["name"])==norm(name)]
            expected=target.get("expected_inception")
            by_date=[c for c in codes if not expected or re.sub(r"\D","",seen[c]["inception"])==expected.replace("-","")]
            mappings.append({"target":name,"candidates":codes,"valid_nav_candidates":sum(seen[c]["valid_nav"] for c in codes),"expected_inception":expected,"date_matched_codes":by_date,"candidate_details":[{"code":c,**seen[c]} for c in codes] if expected else []})
        print(json.dumps({"day":day,"complete":complete,"error":error,"company_fund_count":len(seen),
          "unique_exact_matches":sum(len(m["candidates"])==1 for m in mappings),
          "ambiguous":sum(len(m["candidates"])>1 for m in mappings),"unique_after_date_filter":sum(len(m["date_matched_codes"])==1 for m in mappings),
          "mappings":mappings,"unmatched_source_names":[r["name"] for c,r in seen.items() if all(c not in m["candidates"] for m in mappings)]},ensure_ascii=False))
if __name__=="__main__":
    main()
