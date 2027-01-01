# 1.40: Edit on the Looks screen: a suggested look and one you kept; one shown in both places changes in both; the vote goes with it;
# today's look isn't touched; Cancel and no change leave things as they were.
import asyncio, base64, os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); IMG = HERE + "/img/prod/"; OUT = HERE + "/out/"; os.makedirs(OUT, exist_ok=True)
from playwright.async_api import async_playwright
from fonts import use_fonts
def b64(p): return "data:image/jpeg;base64," + base64.b64encode(open(p, "rb").read()).decode()
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); page = await (await b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2)).new_page(); errs = []; page.on("pageerror", lambda e: errs.append(str(e)))
        await use_fonts(page); await page.goto("http://localhost:8000/")
        C = [("shirt", "Navy oxford shirt", "Shirts", "navy", "navy-shirt"), ("tee", "Grey tee", "T-shirts", "grey", "grey-tee"), ("pink", "Pink tee", "T-shirts", "pink", "pink-tee"), ("chinos", "Stone chinos", "Trousers", "stone", "stone-chinos"), ("cords", "Olive cords", "Trousers", "olive", "olive-cords"), ("shoes", "White sneakers", "Shoes", "white", "nb530")]
        await page.evaluate("(c) => { localStorage.clear(); localStorage.setItem('clothes:studio-auto', '\"off\"'); localStorage.setItem('clothes:closet', JSON.stringify(c)); }", [{"id": i, "name": n, "type": t, "colour": c, "photos": 1, "studio": 0, "studioV": 3, "cutTry": "1:0", "quick": 1, "claude": "done"} for i, n, t, c, _ in C])
        for i, *_, ph in C: await page.evaluate("async ([id, u]) => IDB.put(cKey({id}, 0), await (await fetch(u)).blob())", [i, b64(IMG + ph + ".jpg")])
        await page.reload(); await page.wait_for_timeout(600)
        await page.evaluate("TODAY = {d:dayKey(), looks:[{ids:['tee','chinos','shoes'], title:'Today', why:''}], k:0}; save('today', TODAY)")
        await page.click('.idx [data-act="outfits"]'); await page.wait_for_function("S.looks && S.looks.state === 'done'")
        await page.evaluate("S.looks.list = [{ids:['tee','chinos','shoes'], title:'One', why:'w'}, {ids:['pink','cords','shoes'], title:'Two', why:'w'}]; render()"); await page.wait_for_timeout(300)
        lst = lambda: page.evaluate("S.looks.list.map((l) => l.ids.join())"); kept = lambda: page.evaluate("load('outfits', null).saved.map((l) => l.ids.join())"); votes = lambda: page.evaluate("OUTFITS.votes.map((v) => [v.key, v.v])")
        edit = lambda n, box=".looks": page.locator(box + ' [data-act="lk-edit"]').nth(n).click(); pick = lambda id: page.click(f'.te-pc[data-v="{id}"]')
        await page.screenshot(path=OUT + "e-looks.png")
        # 1. a suggested look: the shirt goes over the tee; not kept by that, and today's look stays
        await edit(0); await pick("shirt"); await page.wait_for_timeout(200); await page.screenshot(path=OUT + "e-sheet.png"); await page.click('[data-act="te-save"]'); await page.wait_for_timeout(300)
        assert await lst() == ["shirt,tee,chinos,shoes", "pink,cords,shoes"] and await page.locator(".td-edit").count() == 0 and not await votes() and "open over the grey tee" in await page.inner_text(".looks .look-why >> nth=0")
        assert await page.evaluate("TODAY.looks[0].ids.join()") == "tee,chinos,shoes"
        # 2. loved, so it's shown twice: a change shows in both, and the vote goes with it
        await page.click('[data-act="lk-love"][data-v="0"]'); await page.wait_for_timeout(200); await edit(0, ".lk-saved"); await pick("cords"); await page.click('[data-act="te-save"]'); await page.wait_for_timeout(300)
        assert (await lst())[0] == "shirt,tee,cords,shoes" and await kept() == ["shirt,tee,cords,shoes"] and await votes() == [["cords+shirt+shoes+tee", 1]], [await lst(), await kept(), await votes()]
        assert await page.get_attribute('[data-act="lk-love"][data-v="0"]', "aria-pressed") == "true"
        await page.locator(".lk-saved").scroll_into_view_if_needed(); await page.wait_for_timeout(900); await page.screenshot(path=OUT + "e-kept.png", full_page=True)
        # 3. Cancel, and Done with nothing changed; shoes are still a must
        await edit(1); await pick("shirt"); await page.click('[data-act="te-close"]'); await edit(1); await page.click('[data-act="te-save"]'); await page.wait_for_timeout(200); l = await page.evaluate("S.looks.list[1]"); assert l["ids"] == ["pink", "cords", "shoes"] and l["title"] == "Two"
        await edit(1); await pick("shoes"); assert await page.is_disabled('[data-act="te-save"]'); await page.click('[data-act="te-close"]')
        # 4. changed into the same look as another: shown once. Kept after a reload, and edited with no suggestions there
        await edit(1); await pick("tee"); await pick("shirt"); await page.click('[data-act="te-save"]'); await page.wait_for_timeout(200); assert await lst() == ["shirt,tee,cords,shoes"]
        await page.reload(); await page.wait_for_timeout(500); await page.click('.idx [data-act="outfits"]'); await page.wait_for_function("S.looks && S.looks.state === 'done'"); await edit(0, ".lk-saved"); await pick("pink"); await page.click('[data-act="te-save"]'); await page.wait_for_timeout(200)
        assert await kept() == ["shirt,pink,cords,shoes"]
        # Home's own Edit still works
        await page.evaluate("ACTIONS.hub()"); await page.wait_for_timeout(300); await page.click('[data-act="td-edit"]'); await pick("shirt"); await page.click('[data-act="te-save"]'); await page.wait_for_timeout(200); assert await page.evaluate("todayLook().ids.join()") == "shirt,tee,chinos,shoes" and await kept() == ["shirt,pink,cords,shoes"]
        assert not errs, errs; print("OK"); await b.close()
asyncio.run(main())
