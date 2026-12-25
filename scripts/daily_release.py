"""Daily verified release: extends data/dashboard.json and data/market-comparison.json by new days only.

Only derived values are stored in this repository, so each run re-reads a few already published
days from every source and requires them to match before appending. Any mismatch, missing session or
source error leaves both files untouched. No source values are printed.
"""
import argparse,copy,json,os,sys,time
from datetime import date,datetime,timedelta
from decimal import Decimal
from pathlib import Path
from reference_date import plan,SEOUL
from returns import comparison_years
from integration_preview import days
from check_release_data import audit
from scheduled_refresh import build_calendars
from refresh_guard import approved,run_with_retry
import market_sources

ROOT=Path(__file__).resolve().parents[1]
DASHBOARD=ROOT/"data/dashboard.json"
MARKET=ROOT/"data/market-comparison.json"
CALENDAR=ROOT/"config/benchmark-calendar-2024-2026.json"
APPROVAL=ROOT/"config/data-approval.json"
OVERLAP=7
HISTORY_START=date(2024,1,1)
NASDAQ100={"id":"NASDAQ100","name":"나스닥 100","kind":"benchmark","source_label":"한국투자증권 나스닥 100(USD 가격지수)","source_url":"https://apiportal.koreainvestment.com/apiservice-category","observation_basis":"first_observation_100"}
ACWI={"id":"ACWI","name":"전 세계 주식(ACWI ETF)","kind":"benchmark","source_label":"한국투자증권 ACWI ETF(USD 가격, 배당 제외)","source_url":"https://apiportal.koreainvestment.com/apiservice-category","observation_basis":"first_observation_100"}
FILLED=(NASDAQ100,ACWI)  # read from KIS back to 2024 the first time, in this order at the top of the file
LEVELS=("KR10Y","US10Y","USDKRW")  # published as source values, all others as first observation = 100

def number(v):return round(float(v),8)

def extend(series,raw,previous,end,expected,first_basis):
    """Append raw days after `previous` in place. Overlapping days must reproduce published values."""
    sid=series["id"]
    published={o["date"]:Decimal(str(o["value"])) for o in series["observations"]}
    raw={d.isoformat():v for d,v in raw.items() if d<=end}
    overlap=sorted(set(published)&set(raw))
    if len(overlap)<2:raise ValueError(sid+": not enough published days to verify against")
    # A late or revised day inside the window must not be skipped silently.
    if any(d not in published for d in raw if overlap[0]<=d<=series["latest_date"]):
        raise ValueError(sid+": source has a day missing from published history")
    scale=Decimal(1) if sid in LEVELS else published[overlap[-1]]/raw[overlap[-1]]
    if any(abs(raw[d]*scale/published[d]-1)>Decimal("0.0000002") for d in overlap):
        raise ValueError(sid+": source no longer matches published history")
    new=sorted(d for d in raw if d>series["latest_date"])
    missing={d.isoformat() for d in expected if d>previous}-set(raw)-set(published)
    if missing:raise ValueError(sid+": not published yet for "+", ".join(sorted(missing)))
    for d in new:
        value=number(raw[d]*scale)
        if series["kind"]!="yield":
            year=d[:4];part=series["annual"].get(year)
            if part is None:
                base=max(x for x in published if x[:4]<year)
                part=series["annual"][year]={"status":"ok","base_date":base,"basis":first_basis,"points":[]}
            base=published[part["base_date"]]
            part["points"].append({"date":d,"return_pct":number((Decimal(str(value))/base-1)*100)})
        series["observations"].append({"date":d,"value":value})
        published[d]=Decimal(str(value))
        series["latest_date"]=d
    return len(new)

def expected_sessions(calendar,sid,start,end):
    market="SP500" if sid in ("SP500","NASDAQ100","ACWI","US10Y","GOLD") else "KOSPI"
    closed={date.fromisoformat(x) for x in calendar[market]["closures"]}
    out={d for d in days(start,end) if d.weekday()<5 and d not in closed}
    return {d for d in out if not market_sources.us_bond_holiday(d)} if sid=="US10Y" else out

def kis_token(cache,sleep=time.sleep):
    """One token per run: KIS refuses a second request within a minute. Only dropped connections are retried."""
    import kis_benchmark
    for left in (2,1,0):
        if cache:break
        try:cache.append(kis_benchmark.issue_token(os.environ["KIS_FUND_APP_KEY"],os.environ["KIS_FUND_APP_SECRET"]))
        except SystemExit as exc:
            if not left or str(exc)!="KIS token connection failed":raise
            print("KIS connection dropped; trying again in 65 seconds",flush=True);sleep(65)
    return cache[0]

