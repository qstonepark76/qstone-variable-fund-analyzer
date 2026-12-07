"""Private refresh state transaction; no publication or scheduled access by default."""
import json,os,tempfile
from datetime import date,timedelta
from pathlib import Path
from decimal import Decimal
from build_dataset import build,build_private_preview
from check_release_data import audit
from refresh_guard import approved

def merge_records(previous, incoming):
    merged={}
    for row in [*previous,*incoming]:
        key=(row["series_id"],row["date"])
        if key in merged:
            old=merged[key]
            if Decimal(old["value"])!=Decimal(row["value"]) or any(old[k]!=row[k] for k in ("name","kind","currency")):
                raise ValueError("Conflicting observation: "+key[0]+" "+key[1])
        merged[key]=row
    return [merged[k] for k in sorted(merged)]

def atomic_write(path,state):
    path=Path(path)
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix=".refresh-",dir=path.parent)
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as f:
            json.dump(state,f,ensure_ascii=False,separators=(",",":"))
            f.flush();os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)

def refresh(path,as_of,calendars,fetch_delta,approval_file):
    """Only replace prior private state after all series pass; caller provides authorized source adapter."""
    if not approved(approval_file):raise ValueError("Source authorization not verified")
    path=Path(path)
    previous=json.loads(path.read_text(encoding="utf-8"))
    state,report=prepare_refresh(previous,as_of,calendars,fetch_delta)
    atomic_write(path,state)
    return report

def prepare_refresh(previous,as_of,calendars,fetch_delta,preview=False):
    """Validate the proposed update in memory. Preview is never persisted by this function."""
    previous_day=date.fromisoformat(previous["as_of"])
    if as_of<=previous_day:raise ValueError("Refresh must advance the verified date")
    if any(c.get("as_of")!=as_of.isoformat() for c in calendars.values()):
        raise ValueError("Calendar not current")
    incoming=list(fetch_delta(previous_day+timedelta(days=1),as_of))
    if not incoming:raise ValueError("No new data")
    for r in incoming:
        d=date.fromisoformat(r["date"])
        if not previous_day<d<=as_of:raise ValueError("Delta date outside requested range")
    merged=merge_records(previous["records"],incoming)
    dataset=(build_private_preview if preview else build)(merged,as_of)
    report=audit(dataset,calendars)
    if not report["passed"]:raise ValueError("Coverage gate failed")
    for s in dataset["series"]:
        key="fund" if s["kind"]=="fund" else s["id"]
        expected=set(calendars[key]["dates"])
        actual={r["date"] for r in s["observations"]}
        if s["kind"]=="benchmark" and actual-expected:raise ValueError("Unexpected index session")
        # Require every new expected observation, even if long-history coverage exceeds 99%.
        if any(d>previous_day.isoformat() for d in expected-actual):raise ValueError("New observations incomplete")
    state={"as_of":as_of.isoformat(),"records":merged,"dashboard":dataset}
    return state,{"status":"success","as_of":as_of.isoformat(),"series":report["actual_series"],"min_coverage_pct":min(x["coverage_pct"] for x in report["coverage"]),"new_rows":len(incoming),"total_rows":len(merged)}
