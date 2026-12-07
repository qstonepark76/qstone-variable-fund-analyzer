"""Read-only coverage audit of remaining funds: no raw prices, files or publication.
One ordinary public range request per fund, sequential; stop on access errors.
Production export permission requirements remain unchanged.
"""
import json,time
from datetime import date
from urllib.error import HTTPError,URLError
from urllib.request import build_opener,HTTPCookieProcessor
from http.cookiejar import CookieJar
from fund_range import fetch,START,TARGETS
def main():
    end=date(2026,12,4)
    expected=(end-START).days+1
    opener=build_opener(HTTPCookieProcessor(CookieJar()))
    reports=[]
    for t in TARGETS[1:]:
        try:
            rows,invalid=fetch(opener,t,START,end)
            r={"fund":t["name"],"code":t["fund_code"],"valid":len(rows),"invalid":invalid,"calendar_days":expected,"missing":expected-len(rows),"first":min(rows).isoformat() if rows else None,"last":max(rows).isoformat() if rows else None}
            del rows
            reports.append(r)
            print(json.dumps({"fund_coverage":r},ensure_ascii=False),flush=True)
        except (HTTPError,URLError,TimeoutError) as e:
            print(json.dumps({"stopped_at":t["name"],"error":type(e).__name__,"http_status":getattr(e,"code",None)},ensure_ascii=False),flush=True)
            break
        except ValueError as e:
            print(json.dumps({"stopped_at":t["name"],"error":str(e)[:120]},ensure_ascii=False),flush=True)
            break
        time.sleep(4)
    total=sum(r["valid"] for r in reports)
    print(json.dumps({"remaining_audit":{"checked":len(reports),"target":29,"valid":total,"expected":29*expected,"complete_calendar_funds":sum(r["valid"]==expected and r["invalid"]==0 for r in reports),"invalid":sum(r["invalid"] for r in reports)}},ensure_ascii=False),flush=True)
    if len(reports)!=29:raise SystemExit(1)
if __name__=="__main__":main()
