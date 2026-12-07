"""Read-only history route discovery; no NAV values logged."""
import json
import re
import time
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, build_opener, HTTPCookieProcessor
from http.cookiejar import CookieJar
from probe_target_mapping import TARGETS, CODE
from probe_metlife import Inspect

ROOT="https://pub.insure.or.kr/compareDis/variableInsrn/fundDay/"
def main():
    opener=build_opener(HTTPCookieProcessor(CookieJar()))
    for target in (TARGETS[0],next(t for t in TARGETS if t["name"]=="채권형")):
        params=urlencode({"stdYmd":"20261204","memberCd":CODE,"fundCd":target["fund_code"]})
        url=ROOT+"fundInfoViewPopup.do?"+params
        result={"fund":target["name"],"code":target["fund_code"]}
        try:
            with opener.open(Request(url,headers={"User-Agent":"QStonePark-SourceAudit/0.1","Referer":ROOT+"list.do"}),timeout=25) as resp:
                html=resp.read(2_000_000).decode(resp.headers.get_content_charset() or "utf-8",errors="replace")
                p=Inspect()
                p.feed(html)
                result.update(status=resp.status,final_path=urlsplit(resp.geturl()).path,forms=p.forms,fields=p.fields,
                    headers=p.headers[:80],links=p.links,
                    route_lines=[s.strip()[:300] for s in html.splitlines() if re.search(r"(?i)(url\s*:|\.attr\(['\"]action|\.do[?'\"]|excelDownload|search_stdStartYmd|search_stdEndYmd)",s)][:50],
                    identity_found=target["fund_code"] in html,
                    tab_lines=[s.strip()[:500] for s in html.splitlines() if re.search(r"(?i)(tabId|fundTab|기준가격|기준가|수익률|기간|다운로드)",s)][:100],
                    ajax_context=[m.group(0)[:2000] for m in re.finditer(r"\$\s*\.\s*ajax\s*\(\s*\{[\s\S]{0,1800}",html)][:4])
        except Exception as e:
            result.update(error=type(e).__name__,detail=str(e)[:150])
        print(json.dumps(result,ensure_ascii=False),flush=True)
        time.sleep(2)
if __name__=="__main__":
    main()
