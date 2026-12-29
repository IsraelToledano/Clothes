# 1.34: the night run, end to end with the real worker's code (made-up AI): the app leaves the marked pieces and the ones
# without a photo with the server; the night makes them one at a time, marked first; opening the app takes them in; the clock
# goes; a bad drawing is tried three nights; the free AI used up stops it; undoing a mark takes the piece back.
import asyncio, json, base64, io, subprocess, urllib.request
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); OUT = HERE + "/out/"; os.makedirs(OUT, exist_ok=True)
from PIL import Image, ImageDraw
from playwright.async_api import async_playwright
from fonts import use_fonts
def jpg(im): f = io.BytesIO(); im.save(f, "JPEG", quality=95); return f.getvalue()
b64 = lambda x: "data:image/jpeg;base64," + base64.b64encode(x).decode()
own = Image.new("RGB", (900, 1200), (90, 70, 50)); ImageDraw.Draw(own).rectangle((100, 150, 800, 1150), fill=(150, 158, 160))
made = Image.new("RGB", (864, 1152), (246, 245, 243)); ImageDraw.Draw(made).rectangle((180, 200, 690, 950), fill=(232, 228, 220)); open(OUT + "n-made.jpg", "wb").write(jpg(made))
shop = Image.new("RGB", (900, 1200), (255, 255, 255)); ImageDraw.Draw(shop).rectangle((200, 200, 700, 1000), fill=(200, 60, 60))
W = "http://127.0.0.1:8791"
def req(path, method="GET", body=None): return json.loads(urllib.request.urlopen(urllib.request.Request(W + path, data=body, method=method, headers={"X-Drape-Code": "x"})).read() or b"{}")
def setm(**k): urllib.request.urlopen(urllib.request.Request(W + "/__set", data=json.dumps(k).encode(), method="POST")).read()
run = lambda skip="": req("/night/run?skip=" + skip, "POST", b"")
async def main():
    srv = subprocess.Popen(["node", HERE + "/worker_server.mjs", "8791", OUT + "n-made.jpg"], stdout=subprocess.PIPE); srv.stdout.readline()
    try:
        async with async_playwright() as p:
            b = await p.chromium.launch(); page = await (await b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2)).new_page(); errs = []; page.on("pageerror", lambda e: errs.append(str(e)))
            await use_fonts(page); await page.goto("http://localhost:8000/")
            P = lambda id, **k: {"id": id, "name": id + " tee", "type": "T-shirts", "colour": "light grey", "photos": 1, "claude": "done", "cutTry": "1:0", **k}
            closet = [P("bare"), P("bad", photos=2, studio=1, studioV=3), P("shop", photos=2, web=[1], webSrc=["https://x/a.jpg"], pack=[1]), P("fine", photos=2, studio=1, studioV=3), P("off", studioOff=True), P("none", photos=0), P("why", name="WHYS shirt", claude="")]
            await page.evaluate("""([c, w]) => { localStorage.clear(); localStorage.setItem('clothes:ai', JSON.stringify({url:w, code:'x', on:true, health:{version:'1.16.0'}})); localStorage.setItem('clothes:closet', JSON.stringify(c)); }""", [closet, W])
            for it in closet:
                for n in range(it["photos"]): await page.evaluate("async ([id, n, u]) => IDB.put(cKey({id}, n), await (await fetch(u)).blob())", [it["id"], n, b64(jpg(own if n == 0 else shop))])
            await page.reload(); await page.wait_for_timeout(500)
            J = lambda: {k[1]["id"]: k[1] for k in req("/__log")["keys"] if k[0].startswith("nj")}
            # 1. the pieces without a photo go to the server by themselves; nothing is drawn while the app is open
            await page.evaluate("studioQueue()"); await page.evaluate("nightSync()"); print("1.", J()); assert set(J()) == {"bare", "why"} and not req("/__log")["log"]
            # 2. marked on the piece's page: the clock in the closet, one line at the top; a shop photo can be marked too
            await page.evaluate("ACTIONS.closet()"); await page.wait_for_timeout(300); assert await page.locator(".sv-card .clk").count() == 2, "the ones never made"
            await page.evaluate("AI_OUT = Date.now() + 3600e3")   # the free AI used up: the one photo button leaves it for the night
            for id in ("bad", "shop"): await page.evaluate("(id) => { S.citem = id; render(); }", id); await page.click('[data-act="closet-studio"]'); await page.evaluate("S.pcFix && ACTIONS['studio-fix']()")   # 1.36: one that has a studio photo asks what to change first
            await page.wait_for_timeout(500); await page.screenshot(path=OUT + "n-piece.png"); assert "Pending" in await page.inner_text('[data-act="closet-studio"]')
            await page.evaluate("S.citem = null; render()"); await page.wait_for_timeout(3500); await page.screenshot(path=OUT + "n-closet.png")
            d = await page.evaluate("[...document.querySelectorAll('.sv-card')].filter((x) => x.querySelector('.clk')).map((x) => x.dataset.v)"); t = await page.inner_text(".c-marked"); print("2.", d, t, {k: v["p"] for k, v in J().items()})
            assert sorted(d) == ["bad", "bare", "shop", "why"] and "4 photos pending, made at night. 2 more need a photo from you." in t and set(J()) == {"bare", "why", "bad", "shop"} and not await page.locator("#work").count()
            assert await page.evaluate("coverN(CLOSET.find((x) => x.id === 'bad'))") == 1, "the old photo stays meanwhile"
            # 3. the night: marked first, then the bare ones; a brand the model refuses is drawn without it; colour isn't judged before it's put right
            setm(mode="flagged"); r = [run() for _ in range(5)]; print("3.", r); assert [x["did"] for x in r] == ["made"] * 4 + ["nothing"] and {x["id"] for x in r[:2]} == {"bad", "shop"}
            L = req("/__log")["log"]; assert any("exact shade is corrected" in x.get("check", "") for x in L) and any("light cool grey" in x.get("draw", "") for x in L) and sum("draw" in x for x in L) == 5
            # 4. opening the app: the photos are in, at the piece's colour, main; the clocks are gone, the server is empty
            await page.reload(); await page.evaluate("nightSync()"); await page.evaluate("ACTIONS.closet()"); await page.wait_for_timeout(800); await page.screenshot(path=OUT + "n-after.png")
            c = {x["id"]: x for x in await page.evaluate("CLOSET.map((x) => ({...x, cv:coverN(x)}))")}
            for id in ("bad", "shop", "bare", "why"): assert c[id]["cv"] == c[id]["studio"] and not c[id].get("studioRedo"), c[id]
            px = await page.evaluate("async () => { const it = CLOSET.find((x) => x.id === 'shop'), m = await createImageBitmap(await IDB.get(cKey(it, it.studio))), g = new OffscreenCanvas(m.width, m.height).getContext('2d'); g.drawImage(m, 0, 0); return [...g.getImageData(m.width / 2, m.height / 2, 1, 1).data]; }"); print("4.", px, c["shop"]["look"]["hex"], "New from the night" in await page.inner_text("main"))
            assert abs(px[0] - 156) < 10 and px[2] > px[0] and await page.locator(".sv-card .clk").count() == 0 and "New from the night" in await page.inner_text("main") and not [k for k in req("/__log")["keys"] if k[0][:2] in ("nj", "no")]
            assert "studio" in c["shop"] and c["shop"]["studio"] == 2 and c["fine"]["studio"] == 1 and c["off"].get("studio") is None
            # 5. undone: taken back; the free AI used up: it waits; the night's limit; three bad ones: said on the piece, the clock goes
            await page.evaluate("nightMark(CLOSET.find((x) => x.id === 'fine'))"); await page.evaluate("nightSync()"); assert set(J()) == {"fine"}
            await page.evaluate("nightMark(CLOSET.find((x) => x.id === 'fine'))"); await page.evaluate("nightSync()"); await page.wait_for_timeout(300); assert not J()
            await page.evaluate("nightMark(CLOSET.find((x) => x.id === 'fine'))"); await page.evaluate("nightSync()"); await page.wait_for_timeout(300)
            setm(mode="out"); assert run()["did"] == "out" and J()["fine"]["tries"] == 0
            setm(mode="", ok=False); r = run(); assert r["did"] == "refused" and r["drawn"] == 5 and run("fine")["did"] == "nothing" and run()["did"] == "enough"; print("5.", r, J())
            assert "fine" in await page.evaluate("CLOSET.filter((x) => x.studioRedo).map((x) => x.id)")
            # 1.35.2: refused only as cut off: looked at once more, alone; whole after all is good, really cut off stays refused
            chk = "data:image/jpeg;base64," + base64.b64encode(jpg(made)).decode()
            ask = lambda: json.loads(urllib.request.urlopen(urllib.request.Request(W + "/studio-check", data=json.dumps({"code": "x", "made": chk, "photo": chk, "type": "T-shirts"}).encode(), method="POST", headers={"X-Drape-Code": "x", "Content-Type": "application/json", "Origin": "http://localhost:8000"})).read())
            setm(cut=True, whole=True); a1 = ask(); setm(whole=False); a2 = ask(); setm(cut=False); a3 = ask(); print("  ", a1, a2, a3); assert a1["ok"] and not a1["problems"] and not a2["ok"] and not a3["ok"] and a3["problems"] == ["a sleeve is missing"]
            for k in (1, 2): setm(days=k); assert run()["did"] == "refused"
            assert not J() and run()["did"] == "nothing"; await page.evaluate("nightSync()"); await page.wait_for_timeout(300)
            x = await page.evaluate("CLOSET.find((x) => x.id === 'fine')"); print("  ", x["studioErr"], x["studioRedo"], x["studio"]); assert "Three nights" in x["studioErr"] and not x["studioRedo"] and x["studio"] == 1 and not J()
            await page.evaluate("NIGHT.since = NIGHT.last = Date.now() - 5 * 864e5"); assert not await page.evaluate("nightOn()"), "no night for days: the app draws by itself again"
            assert not errs, errs; print("OK"); await b.close()
    finally: srv.kill()
asyncio.run(main())
