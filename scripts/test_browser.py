"""Synthetic browser fixtures only. Never used as production data."""
import json
import threading
from pathlib import Path
from http.server import ThreadingHTTPServer,SimpleHTTPRequestHandler
from functools import partial
from playwright.sync_api import sync_playwright
ROOT=Path(__file__).resolve().parents[1]
config=json.loads((ROOT/"config/target-funds.json").read_text(encoding="utf-8"))
series=[]
for t in config["funds"]:
    series.append({"id":t["fund_code"],"name":t["name"],"kind":"fund","currency":"KRW"})
series.extend([{"id":"KOSPI","name":"KOSPI","kind":"benchmark","currency":"KRW"},{"id":"SP500","name":"S&P 500","kind":"benchmark","currency":"USD"}])
for s in series:
    s["observations"]=[{"date":"2024-01-02","value":"100"},{"date":"2026-01-02","value":"100"},{"date":"2026-11-04","value":"105"},{"date":"2026-12-04","value":"110"}]
    s["annual"]={"2026":{"status":"ok","base_date":"2025-12-31","points":[{"date":"2026-01-02","return_pct":0},{"date":"2026-12-04","return_pct":10}]}}
fixture={"schema_version":1,"history_start":"2024-01-01","as_of":"2026-12-04","years":[2024,2025,2026],"series":series}
server=ThreadingHTTPServer(("127.0.0.1",0),partial(SimpleHTTPRequestHandler,directory=str(ROOT)))
threading.Thread(target=server.serve_forever,daemon=True).start()
url=f"http://127.0.0.1:{server.server_port}/"
try:
    with sync_playwright() as p:
        browser=p.chromium.launch()
        page=browser.new_page(viewport={"width":1440,"height":900})
        errors=[]
        page.on("pageerror",lambda e:errors.append(str(e)))
        page.route("**/data/dashboard.json",lambda route:route.fulfill(json=fixture))
        # Isolate the synthetic fixture from the released market data.
        page.route("**/data/market-comparison.json",lambda route:route.fulfill(status=404,body=""))
        page.goto(url)
        page.wait_for_function("document.querySelector('#status').textContent.includes('펀드 30개 · 시장지표 2개')")
        page.locator("#groups .fund").last.wait_for(state="attached")
        assert page.locator("#groups .group").count()==8
        assert page.locator("#groups .fund").count()==30
        page.locator("#year").select_option("2026")
        page.locator("#all").click()
        assert page.locator("#rows tr").count()==30
        assert page.locator("#chart polyline").count()==30
        assert page.locator("#bench input").count()==2
        page.locator("#bench input").nth(0).check()
        page.locator("#bench input").nth(1).check()
        assert page.locator("#rows tr").count()==32
        assert page.locator("#chart polyline[data-series]").evaluate_all("(nodes) => new Set(nodes.map(n=>n.getAttribute('data-series'))).size")==32
        initial=page.locator("#rows").inner_text()
        assert page.locator("#rows tr").first.locator("td").count()==11
        assert page.locator("#rows tr").first.locator("td").nth(6).inner_text()=="+4.76%"
        assert page.locator("#rows tr").first.locator("td").nth(3).inner_text()=="—"
        page.locator("#mode").select_option("1")
        assert page.locator("#rows").inner_text()==initial
        page.locator("#mode").select_option("36")
        assert page.locator("#rows").inner_text()==initial
        assert page.locator("#chart svg").count()==1
        assert "3년 미만" in page.locator("#caption").inner_text()
        page.locator("#mode").select_option("custom")
        page.locator("#start").fill("2025-01-01")
        # Only market benchmarks may use a distant prior observation; funds retain the original strict window.
        svg=page.locator("#chart svg")
        assert svg.count()==1
        assert set(svg.locator("polyline[data-series]").evaluate_all("(nodes)=>nodes.map(n=>n.getAttribute('data-series'))"))=={"KOSPI","S&P 500"}
        svg.focus()
        svg.press("ArrowRight")
        svg.press("ArrowLeft")
        tip=page.locator("#chartTooltip")
        assert tip.is_visible()
        assert tip.locator(".tip-date").inner_text()=="2026.12.03"
        assert tip.locator(".tip-row").count()==2
        for row in tip.locator(".tip-row").all():
            assert "2026-11-04 실제값 대체" in row.locator(".tip-name").inner_text()
            assert row.locator(".tip-value").inner_text()=="+5.00%"
        svg.press("ArrowRight")
        assert tip.locator(".tip-date").inner_text()=="2026.12.04"
        for row in tip.locator(".tip-row").all():
            assert "실제값 대체" not in row.locator(".tip-name").inner_text()
            assert row.locator(".tip-value").inner_text()=="+10.00%"
        page.locator("#bench input").nth(0).uncheck()
        page.locator("#bench input").nth(1).uncheck()
        assert page.locator("#chart svg").count()==0
        page.locator("#none").click()
        page.locator("#groups .group").first.locator("input").first.check()
        assert page.locator("#rows tr").count()==2
        page.set_viewport_size({"width":390,"height":844})
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        page.emulate_media(media="print")
        assert page.locator("#groups").is_hidden()
        assert not errors,errors
        browser.close()
        print("Browser checks passed: synthetic fixture, 30 funds + 2 indices, 8 sectors, range, missing history, mobile, print.")
finally:
    server.shutdown()
