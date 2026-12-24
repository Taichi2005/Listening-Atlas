"""Offline discovery UI, profile isolation and accessibility QA. All input is fictional."""
import copy,json,os,tempfile
from pathlib import Path
from playwright.sync_api import sync_playwright
from make_demo import fixture,render
from qa_ui import dataset,replace_dataset,layout_ok,setup_page,EDGE

def main():
    with tempfile.TemporaryDirectory(prefix="atlas-discovery-anon-") as td:
        root=Path(td)
        fixture(root)
        html=render(root,profile="DEMO / synthetic only",spotify_app={"registered":None})
        report=root/"report.html"
        report.write_text(html,"utf-8")
        data=dataset(html)
        assert len(data["discoveryScope"])==32
        model=data["discovery"];modes={x["id"]:x for x in model["modes"]}
        byid={c["id"]:c for c in model["candidates"]+model["rediscover"]}
        assert model["schema"]==1 and model["summary"]["available"]
        for k in ("new","recent","explore","saved","memory","variant","unknown"):
            assert modes[k]["order"],k
        assert not modes["limited"]["order"]
        assert model["summary"]["strictNamed"]==len(modes["new"]["order"])
        assert data["discoveryEvaluation"]["available"] or data["discoveryEvaluation"]["reason"]
        chosen=modes["new"]["order"][0]
        other=render(root,profile="DEMO / second profile",spotify_app={"registered":False})
        d2=dataset(other);assert data["discoveryScope"]!=d2["discoveryScope"]
        second=root/"second.html";second.write_text(other,"utf-8")
        # Explicit same-profile refresh can retain a random local namespace.
        retained=dataset(render(root,profile="DEMO / same profile",spotify_app={"registered":True},discovery_scope=data["discoveryScope"]))
        assert retained["discoveryScope"]==data["discoveryScope"] and retained["discovery"]==model
        with sync_playwright() as pw:
            browser=pw.chromium.launch(executable_path=str(EDGE),headless=True,args=["--disable-background-networking","--disable-sync","--no-first-run"])
            for w in (2048,1320,850,635,375):
                ctx=browser.new_context(offline=True,viewport={"width":w,"height":900})
                pg,err,net=setup_page(ctx,report)
                for theme in ("dark","light"):
                    pg.select_option("#theme",theme)
                    pg.locator('[data-page="discovery"]').click()
                    layout_ok(pg)
                    for key in ("new","recent","explore","saved","memory","variant","unknown","limited","collection"):
                        pg.locator('[data-disco-mode="'+key+'"]').click()
                        layout_ok(pg)
                        assert pg.locator('[data-disco-mode="'+key+'"]').get_attribute("aria-pressed")=="true"
                        expected=modes.get(key,{}).get("order",[])[:12]
                        cards=pg.locator(".disco-card")
                        assert cards.count()==len(expected),(w,theme,key,cards.count(),len(expected))
                        for card,ident in zip(cards.all(),expected):
                            assert card.get_attribute("data-disco-card")==ident
                            assert card.locator(".disco-track").get_attribute("href")=="spotify:track:"+ident
                            assert card.locator(".alt-link").get_attribute("href")=="https://open.spotify.com/track/"+ident
                            assert card.locator(".alt-link").inner_text()=="Web"
                        if expected:
                            card=cards.first
                            assert card.locator(".disco-reasons").is_visible()
                            assert card.locator(".disco-score").count()==1
                            card.locator("[data-disco-detail]").focus();card.locator("[data-disco-detail]").press("Enter")
                            assert pg.locator("dialog[open] .disco-modal-panel:last-child .disco-facts").is_visible(),(w,theme,key,err)
                            pg.locator(".disco-score-breakdown summary").click()
                            assert pg.locator(".disco-score-breakdown[open] dl").is_visible()
                            layout_ok(pg)
                            pg.keyboard.press("Escape")
                            assert pg.locator("dialog[open]").count()==0
                    pg.locator('[data-disco-mode="new"]').click()
                    pg.locator('#disco-q').fill(byid[chosen]["title"][:24])
                    assert pg.locator('[data-disco-card="'+chosen+'"]').count()==1
                    layout_ok(pg)
                    pg.locator('[data-disco-clear]').click()
                    pg.select_option("#disco-sort","title");layout_ok(pg)
                    pg.select_option("#disco-sort","frequency");layout_ok(pg)
                    assert byid[pg.locator(".disco-card").first.get_attribute("data-disco-card")]["evidence"]["recEvents"]==max(byid[k]["evidence"]["recEvents"] for k in modes["new"]["order"])
                    pg.select_option("#disco-sort","recommended")
                    if len(modes["new"]["order"])>12:
                        pg.locator('[data-disco-step="1"]').click()
                        assert pg.locator(".disco-card").first.get_attribute("data-disco-card")==modes["new"]["order"][12]
                        pg.locator('[data-disco-step="-1"]').click()
                    pg.locator(".disco-ledger").first.locator("summary").click()
                    assert pg.locator(".disco-ledger[open]").count()==1
                    layout_ok(pg)
                    pg.locator(".disco-eval summary").click();layout_ok(pg)
                    assert pg.locator(".disco-eval[open]").count()==1
                comparisons=pg.evaluate("""()=>[[0,1],[1,1],[2,1]].map(([a,b])=>discoEvaluationSummary({available:true,samples:5,results:[{model:a+' / 5',baseline:b+' / 5'},{model:a+' / 10',baseline:b+' / 10'}]}))""")
                assert "下回る" in comparisons[0] and "同数" in comparisons[1] and "上回る" in comparisons[2]
                assert not err and not net,(w,err,net)
                ctx.close()
            # Keep one context and one file origin across refresh, mode changes,
            # two distinct profile scopes, and a simulated same-path replacement.
            ctx=browser.new_context(offline=True,viewport={"width":1320,"height":900})
            pg,err,net=setup_page(ctx,report)
            pg.locator('[data-page="discovery"]').click()
            sel=lambda v:f'[data-disco-mark="{v}"][data-track="{chosen}"]'
            other_id=modes["new"]["order"][1]
            sibling,err2,net2=setup_page(ctx,report)
            sibling.locator('[data-page="discovery"]').click()
            pg.locator(sel("interest")).click()
            assert pg.locator(sel("interest")).get_attribute("aria-pressed")=="true"
            sibmark=f'[data-disco-mark="hold"][data-track="{other_id}"]'
            sibling.locator(sibmark).click()
            pg.wait_for_function("([scope,a,b])=>{const d=JSON.parse(localStorage.getItem('atlas-discovery-v1:'+scope)||'{}');return d[a]==='interest'&&d[b]==='hold'}",arg=[data["discoveryScope"],chosen,other_id])
            sibling.locator(sibmark).click()
            pg.wait_for_function("([scope,b])=>!Object.hasOwn(JSON.parse(localStorage.getItem('atlas-discovery-v1:'+scope)||'{}'),b)",arg=[data["discoveryScope"],other_id])
            assert not err2 and not net2
            sibling.close()
            pg.locator('[data-page="technical"]').click()
            pg.locator('[data-page="discovery"]').click()
            assert pg.locator(sel("interest")).get_attribute("aria-pressed")=="true"
            pg.reload();pg.locator('[data-page="discovery"]').click()
            assert pg.locator(sel("interest")).get_attribute("aria-pressed")=="true"
            pg.locator('[data-disco-mode="collection"]').click()
            assert pg.locator(".disco-card").count()==1
            pg.locator(sel("hold")).click()
            assert pg.locator(sel("hold")).get_attribute("aria-pressed")=="true"
            pg.locator(sel("excluded")).click()
            assert pg.locator(sel("excluded")).get_attribute("aria-pressed")=="true"
            pg.locator('[data-disco-mode="new"]').click()
            assert pg.locator(sel("excluded")).count()==0
            pg.select_option("#disco-status","excluded")
            assert pg.locator(sel("excluded")).count()==1
            pg.goto(second.as_uri());pg.locator('[data-page="discovery"]').click()
            assert pg.locator(sel("excluded")).get_attribute("aria-pressed")=="false"
            pg.locator('[data-disco-mode="collection"]').click()
            assert pg.locator(".disco-card").count()==0
            report.write_text(replace_dataset(html,{**data,"discoveryScope":d2["discoveryScope"]}),"utf-8")
            pg.goto(report.as_uri());pg.locator('[data-page="discovery"]').click()
            assert pg.locator(sel("excluded")).get_attribute("aria-pressed")=="false"
            report.write_text(html,"utf-8")
            pg.reload();pg.locator('[data-page="discovery"]').click()
            pg.select_option("#disco-status","excluded")
            assert pg.locator(sel("excluded")).get_attribute("aria-pressed")=="true"
            pg.locator(sel("excluded")).click()
            assert pg.locator(".disco-card").count()==0
            pg.locator('[data-disco-mode="collection"]').click()
            assert pg.locator(".disco-card").count()==0
            assert not err and not net,(err,net)
            ctx.close()
            # Storage blocked or report absent. No global fallback or external activity.
            ctx=browser.new_context(offline=True,viewport={"width":375,"height":850})
            ctx.add_init_script("Storage.prototype.setItem=function(){throw new Error('denied by mock')}")
            pg,err,net=setup_page(ctx,report);pg.locator('[data-page="discovery"]').click()
            pg.locator(sel("interest")).click()
            assert pg.locator(sel("interest")).get_attribute("aria-pressed")=="true"
            assert "保存不可" in pg.locator(".disco-storage").inner_text()
            assert not err and not net
            ctx.close()
            # Empty/oversized data and hostile labels are rendered as inert text.
            bad=copy.deepcopy(data)
            bad["discovery"]["summary"]["available"]=False
            bad["discovery"]["modes"]=[{**m,"order":[]} for m in bad["discovery"]["modes"]]
            bad["discovery"]["candidates"]=[];bad["discovery"]["rediscover"]=[]
            bad["discovery"]["warnings"]=["安全上限の合成検証"]
            empty=root/"empty.html";empty.write_text(replace_dataset(html,bad),"utf-8")
            stats=copy.deepcopy(data)
            first=next(r for r in stats["discovery"]["candidates"] if r["id"]==chosen)
            second_row=next(r for r in stats["discovery"]["candidates"] if r["id"]==modes["new"]["order"][1])
            first["evidence"].update(artistKnown=True,artistStatsAvailable=False,artistRecent90=0)
            second_row["evidence"].update(artistKnown=True,artistStatsAvailable=True,artistRecent90=0)
            statsfile=root/"stats.html";statsfile.write_text(replace_dataset(html,stats),"utf-8")
            attack=copy.deepcopy(data)
            target=next(r for r in attack["discovery"]["candidates"] if r["id"]==chosen)
            target["title"]='<img src="https://example.invalid/x" onerror="window.__escaped=false">Synthetic'
            target["artist"]='<script>window.__escaped=false</script>'
            target["reasons"]=['<img src="https://example.invalid/y"> inert']
            attack["discovery"]["candidates"].append({**target,"id":"javascript:alert(1)"})
            attack["discovery"]["modes"][0]["order"].append("javascript:alert(1)")
            hostile=root/"hostile.html";hostile.write_text(replace_dataset(html,attack),"utf-8")
            ctx=browser.new_context(offline=True,viewport={"width":375,"height":850})
            pg,err,net=setup_page(ctx,empty);pg.locator('[data-page="discovery"]').click()
            assert pg.locator(".disco-card").count()==0 and "安全上限" in pg.locator("#content").inner_text();layout_ok(pg)
            pg.goto(statsfile.as_uri());pg.locator('[data-page="discovery"]').click()
            assert "未観測" in pg.locator('[data-disco-card="'+chosen+'"] .disco-mini').inner_text()
            assert "0 件" in pg.locator('[data-disco-card="'+modes["new"]["order"][1]+'"] .disco-mini').inner_text()
            pg.goto(hostile.as_uri());pg.locator('[data-page="discovery"]').click()
            assert '<img' in pg.locator('[data-disco-card="'+chosen+'"] h3').inner_text()
            assert pg.locator(".disco-card img, .disco-card script").count()==0
            assert pg.locator('.disco-card a[href^="javascript:"]').count()==0
            layout_ok(pg);assert not err and not net,(err,net)
            ctx.close();browser.close()
    print("PASS: discovery 5 widths x 2 themes, 9 modes, reasons/scores/URI-only links, filter/sort/pager, details/evaluation, local marks and reload, two scopes/same-path isolation, blocked storage, empty/over-limit/hostile rows. No external navigation or audio.")

if __name__=="__main__":main()
