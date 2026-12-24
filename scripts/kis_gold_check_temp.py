"""Temporary, read-only. Never prints prices or credentials."""
import io,json,os,re,sys,time,zipfile
from datetime import date
from urllib.request import urlopen
from urllib.error import HTTPError,URLError
import kis_benchmark as K
PATH="/uapi/overseas-price/v1/quotations/inquire-daily-chartprice"
MASTER="https://new.real.download.dws.co.kr/common/master/frgn_code.mst.zip"

def retry(fn,what,tries=4,wait=70):
    for i in range(tries):
        try:return fn()
        except HTTPError as e:raise SystemExit(f"{what}: HTTP {e.code}") from None
        except (URLError,TimeoutError,ConnectionError,SystemExit) as e:
            if isinstance(e,SystemExit) and "connection" not in str(e):raise
            print(f"{what}: connection failed ({i+1}/{tries})",flush=True)
            if i+1==tries:raise SystemExit(what+": gave up") from None
            time.sleep(wait)

def ask(head,code,a,b,market="S"):
    q={"FID_COND_MRKT_DIV_CODE":market,"FID_INPUT_ISCD":code,"FID_INPUT_DATE_1":f"{a:%Y%m%d}","FID_INPUT_DATE_2":f"{b:%Y%m%d}","FID_PERIOD_DIV_CODE":"D"}
    time.sleep(1)
    return retry(lambda:K.request(PATH,q,head),"quote",3)

def main():
    raw=retry(lambda:urlopen(MASTER,timeout=60).read(5_000_000),"master file")
    z=zipfile.ZipFile(io.BytesIO(raw))
    rows=[l for l in z.read(z.namelist()[0]).decode("cp949","replace").splitlines() if l]
    kinds={}
    for l in rows:kinds[l[0]]=kinds.get(l[0],0)+1
    print("master rows by type",kinds)
    cand=[]
    for l in rows:
        text=re.sub(r"\s+"," ",l[11:80]).strip()
        if l[0]=="S" or re.search(r"gold|(국제|선물|현물|런던|뉴욕|순)\s*금|금\s*(선물|현물|시세)|comex|xau",text,re.I):
            cand.append((l[0],l[1:11].strip(),text))
    for c in cand:print("candidate",c)
    key,sec=os.environ["KIS_FUND_APP_KEY"],os.environ["KIS_FUND_APP_SECRET"]
    token=retry(lambda:K.issue_token(key,sec),"token")
    head={"authorization":"Bearer "+token,"appkey":key,"appsecret":sec,"tr_id":"FHKST03030100","custtype":"P","content-type":"application/json"}
    a,b=date(2026,12,1),date(2026,12,23)
    for kind,code,text in cand[:40]:
        for market in dict.fromkeys(("S",kind)):
            p,cont=ask(head,code,a,b,market)
            meta=p.get("output1") or {}
            days=sorted(r["stck_bsop_date"] for r in p.get("output2") or [] if r and r.get("stck_bsop_date"))
            print("probe",market,code,"|",text,"| rt",p.get("rt_cd"),p.get("msg_cd"),"| name",meta.get("hts_kor_isnm"),"| code",meta.get("stck_shrn_iscd"),"| days",len(days),days[:1],days[-1:],flush=True)
main()
