"""Limited public-interface range test; do not persist or disclose prices."""
import json,re,time
from urllib.parse import urlencode
from urllib.request import Request,build_opener,HTTPCookieProcessor
from http.cookiejar import CookieJar
from probe_target_mapping import TARGETS,CODE
from probe_association import Rows
from probe_metlife import Inspect
ROOT="https://pub.insure.or.kr/compareDis/variableInsrn/fundDay/"
def main():
    opener=build_opener(HTTPCookieProcessor(CookieJar()))
    t=TARGETS[0]
    base={"fundTabId":"fundProfit","stdYmd":"20261204","memberCd":CODE,"fundCd":t["fund_code"]}
    refer=ROOT+"fundProfitAjax.do?"+urlencode(base)
    headers={"User-Agent":"QStonePark-SourceAudit/0.1","X-Requested-With":"XMLHttpRequest","Referer":refer}
    for start,end in [("2024-01-01","2026-12-04"),("2026-11-04","2026-12-04")]:
        result={"range_start":start,"range_end":end,"fund":t["name"]}
        try:
            params={"memberCd":CODE,"fundCd":t["fund_code"],"search_memberCd":CODE,"search_fundStdStartYmd":start,"search_fundStdEndYmd":end,"search_fundStdType":"D","search_stdYm":""}
            req=Request(ROOT+"fundStdAmtAjax.do?"+urlencode(params),headers=headers)
            with opener.open(req,timeout=30) as resp:
                html=resp.read(4_000_000).decode(resp.headers.get_content_charset() or "utf-8",errors="replace")
                p=Inspect();p.feed(html)
                r=Rows();r.feed(html)
                days=set()
                for row in r.rows:
                    for cell in row["cells"]:
                        m=re.fullmatch(r"(20\d{2})[-./](\d{2})[-./](\d{2})",cell.strip())
                        if m: days.add("-".join(m.groups()))
                result.update(http=resp.status,headers=p.headers,table_rows=len(r.rows),dated_rows=len(days),first=min(days,default=None),last=max(days,default=None),in_range=sum(start<=d<=end for d in days),
                    date_mentions=len(set(re.findall(r"20\d{2}[-./]\d{2}[-./]\d{2}",html))),
                    validation_messages=[m.group(0)[:180] for m in re.finditer(r"[^<>\n]{0,30}(?:조회기간|조회 기간|최대 1년|최대 3년|조회된 데이터가 없습니다|조회된 자료가 없습니다)[^<>\n]{0,60}",html)][:10])
        except Exception as e: result.update(error=type(e).__name__,detail=str(e)[:150])
        print(json.dumps(result,ensure_ascii=False),flush=True)
        time.sleep(2)
if __name__=="__main__":main()
