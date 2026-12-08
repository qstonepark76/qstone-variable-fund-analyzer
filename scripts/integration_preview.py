"""Internal read-only integration diagnostic, no production files, logs of prices, or artifacts.
User requested development continue while public-use conditions remain pending.
"""
import json,os,re,time
from datetime import date,timedelta
from pathlib import Path
from urllib.request import build_opener,HTTPCookieProcessor
from http.cookiejar import CookieJar
from fund_range import fetch as fetch_fund,TARGETS,ROOT as FUND_URL
from kis_benchmark import ROOT,START,issue_token,request,parse,windows,compare_calendar
from build_dataset import build_private_preview
from check_release_data import audit

END=date(2026,12,4)
def days(start,end):
    return [start+timedelta(days=i) for i in range((end-start).days+1)]
def merge(dest,src):
    for d,v in src.items():
        if d in dest and dest[d]!=v:raise ValueError("Conflicting source observations")
        dest[d]=v
def recover_missing(rows,expected,fetch):
    for offset,width in [(0,6),(5,10),(2,5),(8,16)]:
        pending=expected-set(rows)
        while pending:
            first=max(START,min(pending)-timedelta(days=offset))
            last=min(END,first+timedelta(days=width))
            targets={d for d in pending if first<=d<=last}
            if not targets:raise ValueError("Invalid retry window")
            merge(rows,fetch(first,last))
            pending-=targets
            pending-=set(rows)
        if expected<=set(rows):break
    return rows
def records(rows,sid,name,kind,currency,url):
    return [dict(series_id=sid,name=name,kind=kind,currency=currency,date=d.isoformat(),value=str(v),source_url=url,public_use="pending") for d,v in sorted(rows.items())]
def collect_records():
    calendar=json.loads((ROOT/"config/benchmark-calendar-2024-2026.json").read_text())
    if calendar["start"]!=START.isoformat() or calendar["end"]<END.isoformat():raise ValueError("Calendar bounds")
    all_days=days(START,END)
    calendars={"fund":{"source":"KLIA observed calendar-day rows; disclosure frequency not independently established","as_of":END.isoformat(),"dates":[d.isoformat() for d in all_days]}}
    out=[]
    opener=build_opener(HTTPCookieProcessor(CookieJar()))
    for t in TARGETS:
        rows,invalid=fetch_fund(opener,t,START,END)
        if invalid or set(rows)!=set(all_days):raise ValueError("Fund range incomplete: "+t["name"])
        out.extend(records(rows,t["fund_code"],t["name"],"fund","KRW",FUND_URL+"list.do"))
        time.sleep(3)
    print("Fund series read in memory: 30; observations: "+str(len(out)),flush=True)
    key=os.environ["KIS_FUND_APP_KEY"];secret=os.environ["KIS_FUND_APP_SECRET"]
    token=issue_token(key,secret)
    for s in json.loads((ROOT/"config/benchmark-sources.json").read_text())["series"]:
        headers={"authorization":"Bearer "+token,"appkey":key,"appsecret":secret,"tr_id":s["tr_id"],"custtype":"P","content-type":"application/json"}
        def fetch(first,last):
            params={"FID_COND_MRKT_DIV_CODE":s["market"],"FID_INPUT_ISCD":s["symbol"],"FID_INPUT_DATE_1":first.strftime("%Y%m%d"),"FID_INPUT_DATE_2":last.strftime("%Y%m%d"),"FID_PERIOD_DIV_CODE":"D"}
            payload,cont=request(s["api_path"],params,headers)
            if cont in ("M","F"):raise ValueError("Unexpected pagination")
            if s["id"]=="SP500":
                name=re.sub(r"[^A-Z0-9]","",str(payload.get("output1",{}).get("hts_kor_isnm","")).upper())
                if "SP500" not in name and "SANDP500" not in name:raise ValueError("Wrong index identity")
            result=parse(payload,s["close_field"],first,last)
            time.sleep(1)
            return result
        rows={}
        for first,last in windows(START,END):merge(rows,fetch(first,last))
        closures={date.fromisoformat(d) for d in calendar[s["id"]]["closures"]}
        expected={d for d in all_days if d.weekday()<5 and d not in closures}
        recover_missing(rows,expected,fetch)
        report=compare_calendar(set(rows),START,END,calendar[s["id"]]["closures"])
        print(json.dumps({"series":s["id"],**report}),flush=True)
        if not report["passed"]:raise ValueError("Index coverage gate failed")
        calendars[s["id"]]={"source":"; ".join(calendar[s["id"]]["sources"]),"as_of":END.isoformat(),"dates":[d.isoformat() for d in sorted(expected)]}
        out.extend(records(rows,s["id"],s["name"],"benchmark",s["currency"],"https://apiportal.koreainvestment.com/apiservice-category"))
    dataset=build_private_preview(out,END)
    report=audit(dataset,calendars)
    print(json.dumps({"internal_integration":report["passed"],"series":report["actual_series"],"rows":len(out),"issues":report["issues"],"min_coverage_pct":min(x["coverage_pct"] for x in report["coverage"]),"status":dataset["status"]}),flush=True)
    if not report["passed"]:raise ValueError("Integration coverage gate failed")
    if not all(s["annual"].get(str(END.year),{}).get("status")=="ok" for s in dataset["series"]):raise ValueError("Annual calculation unavailable")
    return out,calendars,dataset

def collect():
    return collect_records()[2]

def browser_check(dataset):
    import threading
    from functools import partial
    from http.server import ThreadingHTTPServer,SimpleHTTPRequestHandler
    from playwright.sync_api import sync_playwright
    class Quiet(SimpleHTTPRequestHandler):
        def log_message(self,*args):pass
    server=ThreadingHTTPServer(("127.0.0.1",0),partial(Quiet,directory=str(ROOT)))
    threading.Thread(target=server.serve_forever,daemon=True).start()
    try:
        with sync_playwright() as p:
            browser=p.chromium.launch()
            page=browser.new_page(viewport={"width":1440,"height":900})
            errors=[]
            page.on("pageerror",lambda _:errors.append(True))
            page.route("**/data/dashboard.json",lambda route:route.fulfill(json=dataset))
            page.goto(f"http://127.0.0.1:{server.server_port}/")
            page.locator("#groups .fund").last.wait_for()
            page.locator("#year").select_option(str(END.year))
            page.locator("#all").click()
            page.locator("#bench input").first.check()
            page.locator("#bench input").last.check()
            if page.locator("#rows tr").count()!=32:raise ValueError("Browser series count mismatch")
            if page.locator("#chart polyline[data-series]").evaluate_all("(nodes)=>new Set(nodes.map(n=>n.getAttribute('data-series'))).size")!=32:raise ValueError("Chart series count mismatch")
            if page.locator("#rows").inner_text().count("%")!=32:raise ValueError("Return display incomplete")
            if errors:raise ValueError("Browser script error")
            browser.close()
        print("Real-data private browser integration: 32 series, 32 return rows, 32 chart series. No screenshots or datasets exported.",flush=True)
    finally:server.shutdown()
if __name__=="__main__":
    browser_check(collect())
