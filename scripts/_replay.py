from datetime import date,timedelta
import test_daily_release as T,daily_release as R
end=date.fromisoformat(T.DASH["as_of"]);old=end-timedelta(days=6);tok=[]
d=T.rollback(T.DASH,old.isoformat());m=T.rollback(T.MARKET,old.isoformat());m["series"]=[s for s in m["series"] if s["id"]!="NASDAQ100"]
m=R.add_nasdaq100(m,R.nasdaq100(T.CAL,R.HISTORY_START,old,tok),T.CAL)
raw=R.collect(T.CAL,old-timedelta(days=7),end,None,tok)
nd,nm=R.build(d,m,raw,end,T.CAL)
def same(a,b):return all(x["date"]==y["date"] and abs(x["value"]-y["value"])<2e-6 for x,y in zip(a["observations"],b["observations"],strict=True))
pub={s["id"]:s for s in T.DASH["series"]+T.MARKET["series"]}
print("Verified replay",old,"->",end,len(nd["series"])+len(nm["series"]),"series; published 36 reproduced:",all(same(s,pub[s["id"]]) for s in nd["series"]+nm["series"] if s["id"]!="NASDAQ100"),"; Nasdaq latest",nm["series"][0]["latest_date"])
