"""Raw daily values for the market-comparison indicators. Values are never logged."""
import json,os,re,time as clock
from datetime import date,datetime,time,timedelta
from decimal import Decimal,InvalidOperation
from urllib.request import Request,urlopen
from urllib.error import HTTPError,URLError
from xml.etree import ElementTree
from reference_date import NY
from kis_benchmark import parse,request

ECOS={"KR10Y":("817Y002","010210000"),"USDKRW":("731Y001","0000001")}
ECOS_URL="https://ecos.bok.or.kr/api/StatisticSearch/"
XAUS_URL="https://xaus.com/api/v1/history?days=90&compact=1"
TREASURY_URL="https://home.treasury.gov/resource-center/data-chart-center/interest-rates/pages/xml?data=daily_treasury_yield_curve&field_tdr_date_value_month="

KIS_NASDAQ100={"api_path":"/uapi/overseas-price/v1/quotations/inquire-daily-chartprice","tr_id":"FHKST03030100","market":"N","symbol":"NDX","close_field":"ovrs_nmix_prpr"}
KIS_ACWI={"api_path":"/uapi/overseas-price/v1/quotations/dailyprice","tr_id":"HHDFS76240000","exchange":"NAS","symbol":"ACWI","code":"DNASACWI"}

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

def is_nasdaq100(name):
    """Accept only the Nasdaq-100 itself, not the Composite, futures or variants such as equal weight."""
    name=re.sub(r"[^A-Z0-9가-힣]","",str(name).upper())
    return re.fullmatch(r"(나스닥|NASDAQ|나스닥NASDAQ)100(지수|INDEX)?",name) is not None

def nasdaq100(start,end,expected,token,fetch=request,sleep=clock.sleep):
    """Nasdaq-100 closes from KIS, which must match every US session in `expected` exactly."""
    headers={"authorization":"Bearer "+token,"appkey":os.environ["KIS_FUND_APP_KEY"],"appsecret":os.environ["KIS_FUND_APP_SECRET"],"tr_id":KIS_NASDAQ100["tr_id"],"custtype":"P","content-type":"application/json"}
    out={}
    def read(first,last):
        params={"FID_COND_MRKT_DIV_CODE":KIS_NASDAQ100["market"],"FID_INPUT_ISCD":KIS_NASDAQ100["symbol"],"FID_INPUT_DATE_1":f"{first:%Y%m%d}","FID_INPUT_DATE_2":f"{last:%Y%m%d}","FID_PERIOD_DIV_CODE":"D"}
        for left in (2,1,0):
            try:payload,cont=fetch(KIS_NASDAQ100["api_path"],params,headers);break
            except HTTPError as exc:raise ValueError("KIS HTTP "+str(exc.code)) from None
            except (URLError,TimeoutError,ConnectionError):
                if not left:raise ValueError("KIS connection failed 3 times") from None
                sleep(10)
        if cont in ("M","F"):raise ValueError("Unexpected pagination")
        meta=payload.get("output1")
        name=meta.get("hts_kor_isnm","") if isinstance(meta,dict) else ""
        if not is_nasdaq100(name):raise ValueError("Index identity is not Nasdaq 100: "+repr(str(name)[:40]))
        for d,v in parse(payload,KIS_NASDAQ100["close_field"],first,last).items():
            if d<start:continue
            if d in out and out[d]!=v:raise ValueError("Conflicting Nasdaq 100 values")
            out[d]=v
        sleep(1)
    first=start
    while first<=end:
        last=min(end,first+timedelta(days=27));read(first,last);first=last+timedelta(days=1)
    # KIS sometimes leaves sessions out of a window; the same days appear when asked for differently.
    for before,after in ((0,6),(3,3),(7,0),(8,8)):
        for d in sorted(expected-set(out)):
            if d not in out:read(d-timedelta(days=before),min(end,d+timedelta(days=after)))
    missing=sorted(expected-set(out));extra=sorted(set(out)-expected)
    if missing:raise ValueError("Nasdaq 100 sessions missing: "+", ".join(map(str,missing[:20]))+f" ({len(missing)})")
    if extra:raise ValueError("Nasdaq 100 has days outside the US calendar: "+", ".join(map(str,extra[:20])))
    return out

def acwi(start,end,expected,token,fetch=request,sleep=clock.sleep):
    """Unadjusted closes of the iShares MSCI ACWI ETF from KIS, matching every US session in `expected`.

    Adjusted prices are not used: each dividend rewrites the whole past, which could never match published days."""
    headers={"authorization":"Bearer "+token,"appkey":os.environ["KIS_FUND_APP_KEY"],"appsecret":os.environ["KIS_FUND_APP_SECRET"],"tr_id":KIS_ACWI["tr_id"],"custtype":"P","content-type":"application/json"}
    seen={};last=end
    while last>=start:
        params={"AUTH":"","EXCD":KIS_ACWI["exchange"],"SYMB":KIS_ACWI["symbol"],"GUBN":"0","BYMD":f"{last:%Y%m%d}","MODP":"0"}
        for left in (2,1,0):
            try:payload,_=fetch(KIS_ACWI["api_path"],params,headers);break
            except HTTPError as exc:raise ValueError("KIS HTTP "+str(exc.code)) from None
            except (URLError,TimeoutError,ConnectionError):
                if not left:raise ValueError("KIS connection failed 3 times") from None
                sleep(10)
        if str(payload.get("rt_cd"))!="0":raise ValueError("KIS response unsuccessful")
        meta=payload.get("output1")
        if not isinstance(meta,dict) or meta.get("rsym")!=KIS_ACWI["code"]:raise ValueError("Security identity is not the ACWI ETF")
        page={}
        for r in payload.get("output2") or []:
            if r and r.get("xymd"):add(page,datetime.strptime(r["xymd"],"%Y%m%d").date(),r["clos"])
        if any(d>last for d in page):raise ValueError("Date outside requested window")
        if not page:break
        seen.update(page);last=min(page)-timedelta(days=1);sleep(1)
    out={d:v for d,v in seen.items() if d>=start}
    missing=sorted(expected-set(out));extra=sorted(set(out)-expected)
    if missing:raise ValueError("ACWI sessions missing: "+", ".join(map(str,missing[:20]))+f" ({len(missing)})")
    if extra:raise ValueError("ACWI has days outside the US calendar: "+", ".join(map(str,extra[:20])))
    # A share split would look like a market crash in unadjusted prices.
    ordered=sorted(out)
    for a,b in zip(ordered,ordered[1:]):
        if not Decimal("0.75")<out[b]/out[a]<Decimal("1.33"):raise ValueError("ACWI price jump, possible share split, on "+str(b))
    return out

def us_bond_holiday(d):
    """Treasury publishes no curve on Columbus Day and Veterans Day although stocks trade."""
    columbus=d.month==10 and d.weekday()==0 and 8<=d.day<=14
    v=date(d.year,11,11)
    observed=v-timedelta(days=1) if v.weekday()==5 else v+timedelta(days=1) if v.weekday()==6 else v
    return columbus or d==observed
