from datetime import date,timedelta
import time,test_daily_release as T,daily_release as R
end=date.fromisoformat(T.DASH["as_of"]);old=end-timedelta(days=6);tok=[]
m=T.rollback(T.MARKET,old.isoformat());m["series"]=[s for s in m["series"] if s["id"]!="NASDAQ100"]
time.sleep(65)
s=R.add_nasdaq100(m,R.nasdaq100(T.CAL,R.HISTORY_START,old,tok),T.CAL)["series"][0]
start=old-timedelta(days=7)
n=R.extend(s,R.nasdaq100(T.CAL,start,end,tok),old,end,R.expected_sessions(T.CAL,"NASDAQ100",old,end),"previous_year_end")
print("Nasdaq 100 replay verified:",old,"->",end,"added",n,"sessions, total",len(s["observations"]))