def nasdaq100(calendar,start,end,token):
    return market_sources.nasdaq100(start,end,expected_sessions(calendar,"NASDAQ100",start,end),kis_token(token))

def acwi(calendar,start,end,token):
    return market_sources.acwi(start,end,expected_sessions(calendar,"ACWI",start,end),kis_token(token))

def fetch_filled(sid,calendar,start,end,token):
    return {"NASDAQ100":nasdaq100,"ACWI":acwi}[sid](calendar,start,end,token)

def add_filled(market,info,raw,calendar):
    """First fill: every US session from 2024 to the published date, stored as first observation = 100."""
    sid=info["id"];market=copy.deepcopy(market);end=date.fromisoformat(market["as_of"])
    if any(s["id"]==sid for s in market["series"]):raise ValueError(sid+": already published")
    if set(raw)!=expected_sessions(calendar,sid,HISTORY_START,end):raise ValueError(sid+": history does not match the US calendar")
    first=raw[min(raw)];values={d.isoformat():number(raw[d]/first*100) for d in sorted(raw)}
    annual={}
    for d,v in values.items():
        year=d[:4]
        if year not in annual:
            base=max((x for x in values if x[:4]<year),default=d)
            annual[year]={"status":"ok","base_date":base,"basis":"first_observation" if base==d else "previous_year_end","points":[]}
        annual[year]["points"].append({"date":d,"return_pct":number((Decimal(str(v))/Decimal(str(values[annual[year]["base_date"]]))-1)*100)})
    order=[x["id"] for x in FILLED];place=sum(s["id"] in order[:order.index(sid)] for s in market["series"])
    market["series"].insert(place,{**info,"latest_date":max(values),"observations":[{"date":d,"value":v} for d,v in values.items()],"annual":annual})
    return market

def kis_and_funds(calendar,start,end,token):
    from live_delta_preview import DeltaSource
    source=DeltaSource(calendar);source.token=kis_token(token);out={}
    while start<=end:
        stop=min(end,start+timedelta(days=13))
        for r in source.fetch(start,stop):
            out.setdefault(r["series_id"],{})[date.fromisoformat(r["date"])]=Decimal(r["value"])
        start=stop+timedelta(days=1)
    return out

def collect(calendar,start,end,check=None,token=None):
    """Read every source and report all failures together, by name only."""
    raw={};errors=[];token=[] if token is None else token
    jobs=[("Funds, KOSPI, S&P 500",lambda:raw.update(kis_and_funds(calendar,start,end,token))),
        *[(x["id"],lambda sid=x["id"]:raw.__setitem__(sid,fetch_filled(sid,calendar,start,end,token))) for x in FILLED]]
    for sid in ("KR10Y","USDKRW"):
        jobs.append((sid,lambda sid=sid:raw.__setitem__(sid,market_sources.ecos(sid,start,end))))
    jobs.append(("US10Y",lambda:raw.__setitem__("US10Y",market_sources.treasury(start,end))))
    jobs.append(("GOLD",lambda:raw.__setitem__("GOLD",market_sources.gold(start,end))))
    for name,job in jobs:
        try:job();print("Source read: "+name,flush=True)
        except (Exception,SystemExit) as exc:
            detail=str(exc) if isinstance(exc,(ValueError,SystemExit)) and not isinstance(exc,json.JSONDecodeError) else ""
            errors.append(name);print("::error::Source failed: "+name+" - "+type(exc).__name__+(" "+detail if detail else ""),flush=True)
    if errors and check:check(raw)
    if errors:raise ValueError("Sources not ready: "+", ".join(errors))
    return raw

def check_available(dashboard,market,raw,end,calendar):
    """When a source is down, still report whether the others match published history."""
    previous=date.fromisoformat(dashboard["as_of"]);good=0
    for s in copy.deepcopy(dashboard["series"]+market["series"]):
        if s["id"] not in raw:continue
        want=set(days(previous,end)) if s["kind"]=="fund" else expected_sessions(calendar,s["id"],previous,end)
        try:extend(s,raw[s["id"]],previous,end,want,"check");good+=1
        except ValueError as exc:print("::error::"+str(exc),flush=True)
    print(f"Series read and matching published history: {good}",flush=True)

