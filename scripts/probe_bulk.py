"""Two public read-only tab requests, structural metadata only."""
import json
import re
import time
from urllib.parse import urlencode
from urllib.request import Request, build_opener, HTTPCookieProcessor
from http.cookiejar import CookieJar
from html.parser import HTMLParser
from probe_target_mapping import TARGETS,CODE
from probe_metlife import Inspect
ROOT="https://pub.insure.or.kr/compareDis/variableInsrn/fundDay/"
class Controls(HTMLParser):
    def __init__(self):
        super().__init__()
        self.controls=[]
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag in ("input","select","button") and a.get("name"):
            self.controls.append({k:a[k] for k in ("name","type","id","value") if k in a and k!="value" or k=="value" and a.get("type")!="password"})
def main():
    opener=build_opener(HTTPCookieProcessor(CookieJar()))
    for t in (TARGETS[0],next(t for t in TARGETS if t["name"]=="채권형")):
        args={"fundTabId":"fundProfit","stdYmd":"20261204","memberCd":CODE,"fundCd":t["fund_code"]}
        url=ROOT+"fundProfitAjax.do?"+urlencode(args)
        result={"bulk_fund":t["name"]}
        try:
            req=Request(url,headers={"User-Agent":"QStonePark-SourceAudit/0.1","Referer":ROOT+"fundInfoViewPopup.do?"+urlencode(args),"X-Requested-With":"XMLHttpRequest","Accept":"text/html"})
            with opener.open(req,timeout=25) as resp:
                html=resp.read(3_000_000).decode(resp.headers.get_content_charset() or "utf-8",errors="replace")
                p=Inspect();p.feed(html)
                c=Controls();c.feed(html)
                result.update(status=resp.status,forms=p.forms,headers=p.headers,controls=c.controls,
                    route_lines=[s.strip()[:400] for s in html.splitlines() if re.search(r"(?i)(url\s*:|\.attr\(['\"]action|\.do[?'\"]|excelDownload|search_stdStartYmd|search_stdEndYmd|function fn_|dataType\s*:)",s) and len(s)<500][:70],
                    date_mentions=len(re.findall(r"20\d{2}[-./]\d{2}[-./]\d{2}",html)),
                    has_nav_label=bool(re.search("기준가격|기준가",html)))
        except Exception as e:
            result.update(error=type(e).__name__,detail=str(e)[:150])
        print(json.dumps(result,ensure_ascii=False),flush=True)
        time.sleep(2)
if __name__=="__main__":
    main()
