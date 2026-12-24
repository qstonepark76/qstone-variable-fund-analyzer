"""Raw daily values for the four market indicators outside KIS. Values are never logged."""
import json,os,re,time as clock
from datetime import date,datetime,time,timedelta
from decimal import Decimal,InvalidOperation
from urllib.request import Request,urlopen
from urllib.error import HTTPError,URLError
from xml.etree import ElementTree
from reference_date import NY

ECOS={"KR10Y":("817Y002","010210000"),"USDKRW":("731Y001","0000001")}
ECOS_URL="https://ecos.bok.or.kr/api/StatisticSearch/"
XAUS_URL="https://xaus.com/api/v1/history?days=90&compact=1"
TREASURY_URL="https://home.treasury.gov/resource-center/data-chart-center/interest-rates/pages/xml?data=daily_treasury_yield_curve&field_tdr_date_value_month="

def get(url,attempts=5,opener=urlopen,sleep=clock.sleep):
    """Retry dropped connections only; an answer from the server, even an error, is final."""
    for i in range(attempts):
        try:
            with opener(Request(url,headers={"User-Agent":"QStonePark-FundDashboard/1.0"}),timeout=20) as r:
                return r.read(8_000_000)
        except HTTPError as exc:raise ValueError("HTTP "+str(exc.code)) from None
        except (URLError,TimeoutError,ConnectionError) as exc:
            reason=type(getattr(exc,"reason",exc)).__name__
            if i+1==attempts:raise ValueError(f"connection failed {attempts} times ({reason})") from None
            sleep(10*(i+1))

def add(out,day,value):
    try:v=Decimal(str(value))
    except InvalidOperation:raise ValueError("Invalid value") from None
    if not v.is_finite() or v<=0 or day in out:raise ValueError("Invalid or duplicate value")
    out[day]=v

def ecos(sid,start,end,fetch=get):
    key=os.environ.get("ECOS_API_KEY","").strip()
    if not key:raise ValueError("ECOS_API_KEY secret is not registered")
    if not re.fullmatch(r"[A-Za-z0-9]+",key):raise ValueError("ECOS_API_KEY format is invalid")
    table,item=ECOS[sid]
    payload=json.loads(fetch(f"{ECOS_URL}{key}/json/kr/1/100/{table}/D/{start:%Y%m%d}/{end:%Y%m%d}/{item}"))
    body=payload.get("StatisticSearch")
    if not body:
        code=str(payload.get("RESULT",{}).get("CODE",""))
        raise ValueError("ECOS returned "+(code if re.fullmatch(r"[A-Z]+-\d+",code) else "no data"))
    out={}
    for r in body["row"]:
        if r["STAT_CODE"]!=table or r["ITEM_CODE1"]!=item:raise ValueError("Unexpected ECOS series")
        d=datetime.strptime(r["TIME"],"%Y%m%d").date()
        if not start<=d<=end:raise ValueError("ECOS date outside range")
        add(out,d,r["DATA_VALUE"])
    return out

def treasury(start,end,fetch=get):
    out={};month=start.replace(day=1)
    ns="{http://schemas.microsoft.com/ado/2007/08/dataservices}"
    while month<=end:
        root=ElementTree.fromstring(fetch(TREASURY_URL+f"{month:%Y%m}"))
        for p in root.iter("{http://schemas.microsoft.com/ado/2007/08/dataservices/metadata}properties"):
            d=date.fromisoformat((p.findtext(ns+"NEW_DATE") or "")[:10])
            value=p.findtext(ns+"BC_10YEAR")
            if start<=d<=end and value:add(out,d,value)
        month=(month+timedelta(days=32)).replace(day=1)
    return out

def gold(start,end,fetch=get):
    p=json.loads(fetch(XAUS_URL))
    if (p.get("symbol"),p.get("interval"),p.get("currency"),p.get("unit"))!=("XAUUSD","daily","USD","troy_oz"):
        raise ValueError("Unexpected gold series")
    out={}
    for r in p["points"]:
        d=date.fromisoformat(r["d"])
        if start<=d<=end:add(out,d,r["c"])
    if not out:raise ValueError("No gold data")
    # The daily gold session ends 17:00 New York; an earlier cached reply may hold a provisional close.
    updated=datetime.fromisoformat(p["updated_at"].replace("Z","+00:00"))
    if updated<datetime.combine(max(out),time(17),NY):raise ValueError("Gold close not final yet")
    return out

def us_bond_holiday(d):
    """Treasury publishes no curve on Columbus Day and Veterans Day although stocks trade."""
    columbus=d.month==10 and d.weekday()==0 and 8<=d.day<=14
    v=date(d.year,11,11)
    observed=v-timedelta(days=1) if v.weekday()==5 else v+timedelta(days=1) if v.weekday()==6 else v
    return columbus or d==observed
