"""Read-only source discovery; does not certify data or publish prices."""
import json
import re
import urllib.request
import urllib.error
import http.cookiejar
from html.parser import HTMLParser
from urllib.parse import urlsplit

BASE = "https://brand.metlife.co.kr"
TARGETS = [
    "https://brand.metlife.co.kr/",
    "https://pub.insure.or.kr/",
    "https://pub.insure.or.kr/compareDis/variableInsrn/fundDay/list.do",
    "https://pub.insure.or.kr/compareDis/variableInsrn/prodFund/list.do",
    "https://pub.insure.or.kr/compareDis/variableInsrn/pastProfit/list.do",
    "https://pub.insure.or.kr/compareDis/variableInsrn/prodCompare/assurance/listNew.do?search_prodGroup=024400010001",
    "/pn/paReal/retrieveVrinsPaBprcPcndList.do",
    "/pn/paReal/retrieveVrinsPaYieldPcndSearch.do?fndDvsnId=&pageIndex=1&insProdSeq=10964&scd=Y&submitType=",
]
class Inspect(HTMLParser):
    def __init__(self):
        super().__init__()
        self.forms, self.fields, self.headers, self.scripts = [], [], [], []
        self.in_header = False
        self.parts = []
        self.links = []
        self.link = None
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "a":
            self.link = {"href": a.get("href", ""), "onclick": a.get("onclick", ""), "text": ""}
        if tag == "form":
            self.forms.append({"method": a.get("method"), "action": a.get("action")})
        if tag in ("input", "select", "button") and a.get("name"):
            self.fields.append({"tag": tag, "name": a["name"], "type": a.get("type")})
        if tag == "th":
            self.in_header = True
            self.parts = []
        if tag == "script" and a.get("src"):
            self.scripts.append(a["src"])
    def handle_data(self, data):
        if self.link is not None:
            self.link["text"] += data
        if self.in_header:
            self.parts.append(data)
    def handle_endtag(self, tag):
        if tag == "a" and self.link is not None:
            link = self.link
            link["text"] = " ".join(link["text"].split())
            if any(term in link["text"] for term in ("펀드현황", "펀드운영현황", "과거수익률")) and link not in self.links:
                self.links.append(link)
            self.link = None
        if tag == "th":
            self.headers.append(" ".join(" ".join(self.parts).split()))
            self.in_header = False

def main():
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    for path in TARGETS:
        url = path if path.startswith("https://") else BASE + path
        result = {"path": path}
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "QStonePark-SourceAudit/0.1", "Accept": "text/html", "Accept-Language": "ko-KR"})
            with opener.open(req, timeout=25) as response:
                raw = response.read(2_000_000)
                content_type = response.headers.get("Content-Type", "")
                charset = response.headers.get_content_charset()
                if not charset:
                    match = re.search(br'charset\s*=\s*["\']?([\w-]+)', raw[:8192], re.I)
                    charset = match.group(1).decode("ascii") if match else "utf-8"
                try:
                    html = raw.decode(charset, errors="replace")
                except LookupError:
                    html = raw.decode("utf-8", errors="replace")
                parsed = Inspect()
                parsed.feed(html)
                final = urlsplit(response.geturl())
                association = {}
                if final.hostname == "pub.insure.or.kr" and "/variableInsrn/" in final.path:
                    association["company_controls"] = [re.sub(r"\s+", " ", m.group(0))[:500] for m in re.finditer(r"<input\b[^>]*name=[\"\']search_memberCd[\"\'][^>]*>[^<]*(?:<label[^>]*>[^<]*</label>)?", html, re.I)][:30]
                    association["query_script_lines"] = [s.strip()[:450] for s in html.splitlines() if re.search(r"(?i)(form\.action|\.attr\(['\"]action|function\s+fn_.*(search|list)|/fundDay/|/prodFund/|search_stdYmd.*val\()", s)][:40]
                    association["date_controls"] = re.findall(r"<input\b[^>]*name=[\"\']search_stdYmd[\"\'][^>]*>", html, re.I)[:2]
                    association["company_name_occurrences"] = html.count("메트라이프")
                    association["metlife_context"] = [re.sub(r"\s+", " ", html[max(0,m.start()-500):m.end()+200]) for m in re.finditer("메트라이프", html)][:4]
                    association["search_function"] = [m.group(0)[:2500] for m in re.finditer(r"function fn_search\(pageNo\)\s*\{[\s\S]{0,2200}", html)][:1]
                    association["fund_popup_examples"] = re.findall(r"(?i)(?:fn_\w+|javascript:\w+)\([^;\n]{0,180}\)", html)[-30:]

                result.update(status=response.status, final_host=final.hostname, final_path=final.path,
                    content_type=content_type, bytes=len(raw), forms=parsed.forms[:25],
                    field_names=parsed.fields[:80], fund_menu_links=parsed.links[:20], table_headers=parsed.headers[:80],
                    script_paths=[urlsplit(s).path for s in parsed.scripts[:30]],
                    contains_nav_terms=bool(re.search("기준가|기준가격|수익률", html)),
                    contains_product_id="10964" in html, association=association)
        except urllib.error.HTTPError as e:
            location = urlsplit(e.headers.get("Location", ""))
            result.update(status=e.code, redirect_host=location.hostname, redirect_path=location.path, error="HTTP error; no bypass attempted")
        except Exception as e:
            result.update(error=type(e).__name__, detail=str(e)[:200])
        print(json.dumps(result, ensure_ascii=False))
    print("Discovery only: fund identity, dated NAV rows, historical coverage and reuse rights remain unverified.")
if __name__ == "__main__":
    main()
