"""Temporary, read-only. Never prints prices or credentials."""
import json,os,re,statistics as S,time
from datetime import date,timedelta
from urllib.error import HTTPError,URLError
import kis_benchmark as K
PATH="/uapi/overseas-price/v1/quotations/inquire-daily-chartprice"
ROOT=K.ROOT
# Symbols and descriptions read from the official frgn_code.mst master file.
CODES={"XAUUSDCOMP":"C","NYGOLD":"C","GOLDLNPM":"C"}

def retry(fn,what,tries=3,wait=70):
    for i in range(tries):
        try:return fn()
        except HTTPError as e:
            print(f"{what}: HTTP {e.code} ({i+1}/{tries})",flush=True)
            if e.code!=500 or i+1==tries:raise SystemExit(what+": gave up") from None
            time.sleep(10)
        except (URLError,TimeoutError,ConnectionError,SystemExit) as e:
            if isinstance(e,SystemExit) and "connection" not in str(e):raise
            print(f"{what}: connection failed ({i+1}/{tries})",flush=True)
            if i+1==tries:raise SystemExit(what+": gave up") from None
            time.sleep(wait)

def ask(head,code,a,b,market="S"):
    q={"FID_COND_MRKT_DIV_CODE":market,"FID_INPUT_ISCD":code,"FID_INPUT_DATE_1":f"{a:%Y%m%d}","FID_INPUT_DATE_2":f"{b:%Y%m%d}","FID_PERIOD_DIV_CODE":"D"}
    time.sleep(1)
    return retry(lambda:K.request(PATH,q,head),"quote",3)


START,END=date(2024,1,1),date(2026,12,23)

def collect(head,market,code,want):
    out={};a=START
    while a<=END:
        b=min(END,a+timedelta(days=48))   # 100-day windows were cut off at 66 rows
        p,cont=ask(head,code,a,b,market)
        if cont in ("M","F"):print("  pagination flag",code,a)
        got=K.parse(p,"ovrs_nmix_prpr",a,b)
        if len(got)>=60:print("  possible truncation",code,a)
        out.update(got);a=b+timedelta(days=1)
    # Long windows drop their earliest rows, so ask again for every missing day in short windows.
    left=sorted(want-set(out));first=len(left);calls=clash=0
    while left:
        a=left[0];b=min(a+timedelta(days=9),END);calls+=1
        got=K.parse(ask(head,code,a,b,market)[0],"ovrs_nmix_prpr",a,b)
        clash+=sum(out.get(d,v)!=v for d,v in got.items());out.update(got)
        left=[d for d in left if d>b]
    print(code,"missing after long windows",first,"-> after",calls,"short re-requests",len(want-set(out)),"| conflicting values",clash,flush=True)
    return {d:float(v) for d,v in out.items()}

def rets(s):
    d=sorted(s);return {y:(s[y]/s[x]-1)*100 for x,y in zip(d,d[1:])}
def back(d,m):
    y,k=divmod(d.year*12+d.month-1-m,12);k+=1
    last=(date(y+(k==12),k%12+1,1)-timedelta(days=1)).day
    return date(y,k,min(d.day,last))
def period(s,end,base):
    a=[d for d in s if d<=base];b=[d for d in s if d<=end]
    return (s[max(b)]/s[max(a)]-1)*100 if a and b else None
def corr(x,y):
    c=sorted(set(x)&set(y));return round(S.correlation([x[d] for d in c],[y[d] for d in c]),3)
def pct(v,q):v=sorted(v);return round(v[min(len(v)-1,int(q*len(v)))],2)

def compare(label,g,k,verbose=True):
    common=sorted(set(g)&set(k));g={d:g[d] for d in common};k={d:k[d] for d in common}
    rg,rk=rets(g),rets(k);df={d:rk[d]-rg[d] for d in rg};ab=[abs(v) for v in df.values()]
    f=common[0];gap={d:abs((k[d]/k[f])/(g[d]/g[f])-1)*100 for d in common}
    print(f"[{label}] common {len(common)} | daily diff pp median {S.median(ab):.3f} p90 {pct(ab,.9)} p99 {pct(ab,.99)} max {max(ab):.2f} | days >0.5pp {sum(x>.5 for x in ab)} >1pp {sum(x>1 for x in ab)} | corr {corr(rg,rk)} | index gap pct median {S.median(gap.values()):.2f} max {max(gap.values()):.2f} last {gap[common[-1]]:.2f}")
    if not verbose:return df
    print("  shifted corr (date alignment): k lag+1",corr({b:rg[b] for b in rg},{common[i+1]:rk[common[i]] for i in range(1,len(common)-1)}),"k lag-1",corr(rg,{common[i-1]:rk[common[i]] for i in range(2,len(common))}))
    print("  largest days",[(d.isoformat(),round(df[d],2)) for d in sorted(df,key=lambda d:-abs(df[d]))[:12]])
    for name,base in (("1D",None),("1M",1),("3M",3),("6M",6),("1Y",12),("YTD",0)):
        def one(e):
            b=max((d for d in common if d<e),default=e) if base is None else date(e.year-1,12,31) if base==0 else back(e,base)
            x,y=period(g,e,b),period(k,e,b);return None if x is None or y is None else y-x
        hist=[abs(v) for v in map(one,common) if v is not None]
        print(f"  screen {name}: now {one(common[-1]):+.2f}pp | all past dates median {S.median(hist):.2f} p95 {pct(hist,.95)} max {max(hist):.2f} (n={len(hist)})")
    for y in (2024,2025):
        b=common[0] if y==2024 else date(y-1,12,31);e=date(y,12,31)
        print(f"  calendar year {y}: {period(k,e,b)-period(g,e,b):+.2f}pp")
    return df

