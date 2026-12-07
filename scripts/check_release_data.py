"""Validate actual input completeness; never assume market holidays or permissions."""
import argparse,json
from datetime import date,timedelta
from pathlib import Path
from decimal import Decimal
ROOT=Path(__file__).resolve().parents[1]
START=date(2024,1,1)
def audit(dataset, calendars):
    targets=json.loads((ROOT/"config/target-funds.json").read_text(encoding="utf-8"))
    expected={t["fund_code"]:(t["name"],"fund","KRW") for t in targets["funds"]}
    expected.update({"KOSPI":("KOSPI","benchmark","KRW"),"SP500":("S&P 500","benchmark","USD")})
    end=date.fromisoformat(dataset["as_of"])
    if end<START or dataset.get("history_start")!=START.isoformat():raise ValueError("Wrong history range")
    observed={}
    for s in dataset["series"]:
        if s["id"] in observed:raise ValueError("Duplicate series")
        observed[s["id"]]=s
    issues=[];report=[]
    if set(observed)-set(expected):issues.append("unexpected_series")
    for sid,(name,kind,currency) in expected.items():
        s=observed.get(sid)
        if not s:
            issues.append(sid+":missing_series");continue
        if (s["name"],s["kind"],s["currency"])!=(name,kind,currency):issues.append(sid+":metadata_mismatch")
        key="fund" if kind=="fund" else sid
        cal=calendars.get(key)
        if not isinstance(cal,dict) or not cal.get("source") or not cal.get("dates") or cal.get("as_of")!=end.isoformat():
            issues.append(sid+":unverified_calendar");continue
        dates={date.fromisoformat(d) for d in cal["dates"]}
        if any(d<START or d>end for d in dates):raise ValueError("Calendar outside range")
        actual=set()
        for p in s["observations"]:
            d=date.fromisoformat(p["date"]);v=Decimal(p["value"])
            if d<START or d>end or d in actual or not v.is_finite() or v<=0:
                raise ValueError("Invalid observation in "+sid)
            actual.add(d)
        missing=dates-actual
        coverage=len(dates&actual)/len(dates)
        if coverage<.99:issues.append(sid+":coverage_below_99")
        if max(dates) not in actual:issues.append(sid+":latest_expected_missing")
        report.append({"id":sid,"expected":len(dates),"valid":len(dates&actual),"missing":len(missing),"coverage_pct":round(100*coverage,4)})
    return {"passed":not issues,"expected_series":len(expected),"actual_series":len(observed),"issues":issues,"coverage":report}
def main():
    p=argparse.ArgumentParser();p.add_argument("dataset");p.add_argument("calendars")
    a=p.parse_args();r=audit(json.loads(Path(a.dataset).read_text(encoding="utf-8")),json.loads(Path(a.calendars).read_text(encoding="utf-8")))
    print(json.dumps(r,ensure_ascii=False));raise SystemExit(0 if r["passed"] else 1)
if __name__=="__main__":main()
