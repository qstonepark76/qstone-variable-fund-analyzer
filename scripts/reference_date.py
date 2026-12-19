"""Shared comparison cutoff. Dates are market-local session labels, never UTC close dates."""
from datetime import datetime,date,timedelta,time
from zoneinfo import ZoneInfo
SEOUL=ZoneInfo("Asia/Seoul")
NY=ZoneInfo("America/New_York")
def comparison_date(now):
    if now.tzinfo is None:raise ValueError("Timezone-aware execution time required")
    local=now.astimezone(SEOUL)
    if local.weekday()==6 or local.time()<time(7):
        raise ValueError("Not a Monday-Saturday 07:00-or-later execution")
    return local.date()-timedelta(days=1)
def last_session(day,calendar,market):
    start=date.fromisoformat(calendar["start"]);end=date.fromisoformat(calendar["end"])
    if not start<=day<=end:raise ValueError("Verified market calendar does not cover cutoff")
    closed={date.fromisoformat(d) for d in calendar[market]["closures"]}
    while day>=start:
        if day.weekday()<5 and day not in closed:return day
        day-=timedelta(days=1)
    raise ValueError("No prior session within verified history")
def plan(now,calendar):
    day=comparison_date(now)
    sessions={k:last_session(day,calendar,k) for k in ("KOSPI","SP500")}
    # US close belongs to its New York local session, even after midnight in Korea.
    us_close=datetime.combine(sessions["SP500"],time(16),NY)
    if us_close>now:raise ValueError("US session not yet closed")
    return {"comparison_date":day.isoformat(),"fund_date":day.isoformat(),"KOSPI":sessions["KOSPI"].isoformat(),"SP500":sessions["SP500"].isoformat()}
