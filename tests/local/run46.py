# 1.31 What's still to fill in: every piece that misses something is listed with why, what was filled in is logged by day with
# what was left when the free AI ran out, and the next time it goes on from there.
import asyncio, json, base64
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); IMG = HERE + "/img/"; OUT = HERE + "/out/"; os.makedirs(OUT, exist_ok=True)
from playwright.async_api import async_playwright
from fonts import use_fonts
H = {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"}
N = {"studio": 0, "limit": 1}
JPG = open(IMG + "prod/navy-linen.jpg", "rb").read()
def ai(route):
    r = route.request
    if "/studio-check" in r.url: return route.fulfill(status=200, headers=H, body='{"ok":true,"problems":[]}')
    if "/cutout" in r.url: return route.fulfill(status=200, headers={**H, "Content-Type": "image/jpeg"}, body=JPG)
    if "/studio" in r.url:
        N["studio"] += 1
        if N["studio"] > N["limit"]: return route.fulfill(status=429, headers=H, body='{"error":"Today\'s free AI allowance is used up."}')
        return route.fulfill(status=200, headers=H, body=json.dumps({"image": base64.b64encode(JPG).decode(), "type": "image/jpeg"}))
    if "/inbox" in r.url: return route.fulfill(status=200, headers=H, body='{"updates":[]}')
    return route.fulfill(status=200, headers=H, body=json.dumps({"ok": True, "version": "1.14.0"}))
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); ctx = await b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2); page = await ctx.new_page()
        errs = []; page.on("pageerror", lambda e: errs.append(str(e)))
        await use_fonts(page); await page.route("http://drape-ai.test/**", ai); await page.goto("http://localhost:8000/")
        P = lambda id, name, **k: {"id": id, "name": name, "type": "Trousers", "colour": "navy", "photos": 1, "claude": "done", "cutTry": "1:0", **k}
        closet = [P("a", "Navy linen trousers"), P("b", "Black cords"), P("c", "Stone chinos"), P("n", "New jeans", claude=""), P("s", "Stuck shorts", studioBad=2, studioAt=0), P("z", "No photo trousers", photos=0), P("f", "Finished", studio=0, studioV=3)]
        await page.evaluate("""(c) => { localStorage.clear(); localStorage.setItem('clothes:ai', JSON.stringify({url:'http://drape-ai.test', code:'x', on:true, health:{version:'1.14.0'}})); localStorage.setItem('clothes:studio-auto', '"off"'); c[4].studioAt = Date.now(); localStorage.setItem('clothes:closet', JSON.stringify(c)); }""", closet)
        await page.reload(); await page.wait_for_timeout(300)
        await page.evaluate("async (u) => { const b = await (await fetch(u)).blob(); for (const it of CLOSET) if (it.photos) await IDB.put(cKey(it, 0), b); }", "data:image/jpeg;base64," + base64.b64encode(JPG).decode())
        L = "fillList().map((x) => x.it.id + ': ' + x.why)"
        l = await page.evaluate(L); print("1.", l); assert [x[0] for x in l] == ["a", "b", "c", "n", "s", "z"]
        assert "next in line" in l[0] and "waiting for Claude" in l[3] and "laid flat" in l[4] and "add one" in l[5]
        # the day's AI runs out after one drawing: the rest carry over, and only one failed call is spent
        await page.evaluate("runsOff = async () => false; localStorage.setItem('clothes:studio-auto', '\"on\"')"); await page.evaluate("studioQueue()"); await page.wait_for_timeout(500)
        f = await page.evaluate("FILL[0]"); l = await page.evaluate(L); print("2.", f, l, N)
        wait = await page.evaluate("(AI_OUT - Date.now()) / 60000"); assert 0 < wait <= 60, 'tried again within the hour, not at the next midnight'
        assert [x["name"] for x in f["done"]] == ["Navy linen trousers"] and f["left"] == 5 and f["out"] and N["studio"] == 2 and "when the free AI is back" in l[0]
        await page.evaluate("ACTIONS.closet()"); await page.wait_for_timeout(400); rep = await page.evaluate("askSnapshot()"); assert "STILL TO FILL IN: 5" in rep and "Black cords" in rep and "Navy linen trousers" in rep
        c = await page.locator(".c-care h2").all_inner_texts(); after = await page.evaluate("[...document.querySelector('.cl-cols').parentElement.children].slice([...document.querySelector('.cl-cols').parentElement.children].indexOf(document.querySelector('.cl-cols')) + 1).map((x) => x.className)"); print("3. below the photos:", c, after); assert c == ["Backup"] and after == ["c-care"], "1.35.4: only the backup below the photos"
        # the next day: on from there
        N["limit"] = 99
        await page.evaluate("localStorage.removeItem('clothes:ai-out'); AI_OUT = 0; save('studio-day', {}); FILL[0].d = '2020-01-01'; save('fill', FILL)"); await page.evaluate("studioQueue()"); await page.wait_for_timeout(700)
        f = await page.evaluate("FILL"); l = await page.evaluate(L); print("4.", f[0], l); assert [x["name"] for x in f[0]["done"]] == ["Black cords", "Stone chinos"] and [x[0] for x in l] == ["n", "s", "z"] and len(f) == 2
        # stuck: tried again after a week
        assert not await page.evaluate("studioWanted(CLOSET[4])"); assert await page.evaluate("studioWanted(Object.assign({}, CLOSET[4], {studioAt:Date.now() - 8 * 864e5}))")
        assert "STILL TO FILL IN: 3" in await page.evaluate("askSnapshot()")
        assert not errs, errs; await b.close(); print("OK")
asyncio.run(main())
