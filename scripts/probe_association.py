"""Small read-only sample. No price publication, no full backfill."""
import json
import re
import time
from datetime import date
from html.parser import HTMLParser
from urllib.request import Request, build_opener, HTTPCookieProcessor
from urllib.parse import urlencode
from http.cookiejar import CookieJar

URL = "https://pub.insure.or.kr/compareDis/variableInsrn/fundDay/list.do"
CODE = "L72"  # Explicitly matched to 메트라이프생명 in public HTML
class Rows(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows, self.row, self.cell = [], None, None
    def handle_starttag(self, tag, attrs):
        if tag == "tr":
            self.row = {"cells": [], "attrs": []}
        if self.row is not None:
            self.row["attrs"].extend(v for _,v in attrs if v and ("fn_popupFundOpen" in v))
            if tag == "td":
                self.cell = []
    def handle_data(self, text):
        if self.cell is not None:
            self.cell.append(text)
    def handle_endtag(self, tag):
        if tag == "td" and self.row is not None and self.cell is not None:
            self.row["cells"].append(" ".join(" ".join(self.cell).split()))
            self.cell = None
        if tag == "tr" and self.row is not None:
            self.rows.append(self.row)
            self.row, self.cell = None, None

def main():
    opener = build_opener(HTTPCookieProcessor(CookieJar()))
    headers = {"User-Agent":"QStonePark-SourceAudit/0.1","Accept":"text/html","Referer":URL}
    for day in ("2026-12-04","2023-12-29"):
        query = urlencode({"search_memberCd":CODE,"search_stdYmd":day,"pageIndex":"1"})
        result = {"requested_date":day}
        try:
            with opener.open(Request(URL+"?"+query,headers=headers),timeout=25) as resp:
                html = resp.read(3_000_000).decode(resp.headers.get_content_charset() or "utf-8",errors="replace")
                parser=Rows()
                parser.feed(html)
                matches=[]
                for r in parser.rows:
                    for a in r["attrs"]:
                        m=re.search(r"fn_popupFundOpen\(\s*['\"](\d{8})['\"]\s*,\s*['\"](L\d+)['\"]\s*,\s*['\"]([^'\"]+)['\"]",a)
                        if m and m.group(2)==CODE:
                            matches.append((m.group(1),m.group(3),len(r["cells"])))
                result.update(status=resp.status, matched_rows=len(matches),
                    unique_fund_count=len({m[1] for m in matches}),
                    observed_dates=sorted({m[0] for m in matches}),
                    cell_counts=sorted({m[2] for m in matches}),
                    other_company_rows=sum(1 for r in parser.rows if any("fn_popupFundOpen" in a for a in r["attrs"]) and not any("L72" in a for a in r["attrs"])),
                    requested_date_found=day.replace("-","") in {m[0] for m in matches})
        except Exception as e:
            result.update(error=type(e).__name__,detail=str(e)[:150])
        print(json.dumps(result,ensure_ascii=False))
        time.sleep(1)

if __name__=="__main__":
    main()
