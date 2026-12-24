"""Offline browser QA using generated fictional exports only. Never follows a music link."""
from pathlib import Path
import json, os, tempfile
from playwright.sync_api import sync_playwright
from make_demo import fixture, render

EDGE=Path(os.environ.get("ProgramFiles(x86)",r"C:\Program Files (x86)"))/"Microsoft/Edge/Application/msedge.exe"
ID="DEMO"+"0"*18

def dataset(html):
    return json.loads(html.split('<script id="dataset" type="application/json">',1)[1].split('</script>',1)[0])

def replace_dataset(html,data):
    payload=json.dumps(data,ensure_ascii=False,separators=(",",":"),allow_nan=False)
    payload=payload.replace("&",r"\u0026").replace("<",r"\u003c").replace(">",r"\u003e")
    return html[:html.index('<script id="dataset" type="application/json">')]+ '<script id="dataset" type="application/json">'+payload+'</script>'+html.split('<script id="dataset" type="application/json">',1)[1].split('</script>',1)[1]

def setup_page(ctx,file):
    pg=ctx.new_page();errors=[];external=[]
    pg.on("pageerror",lambda e:errors.append(str(e)))
    pg.on("request",lambda r:external.append(r.url) if not r.url.startswith(("file:","data:","about:")) else None)
    pg.goto(file.as_uri())
    return pg,errors,external

def layout_ok(pg):
    assert pg.evaluate("document.documentElement.scrollWidth <= innerWidth + 1"),pg.evaluate("({width:innerWidth,scroll:document.documentElement.scrollWidth})")

def link_attrs(pg,ids):
    # Parse the constructed anchors in an inert document. No clicking or navigation.
    return pg.evaluate("""ids=>ids.map(id=>{const doc=new DOMParser().parseFromString(spotifyLink(id,'Demo title','Demo artist','Demo title'),'text/html');return [...doc.querySelectorAll('a')].map(a=>({href:a.getAttribute('href'),target:a.getAttribute('target'),rel:a.getAttribute('rel')}))})""",ids)

