"""One-time morning readiness check, counts only; no persistence or deployment."""
import json,sys
from datetime import datetime,date,timedelta
from reference_date import SEOUL,plan
from live_delta_preview import DeltaSource
from kis_benchmark import ROOT
from refresh_guard import run_with_retry
from fund_range import TARGETS
def check(now,calendar,source_factory=DeltaSource):
    cutoff=plan(now,calendar)
    day=date.fromisoformat(cutoff["comparison_date"])
    source=source_factory(calendar)
    # Include last actual session for each index even if comparison date is a holiday.
    first=min(date.fromisoformat(cutoff[k]) for k in ("KOSPI","SP500","fund_date"))
    rows=source.fetch(first,day)
    actual={(r["series_id"],r["date"]) for r in rows}
    expected={(t["fund_code"],cutoff["fund_date"]) for t in TARGETS}
    expected.update({(k,cutoff[k]) for k in ("KOSPI","SP500")})
    missing=expected-actual
    return {"comparison_date":cutoff["comparison_date"],"source_dates":cutoff,"expected_series":len(expected),"ready_series":len(expected&actual),"missing_series":sorted(k for k,d in missing),"coverage_pct":round(100*len(expected&actual)/len(expected),4),"passed":not missing}
def main():
    now=datetime.now(SEOUL)
    if now.date()!=date(2026,12,8):
        print("Outside approved one-day morning observation; no network calls.")
        return 0
    if now.hour<7 or now.hour>=9:
        print("::error::Scheduled probe missed morning validation window; no network calls.")
        return 1
    cal=json.loads((ROOT/"config/benchmark-calendar-2024-2026.json").read_text())
    def runner(_):
        try:
            observed=datetime.now(SEOUL)
            report=check(now,cal)
            print(json.dumps({"morning_readiness":report,"attempt_started_kst":observed.isoformat(),"observed_kst":datetime.now(SEOUL).isoformat()}),flush=True)
            return 0 if report["passed"] else 1
        except Exception as exc:
            print(json.dumps({"attempt_failed":type(exc).__name__,"observed_kst":datetime.now(SEOUL).isoformat()}),flush=True)
            return 1
    outcome=run_with_retry(["readiness"],runner=runner)
    print(json.dumps({"morning_final":outcome,"scheduled_target":"2026-12-08 07:00 KST"}),flush=True)
    if outcome["status"]!="success":
        print("::error::Morning readiness failed after three attempts; production unchanged.",flush=True)
        return 1
    return 0
if __name__=="__main__":sys.exit(main())
