"""Build dashboard JSON from verified, redistribution-permitted observations.
Input CSV columns: series_id,name,kind,currency,date,value,source_url,public_use
public_use must be approved by the operator after verifying source conditions.
No network calls and no invented observations.
"""
import csv
import json
import argparse
from datetime import date
from collections import defaultdict
from urllib.parse import urlsplit
from returns import normalize, ytd, comparison_years

HISTORY_START = date(2024,1,1)

FIELDS = {"series_id","name","kind","currency","date","value","source_url","public_use"}

def build(records, as_of):
    return _build(records, as_of, preview=False)

def build_private_preview(records, as_of):
    """In-memory integration test only; no public export permission implied."""
    return _build(records, as_of, preview=True)

def _build(records, as_of, preview):
    groups = defaultdict(list)
    meta = {}
    for r in records:
        if not FIELDS.issubset(r):
            raise ValueError("Missing required input columns")
        if r["public_use"] != "approved" and not (preview and r["public_use"] == "pending"):
            raise ValueError("Public-use permission not approved")
        if r["kind"] not in {"fund","benchmark"} or r["currency"] not in {"KRW","USD"}:
            raise ValueError("Invalid kind or currency")
        if not all(r[k].strip() for k in ("series_id","name","source_url")):
            raise ValueError("Missing identity or source")
        u = urlsplit(r["source_url"])
        if u.scheme != "https" or not u.hostname or u.username or u.password or u.query or u.fragment:
            raise ValueError("Use a public HTTPS source citation without query or fragment")
        sid = r["series_id"]
        m = {k:r[k] for k in ("name","kind","currency")}
        if sid in meta and meta[sid] != m:
            raise ValueError("Inconsistent series metadata")
        meta[sid] = m
        d = date.fromisoformat(r["date"])
        if d > as_of:
            raise ValueError("Future observation")
        if d < HISTORY_START:
            continue
        groups[sid].append((d,r["value"],r["source_url"]))
    years = comparison_years(as_of)
    result = []
    for sid, raw in sorted(groups.items()):
        rows = normalize((d,v) for d,v,_ in raw)
        # Keep full approved history for rolling 3-year and custom ranges even after year rollover.
        kept = rows
        # Browser calculations need relative changes, not raw NAV/close levels.
        # Rebased data still requires source permission; this is not a rights workaround.
        anchor = kept[0][1]
        result.append({"id":sid, **meta[sid], "sources":sorted({url for _,_,url in raw}),
            "latest_date": kept[-1][0].isoformat() if kept else None,
            "observation_basis":"first_observation_100",
            "observations":[{"date":d.isoformat(),"value":str(v/anchor*100)} for d,v in kept],
            "annual":{str(y):ytd(kept,y,as_of,history_start=HISTORY_START) for y in years}})
    return {"schema_version":1,"history_start":HISTORY_START.isoformat(),"as_of":as_of.isoformat(),"years":years,
            "series":result,"status":"private_preview_only" if preview else ("observations_available" if result else "no_data")}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("input_csv")
    p.add_argument("output_json")
    p.add_argument("--as-of",required=True)
    a=p.parse_args()
    with open(a.input_csv,encoding="utf-8-sig",newline="") as f:
        reader=csv.DictReader(f)
        if not FIELDS.issubset(reader.fieldnames or []):
            raise ValueError("Missing required columns")
        result=build(reader,date.fromisoformat(a.as_of))
    with open(a.output_json,"w",encoding="utf-8") as f:
        json.dump(result,f,ensure_ascii=False,indent=2)
        f.write("\n")

if __name__=="__main__":
    main()
