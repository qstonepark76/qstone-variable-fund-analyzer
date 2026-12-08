"""Orchestrate approved refresh commands with bounded retries.
No production refresh enabled until approved data source and actual collection exist.
"""
import argparse,json,subprocess,time
from datetime import datetime,timezone
from pathlib import Path

def run_with_retry(command, runner=None, sleeper=time.sleep, attempts=3, delay=1800):
    if runner is None:
        def runner(cmd):
            return subprocess.run(cmd,check=False,timeout=900).returncode
    if attempts != 3 or delay != 1800:
        raise ValueError("Policy requires initial attempt plus two retries 30 minutes apart")
    for i in range(attempts):
        try:
            rc=runner(command)
        except (OSError,subprocess.TimeoutExpired):
            rc=1
        if rc==0:
            return {"status":"success","attempts":i+1}
        if i+1<attempts:
            sleeper(delay)
    return {"status":"failed","attempts":attempts}

def approved(path):
    p=json.loads(Path(path).read_text(encoding="utf-8"))
    return p.get("production_enabled") is True and all(
        p.get(k,{}).get("public_use")=="approved"
        and p.get(k,{}).get("automated_access")=="approved"
        and bool(p.get(k,{}).get("evidence"))
        for k in ("fund","KOSPI","SP500")
    )

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--approval-file",required=True)
    p.add_argument("command",nargs=argparse.REMAINDER)
    a=p.parse_args()
    if not approved(a.approval_file):
        raise SystemExit("Production refresh blocked: approved source evidence missing")
    cmd=a.command[1:] if a.command[:1]==["--"] else a.command
    if not cmd:raise SystemExit("No refresh command")
    result=run_with_retry(cmd)
    print(json.dumps(result),flush=True)
    if result["status"]!="success":
        print("::error::Daily refresh failed after initial attempt and two retries. Prior published dataset must be preserved.",flush=True)
        raise SystemExit(1)
if __name__=="__main__":main()