def runs(g,k,spot):
    """Stretches where NYGOLD and XAUS disagree; ratio to spot shows which one moved to another contract."""
    c=sorted(set(g)&set(k));ratio={d:k[d]/g[d] for d in c};m=S.median(ratio.values())
    off={d:(ratio[d]/m-1)*100 for d in c};out=[];run=[]
    print("same level (within 0.02%) on",sum(abs(v)<.02 for v in off.values()),"of",len(c),"days")
    for i,d in enumerate(c):
        if abs(off[d])>=.02:run.append(i)
        if run and (abs(off[d])<.02 or i==len(c)-1):out.append(run);run=[]
    for x in out:
        z=[c[i] for i in x];pre=[d for d in c[max(0,x[0]-8):x[0]] if d in spot];sp=[d for d in z if d in spot];t=""
        if pre and sp:
            f=lambda s:(S.median(s[d]/spot[d] for d in sp)/S.median(s[d]/spot[d] for d in pre)-1)*100
            t=f"vs spot, change from before: XAUS {f(g):+.2f}% NYGOLD {f(k):+.2f}%"
        print("  run",z[0],z[-1],len(z),"days | gap min/median/max",*(round(q([off[d] for d in z]),2) for q in (min,S.median,max)),t)

def main():
    cal=json.loads((ROOT/"config/benchmark-calendar-2024-2026.json").read_text())
    ser=json.loads((ROOT/"data/market-comparison.json").read_text())["series"]
    gold={date.fromisoformat(o["date"]):float(o["value"]) for s in ser if s["id"]=="GOLD" for o in s["observations"]}
    closed=set(cal["SP500"]["closures"]);n=(END-START).days+1
    us={d for d in (START+timedelta(days=i) for i in range(n)) if d.weekday()<5 and d.isoformat() not in closed}
    iso=lambda x:[d.isoformat() for d in sorted(x)]
    def dates(name,s):
        flat=[d for d,v in rets(s).items() if v==0]
        for w,ref in (("US calendar",us),("GOLD",set(gold))):
            m,e=ref-set(s),set(s)-ref
            print(f"{name}: days {len(s)} first {min(s)} last {max(s)} | vs {w} ({len(ref)}): missing {len(m)} {iso(m)} extra {len(e)} {iso(e)}")
        print(f"{name}: weekend days {sum(d.weekday()>4 for d in s)}, unchanged-from-previous-day {len(flat)} {iso(flat)[:15]}")
    dates("XAUS",gold)
    key,sec=os.environ["KIS_FUND_APP_KEY"],os.environ["KIS_FUND_APP_SECRET"]
    token=retry(lambda:K.issue_token(key,sec),"token")
    head={"authorization":"Bearer "+token,"appkey":key,"appsecret":sec,"tr_id":"FHKST03030100","custtype":"P","content-type":"application/json"}
    use={}
    for code,kind in CODES.items():
        for market in ("N",):
            p,_=ask(head,code,date(2026,12,1),END,market)
            meta=p.get("output1") or {};days=[r["stck_bsop_date"] for r in p.get("output2") or [] if r and r.get("stck_bsop_date")]
            print("probe",market,code,"| rt",p.get("rt_cd"),p.get("msg_cd"),"| name",repr(meta.get("hts_kor_isnm")),"| code",meta.get("stck_shrn_iscd"),"| days",len(days),flush=True)
            if days and code not in use:use[code]=market
    data={}
    for code,market in use.items():
        try:data[code]=collect(head,market,code,us|set(gold))
        except Exception as e:print("collect failed",code,type(e).__name__,str(e) if isinstance(e,ValueError) else "");continue
        dates(code,data[code])
    diffs={c:compare(c+" vs XAUS",gold,s) for c,s in data.items() if len(s)>200}
    names=list(diffs)
    g,k,sp=gold,data["NYGOLD"],data["XAUUSDCOMP"]
    c=[d for d in sorted(set(g)&set(k)&set(sp)) if d>=date(2026,11,2)];pre=[d for d in c if d<date(2026,11,24)]
    base={n:S.median(s[d]/sp[d] for d in pre) for n,s in (("X",g),("N",k))}
    print("level vs XAUUSDCOMP relative to 2-23 Nov, pct (XAUS, NYGOLD)",[(d.isoformat()[5:],round((g[d]/sp[d]/base["X"]-1)*100,2),round((k[d]/sp[d]/base["N"]-1)*100,2)) for d in c])
    if "NYGOLD" in data and "GOLDLNPM" in data:runs(gold,data["NYGOLD"],data["GOLDLNPM"])
    for i,a in enumerate(names):
        for b in names[i+1:]:compare(b+" vs "+a,data[a],data[b],False)
    big=sorted({d for v in diffs.values() for d in sorted(v,key=lambda d:-abs(v[d]))[:6]})
    print("same days, diff vs XAUS in pp",names)
    for d in big:print(" ",d,[round(diffs[c][d],2) if d in diffs[c] else None for c in names])
main()
