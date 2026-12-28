# 1.35: the piece's page cleaned up. The round send-to-Claude button is over every screen and sheet, can be dragged and stays
# there, and isn't in the report's picture; one photo button (draws now, waits for the night when it can't, undoes on a second tap);
# the clock on every piece that waits; labels found among added photos, later when the free AI is used up; the long text folded.
import asyncio, json, base64, io
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); OUT = HERE + "/out/"; os.makedirs(OUT, exist_ok=True)
from PIL import Image, ImageDraw
from playwright.async_api import async_playwright
from fonts import use_fonts
H = {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"}
def pic(bg, fg):
    im = Image.new("RGB", (600, 800), bg); ImageDraw.Draw(im).rectangle((130, 120, 470, 690), fill=fg); f = io.BytesIO(); im.save(f, "JPEG"); return "data:image/jpeg;base64," + base64.b64encode(f.getvalue()).decode()
calls = []; LAB = {"n": [2]}
def ai(route):
    r = route.request
    if "/closet" in r.url:
        m = json.loads(r.post_data or "{}").get("mode"); calls.append(m)
        if m == "label": return route.fulfill(status=200, headers=H, body=json.dumps({"label": {"brand": "Hackett", "size": "M", "fabric": "100% cotton"}}))
        return route.fulfill(status=200, headers=H, body=json.dumps({"items": [{"name": "x", "brand": "Made Up"}], "best": 1, "labels": LAB["n"]}))
    if "/studio" in r.url: calls.append("studio"); return route.fulfill(status=500, headers=H, body='{"error":"no"}')
    return route.fulfill(status=200, headers=H, body='{"ok":true,"version":"1.16.0","jobs":[],"done":[],"items":[]}')
TOP = "(() => { const r = askFab.getBoundingClientRect(), e = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2); return !!e && !!e.closest('#askFab') && r.left >= 0 && r.right <= innerWidth && r.bottom <= innerHeight; })()"
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); page = await (await b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, has_touch=True)).new_page(); errs = []; page.on("pageerror", lambda e: errs.append(str(e)))
        await use_fonts(page); await page.route("http://drape-ai.test/**", ai); await page.goto("http://localhost:8000/")
        P = lambda id, **k: {"id": id, "name": id, "type": "Shirts", "colour": "navy", "photos": 1, "claude": "done", "cutTry": "1:0", "quick": 1, **k}
        closet = [P("Linen shirt", photos=2, studio=1, studioV=3, brand="Mango", model="Slim fit linen", info="A light linen shirt with a button-down collar, cut slim through the body, from the spring collection; sold in six colours and made for warm days.", details=["button-down collar", "chest pocket"], links=[{"title": "Mango", "url": "https://shop.mango.com/x"}]),
                  P("Grey tee", photos=2, studio=1, studioV=3, info="No label seen, so the model isn't sure."), P("Navy polo"), P("Old belt", photos=0)]
        await page.evaluate("(c) => { localStorage.clear(); localStorage.setItem('clothes:studio-auto', '\"off\"'); localStorage.setItem('clothes:ai', JSON.stringify({url:'http://drape-ai.test', code:'x', on:true, health:{version:'1.16.0'}})); localStorage.setItem('clothes:closet', JSON.stringify(c)); }", closet)
        for it in closet:
            for n in range(it["photos"]): await page.evaluate("async ([id, n, u]) => IDB.put(cKey({id}, n), await (await fetch(u)).blob())", [it["id"], n, pic((120, 100, 80), (40, 50, 90)) if n == 0 else pic((246, 245, 243), (40, 50, 90))])
        await page.reload(); await page.wait_for_timeout(600)
        # 1. the round button: one, over every screen, and over a sheet, the photo and the piece's page
        for s in ["hub", "start", "outfits", "saved", "profile", "closet"]:
            await page.evaluate("(s) => { S.screen = s; render(); scrollTo(0, 0); }", s); await page.wait_for_timeout(250); assert await page.evaluate(TOP) and await page.locator("[data-act='ask-report']").count() == 0, s
            await page.screenshot(path=OUT + f"p-{s}.png")
        await page.evaluate("S.citem = 'Linen shirt'; render()"); assert await page.evaluate(TOP); await page.evaluate("S.lightbox = coverN(CLOSET[0]) >= 0 ? cImg(CLOSET[0], 1) : ''; render()"); assert await page.evaluate(TOP); await page.evaluate("S.lightbox = null; render()")
        # 2. a found piece: no "Find it online", the text folded, no Bad photo / label / Send to Claude
        t = await page.inner_text(".pc-acts"); print("2.", t.split("\n")); assert "Studio photo" in t and "Add photos" in t and not any(x in t for x in ("Find it", "label", "Claude", "Bad"))
        assert await page.locator(".about-it a").count() == 0 and (await page.locator(".about-it p").bounding_box())["height"] < 50; await page.screenshot(path=OUT + "p-found.png")
        await page.click('[data-act="closet-about"]'); assert await page.locator(".about-it a").count() == 1 and await page.locator(".about-it li").count() == 2; await page.evaluate("document.querySelector('.pc-acts').scrollIntoView({block:'center'})"); await page.screenshot(path=OUT + "p-more.png")
        await page.evaluate("S.citem = 'Grey tee'; render()"); assert "Find it online" in await page.inner_text(".pc-acts"), "not found yet"
        # 3. the clock: on the one never made; not on one with no photo of his to work from
        clk = "[...document.querySelectorAll('.sv-card')].filter((x) => x.querySelector('.clk')).map((x) => x.dataset.v)"
        assert await page.evaluate(clk) == ["Navy polo"] and "Needs a photo from you" in await page.evaluate("[...document.querySelectorAll('.sv-card')].map((x) => x.textContent).join(' ')")
        # the photo button: the server fails: it waits for the night; tapped again: off the list
        await page.click('[data-act="closet-studio"]'); await page.wait_for_function("!S.studioNow && CLOSET[1].studioRedo", timeout=9000); await page.wait_for_timeout(200)
        print("3.", calls, await page.evaluate(clk), await page.inner_text(".pc-wait")); assert "studio" in calls and set(await page.evaluate(clk)) == {"Grey tee", "Navy polo"} and "New photo pending: made in one of the next nights" in await page.inner_text(".pc-wait") and await page.evaluate("coverN(CLOSET[1])") == 1
        await page.evaluate("document.querySelector('.pc-acts').scrollIntoView({block:'center'})"); await page.screenshot(path=OUT + "p-wait.png")
        await page.click('[data-act="closet-studio"]'); await page.wait_for_timeout(200); assert await page.evaluate(clk) == ["Navy polo"] and not await page.locator(".pc-wait").count()
        n0 = len(calls); await page.evaluate("AI_OUT = Date.now() + 3600e3"); await page.click('[data-act="closet-studio"]'); await page.wait_for_timeout(200); assert calls[n0:] == [] and await page.evaluate("CLOSET[1].studioRedo") is True, "the free AI used up: no call, it waits"
        # 4. labels among the added photos: with the AI out they wait, and aren't drawn from; then only the label is read
        F = "async (us) => { const it = CLOSET.find((x) => x.id === 'Navy polo'); await closetAddPhotos(it, await Promise.all(us.map(async (u) => new File([await (await fetch(u)).blob()], 'p.jpg', {type:'image/jpeg'})))); }"
        us = [pic((200, 200, 200), (40, 50, 90)), pic((250, 250, 250), (230, 230, 220))]
        await page.evaluate(F, us); x = await page.evaluate("CLOSET[2]"); print("4.", x["photos"], x["newPh"], await page.evaluate("ownPhotos(CLOSET[2])")); assert calls[n0:] == [] and x["newPh"] == [1, 2] and await page.evaluate("ownPhotos(CLOSET[2])") == [0]
        await page.evaluate("AI_OUT = 0; quickQueue()"); x = await page.evaluate("CLOSET[2]"); print("  ", calls[n0:], x["labels"], x["brand"], x["fabric"], await page.evaluate("ownPhotos(CLOSET[2])"))
        assert calls[n0:] == ["quick", "label"] and x["labels"] == [2] and x["newPh"] == [] and x["brand"] == "Hackett" and await page.evaluate("ownPhotos(CLOSET[2])") == [0, 1]
        LAB["n"] = []; n0 = len(calls); await page.evaluate(F, us[:1]); x = await page.evaluate("CLOSET[2]"); assert calls[n0:] == ["quick"] and x["brand"] == "Hackett" and x["labels"] == [2] and await page.evaluate("S.cbusy") == "", "no label: nothing made up"
        # 5. dragged to the other side: it stays there, also after opening again; the drag isn't a tap; a tap on a piece's page sends that piece
        await page.evaluate("S.citem = null; window.__taps = 0; askFiles = async () => { window.__taps++; return []; }; render()"); r = await page.locator("#askFab").bounding_box()
        await page.mouse.move(r["x"] + 26, r["y"] + 26); await page.mouse.down(); await page.mouse.move(200, 400, steps=5); await page.mouse.move(80, 300, steps=5); await page.mouse.up(); await page.wait_for_timeout(100)
        a = await page.locator("#askFab").bounding_box(); await page.reload(); await page.wait_for_timeout(500); c = await page.locator("#askFab").bounding_box(); print("5.", a, c); assert a["x"] == 14 and abs(a["y"] + 26 - 300) < 3 and abs(c["y"] - a["y"]) < 1 and c["x"] == 14
        await page.evaluate("window.__taps = 0; askFiles = async () => { window.__taps++; return []; }; S.screen = 'closet'; S.citem = 'Linen shirt'; render()"); await page.click("#askFab"); await page.wait_for_timeout(300)
        assert await page.evaluate("[window.__taps, S.claudeFirst, CLOSET[0].claude, claudePending()[0].id]") == [1, "Linen shirt", "asked", "Linen shirt"] and await page.evaluate("askFab.getAttribute('data-report-ui')") == "1"
        assert not errs, errs; print("OK"); await b.close()
asyncio.run(main())
