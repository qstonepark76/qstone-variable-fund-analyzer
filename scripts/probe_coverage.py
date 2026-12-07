"""Read-only coverage audit. No raw price publication or bulk backfill."""
import json
import time
from http.cookiejar import CookieJar
from urllib.request import build_opener, HTTPCookieProcessor
from probe_target_mapping import query, TARGETS, norm

DATES = ("2023-12-29","2024-01-02","2024-12-31","2025-01-02","2025-12-31","2026-01-02","2026-12-04")
def main():
    if len(TARGETS)!=30 or len({t["fund_code"] for t in TARGETS})!=30 or not all(t["fund_code"] for t in TARGETS):
        raise ValueError("Incomplete fund identifiers")
    opener=build_opener(HTTPCookieProcessor(CookieJar()))
    for day in DATES:
        seen={}
        complete=False
        error=None
        try:
            for page in range(1,16):
                rows=query(opener,day,page)
                if set(rows)&set(seen):
                    raise ValueError("Repeated code/page")
                seen.update(rows)
                time.sleep(1.5)
                if len(rows)<20:
                    complete=True
                    break
        except Exception as e:
            error=str(e)[:200]
        matched=[]
        missing=[]
        invalid=[]
        for t in TARGETS:
            row=seen.get(t["fund_code"])
            if not row:
                missing.append(t["name"])
            elif norm(row["name"])!=norm(t["name"]) or not row["valid_nav"]:
                invalid.append(t["name"])
            elif t.get("expected_inception") and row["inception"]!=t["expected_inception"]:
                invalid.append(t["name"])
            else:
                matched.append(t["name"])
        print(json.dumps({"coverage_day":day,"complete":complete,"valid_target_count":len(matched),"missing":missing,"invalid":invalid,"error":error},ensure_ascii=False),flush=True)
        time.sleep(2)
if __name__=="__main__":
    main()
