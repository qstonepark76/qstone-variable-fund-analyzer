"""TEMP read-only check: can KIS supply every ACWI ETF close since 2024? Prints counts, dates and ratios, never prices."""
import json,os,statistics as st,time
from datetime import date,datetime,timedelta
from decimal import Decimal
from urllib.error import HTTPError,URLError
import daily_release as R
from kis_benchmark import request
from reference_date import plan,SEOUL

PATH="/uapi/overseas-price/v1/quotations/dailyprice"
CAL=json.loads(R.CALENDAR.read_text(encoding="utf-8"))
END=date.fromisoformat(plan(datetime.now(SEOUL),CAL)["comparison_date"])
START=R.HISTORY_START

def read(token,modp):
    headers={"authorization":"Bearer "+token,"appkey":os.environ["KIS_FUND_APP_KEY"],"appsecret":os.environ["KIS_FUND_APP_SECRET"],"tr_id":"HHDFS76240000","custtype":"P","content-type":"application/json"}
    out={};cursor=END;pages=0;names=set()
    while cursor>=START and pages<20:
        params={"AUTH":"","EXCD":"NAS","SYMB":"ACWI","GUBN":"0","BYMD":f"{cursor:%Y%m%d}","MODP":modp}
        for left in (2,1,0):
            try:payload,_=request(PATH,params,headers);break
            except HTTPError as exc:raise SystemExit("KIS HTTP "+str(exc.code))
            except (URLError,TimeoutError,ConnectionError):
                if not left:raise SystemExit("KIS connection failed 3 times")
                time.sleep(10)
        if str(payload.get("rt_cd"))!="0":raise SystemExit("KIS refused: "+str(payload.get("msg_cd"))[:20])
        names.add(str((payload.get("output1") or {}).get("rsym"))[:20])
        rows=[r for r in payload.get("output2") or [] if r and r.get("xymd")]
        if not rows:break
        for r in rows:
            d=datetime.strptime(r["xymd"],"%Y%m%d").date();v=Decimal(r["clos"])
            if v<=0:raise SystemExit("Invalid close on "+str(d))
            if d in out and out[d]!=v:raise SystemExit("Conflicting close on "+str(d))
            out[d]=v
        pages+=1;cursor=min(out)-timedelta(days=1);time.sleep(1)
    print(f"MODP={modp} pages={pages} rows={len(out)} codes={sorted(names)}",flush=True)
    return {d:v for d,v in out.items() if START<=d<=END}

token=R.kis_token([])
raw=read(token,"0");adj=read(token,"1")
want=R.expected_sessions(CAL,"SP500",START,END)
print("through",END,"expected",len(want),"received",len(raw),"first",min(raw),"last",max(raw))
print("missing",[str(d) for d in sorted(want-set(raw))][:40]);print("extra",[str(d) for d in sorted(set(raw)-want)][:40])
days=sorted(raw)
print("adjusted differs on",sum(raw[d]!=adj.get(d) for d in days),"days; adjusted rows",len(adj))
print("daily moves above 8%:",[str(b) for a,b in zip(days,days[1:]) if abs(raw[b]/raw[a]-1)>Decimal("0.08")])
S={s["name"]:{date.fromisoformat(o["date"]):float(o["value"]) for o in s["observations"]} for f in (R.DASHBOARD,R.MARKET) for s in json.loads(f.read_text(encoding="utf-8"))["series"]}
fx=next(v for k,v in S.items() if "달러" in k and "원" in k)
def at(series,d):
    for _ in range(12):
        if d in series:return series[d]
        d-=timedelta(days=1)
weeks=days[::5]
for name in ("S&P 500","글로벌주식형 2호","글로벌 고배당 주식형","글로벌 ESG 주식형","은퇴맞춤 TDF2055","적극 포트폴리오형"):
    v=S.get(name) or S.get("SP500")
    res=[]
    for lag in ((0,) if name.startswith("S&P") else (1,2)):
        for unit in ("USD","KRW"):
            idx=lambda d:float(raw[d])*(at(fx,d+timedelta(days=1)) if unit=="KRW" else 1)
            p=[(idx(b)/idx(a)-1,v[b+timedelta(days=lag)]/v[a+timedelta(days=lag)]-1) for a,b in zip(weeks,weeks[1:]) if a+timedelta(days=lag) in v and b+timedelta(days=lag) in v]
            if len(p)>30:res.append(f"lag{lag} {unit} {st.correlation(*zip(*p)):.3f}")
    print("weekly correlation",name,res)