def build(dashboard,market,raw,end,calendar):
    """Return updated copies after full validation; inputs are never modified."""
    dashboard,market=copy.deepcopy(dashboard),copy.deepcopy(market)
    previous=date.fromisoformat(dashboard["as_of"])
    if market["as_of"]!=dashboard["as_of"]:raise ValueError("Published files have different dates")
    if end<=previous:raise ValueError("Release must advance the published date")
    for s in dashboard["series"]:
        want=set(days(previous,end)) if s["kind"]=="fund" else expected_sessions(calendar,s["id"],previous,end)
        extend(s,raw[s["id"]],previous,end,want,"prior_year_close")
        years={str(y) for y in comparison_years(end)}
        s["annual"]={y:v for y,v in s["annual"].items() if y in years}
        for y in years-set(s["annual"]):s["annual"][y]={"status":"no_observations","base_date":max(o["date"] for o in s["observations"] if o["date"][:4]<y),"basis":"prior_year_close","points":[]}
    for s in market["series"]:
        extend(s,raw[s["id"]],previous,end,expected_sessions(calendar,s["id"],previous,end),"previous_year_end")
    dashboard["as_of"]=market["as_of"]=end.isoformat()
    dashboard["years"]=comparison_years(end)
    report=audit(dashboard,build_calendars(calendar,end))
    if not report["passed"] or any(x["coverage_pct"]!=100 for x in report["coverage"]):raise ValueError("Coverage gate failed")
    return dashboard,market

def dump(data):return json.dumps(data,ensure_ascii=False,separators=(",",":"),allow_nan=False)+"\n"

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--write",action="store_true",help="replace the two data files after every check passes")
    p.add_argument("--preview",metavar="DIR",help="write the verified result to DIR instead, for checking only")
    p.add_argument("--retry",action="store_true",help="retry twice, 30 minutes apart")
    a=p.parse_args()
    if not approved(APPROVAL):raise SystemExit("Data use approval is not recorded")
    records=json.loads(APPROVAL.read_text(encoding="utf-8"))
    for x in FILLED:
        record=records.get(x["id"],{})
        if a.write and not (record.get("public_use")=="approved" and record.get("evidence")):
            raise SystemExit(x["id"]+" public-use approval is not recorded in config/data-approval.json")
    calendar=json.loads(CALENDAR.read_text(encoding="utf-8"))
    dashboard=json.loads(DASHBOARD.read_text(encoding="utf-8"))
    market=json.loads(MARKET.read_text(encoding="utf-8"))
    end=date.fromisoformat(plan(datetime.now(SEOUL),calendar)["comparison_date"])
    previous=date.fromisoformat(dashboard["as_of"])
    first_fill=[x for x in FILLED if all(s["id"]!=x["id"] for s in market["series"])]
    if previous>=end and not first_fill and not a.preview:
        print("Already published for "+previous.isoformat()+"; nothing to do.");return 0
    def attempt(_):
        token=[];new=dashboard,market
        try:
            for x in first_fill:
                raw=fetch_filled(x["id"],calendar,HISTORY_START,previous,token)
                new=dashboard,add_filled(new[1],x,raw,calendar)
                print(f"{x['id']} first fill: {len(raw)} sessions, no gaps, through {previous}",flush=True)
            if previous<end:
                base=new
                raw=collect(calendar,previous-timedelta(days=OVERLAP),end,lambda raw:check_available(*base,raw,end,calendar),token)
                new=build(*base,raw,end,calendar)
                print(f"Verified {len(new[0]['series'])+len(new[1]['series'])} series: {previous} -> {end}",flush=True)
        except (Exception,SystemExit) as exc:
            print("::error::Release attempt failed: "+(str(exc) if isinstance(exc,(ValueError,SystemExit)) else type(exc).__name__),flush=True)
            return 1
        paths=(DASHBOARD,MARKET) if a.write else [Path(a.preview)/x.name for x in (DASHBOARD,MARKET)] if a.preview else ()
        for path,text in zip(paths,[dump(x) for x in new]):path.write_text(text,encoding="utf-8")
        return 0
    if a.retry:return 0 if run_with_retry(["daily-release"],runner=attempt)["status"]=="success" else 1
    return attempt(None)
if __name__=="__main__":sys.exit(main())
