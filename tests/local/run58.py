# 1.41: pieces with a nice photo come first: in the closet (and each of its tabs) and in the rows of Edit the look.
import asyncio, base64, os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); IMG = HERE + "/img/prod/"; OUT = HERE + "/out/"; os.makedirs(OUT, exist_ok=True)
from playwright.async_api import async_playwright
from fonts import use_fonts
def b64(p): return "data:image/jpeg;base64," + base64.b64encode(open(p, "rb").read()).decode()
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); page = await (await b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2)).new_page(); errs = []; page.on("pageerror", lambda e: errs.append(str(e)))
        await use_fonts(page); await page.goto("http://localhost:8000/")
        # the closet's own order is worst first; kinds: no photo, a cut-out, marked for a new photo, an unchecked old studio photo, one he picked, studio, shop
        P = lambda id, name, ph, type="T-shirts", **k: ({"id": id, "name": name, "type": type, "photos": 1, "cutTry": "1:0", "quick": 1, "claude": "done", "studioOff": True, **k}, ph)
        ST = {"studio": 0, "studioV": 3}
        C = [P("none", "Bare tee", "grey-tee.jpg"), P("cut", "Cut-out tee", "pink-tee.jpg", cut=1), P("redo", "Marked tee", "navy-tee.jpg", studioRedo=True, **ST), P("old", "Old studio tee", "white-tee.jpg", studio=0, studioV=2),
             P("mine", "Own photo tee", "grey-tee.jpg", cover=0, coverMine=True), P("studio", "Studio tee", "navy-tee.jpg", **ST), P("shop", "Shop tee", "pink-tee.jpg", web=[0], pack=[0], webSrc=["https://x.test/a.jpg"]),
             P("cutshirt", "Cut-out shirt", "navy-linen.jpg", "Shirts", cut=1), P("shirt", "Studio shirt", "navy-shirt.jpg", "Shirts", **ST),
             P("chinos", "Stone chinos", "stone-chinos.jpg", "Trousers", **ST), P("shoes", "White sneakers", "nb530.jpg", "Shoes", **ST)]
        await page.evaluate("(c) => { localStorage.clear(); localStorage.setItem('clothes:studio-auto', '\"off\"'); localStorage.setItem('clothes:closet', JSON.stringify(c)); }", [c for c, _ in C])
        for c, ph in C: await page.evaluate("async ([id, u, cut]) => { const b = await (await fetch(u)).blob(); await IDB.put(cKey({id}, 0), b); if (cut) await IDB.put(cKey({id}, 'cut'), b); }", [c["id"], b64(IMG + ph), c.get("cut", 0)])
        await page.reload(); await page.wait_for_timeout(600)
        rank = await page.evaluate("Object.fromEntries(CLOSET.map((x) => [x.id, photoRank(x)]))"); print("0.", rank)
        assert rank == {"none": 0, "cut": 1, "redo": 1, "old": 2, "mine": 2, "studio": 3, "shop": 3, "cutshirt": 1, "shirt": 3, "chinos": 3, "shoes": 3}
        # 1. the closet, whole and by tab: never a better photo after a worse one, nothing lost
        await page.evaluate("openScreen('closet')"); await page.wait_for_timeout(900)
        order = lambda: page.evaluate("[...document.querySelectorAll('.cl-cols [data-act=\"closet-open\"]')].map((b) => b.dataset.v)")
        o = await order(); print("1.", o); r = [rank[i] for i in o]; assert len(set(o)) == len(C) and r == sorted(r, reverse=True); await page.screenshot(path=OUT + "v141-closet.png", full_page=True)
        await page.click('.c-tab[data-v="Tops"]'); await page.wait_for_timeout(300); o = await order(); print("  ", o); r = [rank[i] for i in o]; assert r == sorted(r, reverse=True) and o[-1] == "none"
        assert await page.evaluate("CLOSET.map((x) => x.id).join()") == ",".join(c["id"] for c, _ in C), "the closet itself keeps its order"
        # 2. Edit the look: what the look came with, then the nicest; a tap doesn't move the row
        await page.evaluate("TODAY = {d:dayKey(), looks:[{ids:['cut','chinos','shoes'], title:'x', why:''}], k:0}; save('today', TODAY); S.screen = 'hub'; render()"); await page.wait_for_timeout(400); await page.click('[data-act="td-edit"]'); await page.wait_for_timeout(300)
        rows = lambda: page.evaluate("[...document.querySelectorAll('.te-row')].map((r) => [...r.querySelectorAll('.te-pc')].map((b) => b.dataset.v))")
        w = await rows(); print("2.", w); assert ["shirt", "cutshirt"] in w and ["cut", "studio", "shop", "old", "mine", "redo"] in w
        await page.screenshot(path=OUT + "v141-edit.png"); await page.click('.te-pc[data-v="shop"]'); await page.wait_for_timeout(200); assert await rows() == w and "shop" in await page.evaluate("S.tdEdit.ids")
        assert not errs, errs; print("OK"); await b.close()
asyncio.run(main())
