"""Production entry point, deliberately not scheduled until explicit release authorization.
State and approval files must be on a private persistent filesystem outside the repository.
No data export, repository writes, or public deployment from this command.
"""
import argparse,json,sys
from datetime import datetime,date,timedelta,time
from pathlib import Path
from reference_date import plan,SEOUL
from live_delta_preview import DeltaSource
from integration_preview import days
from kis_benchmark import ROOT,START
from daily_refresh import refresh
from refresh_guard import approved,run_with_retry

def private_path(path):
    p=Path(path).expanduser().resolve()
    if p==ROOT or ROOT in p.parents:
        raise ValueError("State and approvals must be outside repository")
    return p

def build_calendars(calendar,end):
    if date.fromisoformat(calendar["start"])!=START or end>date.fromisoformat(calendar["end"]):
        raise ValueError("Verified calendar does not cover refresh")
    dates=days(START,end)
    result={}
    for k in ("fund","KOSPI","SP500"):
        closed={date.fromisoformat(d) for d in calendar[k]["closures"]} if k!="fund" else set()
        if k!="fund" and not calendar[k].get("sources"):raise ValueError("Missing exchange calendar source")
        source="KLIA observed daily disclosure rows; timing must be verified" if k=="fund" else "; ".join(calendar[k]["sources"])
        result[k]={"source":source,"as_of":end.isoformat(),"dates":[d.isoformat() for d in dates if k=="fund" or (d.weekday()<5 and d not in closed)]}
    return result

def run(state_path,approval_path,calendar,now,source_factory=DeltaSource):
    state_path=private_path(state_path);approval_path=private_path(approval_path)
    if not approved(approval_path):raise ValueError("Production source approval missing")
    cfg=json.loads(approval_path.read_text())
    if cfg.get("release_approved") is not True:raise ValueError("Explicit release approval missing")
    policy=json.loads((ROOT/"config/refresh-policy.json").read_text())
    if now.tzinfo is None:raise ValueError("Timezone-aware execution time required")
    if now.astimezone(SEOUL).time()<time.fromisoformat(policy["proposed_time"]):
        raise ValueError("Before configured production refresh time")
    cutoff=plan(now,calendar)
    end=date.fromisoformat(cutoff["comparison_date"])
    previous=json.loads(state_path.read_text())
    old=date.fromisoformat(previous["as_of"])
    if old==end:return {"status":"already_current","as_of":end.isoformat()}
    if old>end:raise ValueError("Stored state ahead of cutoff")
    calendars=build_calendars(calendar,end)
    source=source_factory(calendar)
    def fetch_approved(start,last):
        # Provider permissions were checked before this callback.
        while start<=last:
            stop=min(last,start+timedelta(days=13))
            for row in source.fetch(start,stop):
                yield dict(row,public_use="approved")
            start=stop+timedelta(days=1)
    return refresh(state_path,end,calendars,fetch_approved,approval_path)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--state",required=True)
    p.add_argument("--approval-file",required=True)
    p.add_argument("--calendar",default=str(ROOT/"config/benchmark-calendar-2024-2026.json"))
    a=p.parse_args()
    now=datetime.now(SEOUL)
    calendar=json.loads(Path(a.calendar).read_text())
    def attempt(_):
        try:
            print(json.dumps(run(a.state,a.approval_file,calendar,now)),flush=True)
            return 0
        except Exception as exc:
            print("Refresh attempt failed: "+type(exc).__name__,flush=True)
            return 1
    import fcntl
    lock_path=private_path(a.state).with_suffix(".refresh.lock")
    with lock_path.open("a") as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            print("Another refresh is active; no duplicate execution",flush=True)
            return 0
        outcome=run_with_retry(["daily-refresh"],runner=attempt)
    print(json.dumps(outcome),flush=True)
    if outcome["status"]!="success":
        print("::error::Daily refresh failed after 3 attempts; prior state preserved.",flush=True)
        return 1
    return 0
if __name__=="__main__":sys.exit(main())