def main():
    assert EDGE.is_file(),"Microsoft Edge not installed"
    with tempfile.TemporaryDirectory(prefix="atlas-ui-fiction-") as td:
        root=Path(td); count=fixture(root)
        reports={}
        for mode,installed in (("registered",True),("unregistered",False),("unknown",None)):
            p=root/(mode+".html");p.write_text(render(root,profile="DEMO / synthetic only",spotify_app={"registered":installed,"extra":"PRIVATE-PROBE-VALUE"}),"utf-8")
            d=dataset(p.read_text("utf-8"));assert d["listen"]["quality"]["raw"]==count and d["spotifyApp"]=={"registered":installed,"status":mode} and "PRIVATE-PROBE-VALUE" not in p.read_text("utf-8")
            reports[mode]=p
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=str(EDGE),headless=True,args=["--disable-background-networking","--disable-sync","--no-first-run"])
            # Actual browser URI output: three mock association outcomes and explicit modes.
            for mode,file in reports.items():
                ctx=browser.new_context(offline=True,viewport={"width":1280,"height":1000})
                pg,err,net=setup_page(ctx,file)
                assert pg.locator("#link-mode").input_value()=="auto"
                actual=link_attrs(pg,[ID,ID+"\n",ID[:-1],ID+"x","javascript:alert(1)","spotify:track:"+ID,"../../",None])
                assert actual[0][0]["href"]==("spotify:track:" if mode=="registered" else "https://open.spotify.com/track/")+ID
                assert set(x["href"] for x in actual[0])=={"spotify:track:"+ID,"https://open.spotify.com/track/"+ID}
                assert all(len(x)==1 and x[0]["href"]=="https://open.spotify.com/search/Demo%20title%20Demo%20artist" for x in actual[1:])
                pg.select_option("#link-mode","app")
                assert link_attrs(pg,[ID])[0][0]["href"]=="spotify:track:"+ID
                pg.reload();assert pg.locator("#link-mode").input_value()=="app"
                pg.select_option("#link-mode","web")
                assert link_attrs(pg,[ID])[0][0]["href"]=="https://open.spotify.com/track/"+ID
                pg.select_option("#link-mode","auto")
                assert not err and not net,(err,net)
                ctx.close()
            # Responsive chart views, every group, grain and day-window; preserve underlying data.
            for w in (1320,850,635,375):
                ctx=browser.new_context(offline=True,viewport={"width":w,"height":900})
                pg,err,net=setup_page(ctx,reports["unknown"])
                for theme in ("dark","light"):
                    pg.select_option("#theme",theme)
                    for tab in ("home","ranking","taste","recommendations","technical","guide"):
                        pg.locator('[data-page="'+tab+'"]').click();layout_ok(pg)
                    pg.locator('[data-page="technical"]').click()
                    pg.locator('[data-tech-group="音質"]').click()
                    for grain in ("day","week","month"):
                        pg.select_option("#tech-grain",grain)
                        c=pg.locator('[data-chart-id="bitrate_'+grain+'"]')
                        assert c.count()==1 and c.locator(".chart-svg").count()==1
                        assert c.locator(".chart-legend").count()==1
                        for window in ("30","90","180","all"):
                            pg.select_option("#tech-window",window);layout_ok(pg)
                        opts=c.locator("[data-chart-select] option")
                        first=opts.first.get_attribute("value")
                        c.locator("[data-chart-select]").select_option(first)
                        assert c.locator("[data-chart-pick][aria-pressed=true]").count()==1
                        assert c.locator("[data-chart-detail] table").count()==1
                        mark=c.locator('[data-chart-pick][data-point-index="'+first+'"]')
                        mark.focus();mark.press("Enter")
                        assert mark.get_attribute("aria-pressed")=="true"
                        c.locator("details.chart-table summary").click()
                        assert c.locator("details.chart-table[open] table").count()==1
                        c.locator("details.chart-table summary").click()
                        c.locator("[data-chart-section]").click()
                        assert pg.locator("#sectionChoice").count()==1
                        assert pg.locator("#tech-ledger table").count()>=1
                    for group in ("回線別の設定","接続と出力","運用品質"):
                        pg.locator('[data-tech-group="'+group+'"]').click();layout_ok(pg)
                        for c in pg.locator(".tech-chart").all():
                            assert c.locator("[data-chart-detail] table").count()==1
                            assert c.locator(".chart-source").inner_text()
                    assert not err and not net,(w,theme,err,net)
                ctx.close()
            # Synthetic UI-only extreme series and empty dashboard; chart rendering must not
            # turn missing data into 0, create nonfinite SVG coordinates, or leak private values.
            base=reports["unknown"].read_text("utf-8");d=dataset(base)
            c={"id":"mock_line","group":"音質","title":"Mock extremes","note":"Anonymous","kind":"line","grain":"week","unit":"GB","denominator":"Synthetic n","range":{"first":"2024-01-01","last":"2024-02-01"},"labels":["2024-01-01","2024-01-08","2024-01-15","2024-01-22","2024-01-29"],"totals":[0,1,1,1,1],"series":[{"label":"Synthetic","values":[None,0,1e-9,1.79e308,5]}],"section":""}
            d["technical"]["dashboard"]={"range":c["range"],"insights":[],"charts":[c]}
            extreme=root/"extreme.html";extreme.write_text(replace_dataset(base,d),"utf-8")
            ctx=browser.new_context(offline=True,viewport={"width":375,"height":850})
            pg,err,net=setup_page(ctx,extreme);pg.locator('[data-page="technical"]').click();layout_ok(pg)
            chart=pg.locator('[data-chart-id="mock_line"]');assert chart.count()==1
            assert "Infinity" not in chart.locator("svg").inner_html() and "NaN" not in chart.locator("svg").inner_html()
            chart.locator("[data-chart-select]").select_option("0")
            assert "観測なし" in chart.locator("[data-chart-detail]").inner_text()
            chart.locator("[data-chart-select]").select_option("1")
            assert "0 GB" in chart.locator("[data-chart-detail]").inner_text()
            chart.locator("[data-chart-select]").select_option("2")
            assert "e-9 GB" in chart.locator("[data-chart-detail]").inner_text()
            assert not err and not net,(err,net)
            ctx.close()
            d["technical"]["dashboard"]={"range":{"first":None,"last":None},"insights":[],"charts":[]}
            p=root/"empty.html";p.write_text(replace_dataset(base,d),"utf-8")
            ctx=browser.new_context(offline=True,viewport={"width":375,"height":850})
            pg,err,net=setup_page(ctx,p);pg.locator('[data-page="technical"]').click()
            assert pg.locator(".tech-chart").count()==0 and not err and not net;layout_ok(pg)
            ctx.close();browser.close()
    print("PASS: offline three association states, strict IDs/search, persisted preference, 4 widths × 2 themes, all tabs/groups/grains/windows/details/tables, null/0/outliers. No link navigation or external requests.")

if __name__=="__main__":main()

