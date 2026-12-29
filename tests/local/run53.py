# 1.36: a piece the image model refused has its own mark (not the clock), says what helps, and it goes when a photo comes, when it's
# asked for again or when you keep what it has; and you can say what to change in a studio photo: that photo is corrected (sent with
# your words, in any language), by day or at night, your words count for later drawings, and the photo before can be brought back.
# With the real worker's code and a made-up AI.
import asyncio, json, base64, io, subprocess, urllib.request
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); OUT = HERE + "/out/"; os.makedirs(OUT, exist_ok=True)
from PIL import Image, ImageDraw
from playwright.async_api import async_playwright
from fonts import use_fonts
def shoe(bg, heel, fg=(120, 80, 50)):
    im = Image.new("RGB", (864, 1152), bg); d = ImageDraw.Draw(im); d.rounded_rectangle((160, 560, 700, 720), 60, fill=fg); d.rectangle((480, 470, 700, 640), fill=fg)
    if heel: d.rectangle((580, 700, 700, 790), fill=(30, 20, 15))
    f = io.BytesIO(); im.save(f, "JPEG", quality=95); return f.getvalue()
b64 = lambda x: "data:image/jpeg;base64," + base64.b64encode(x).decode()
open(OUT + "f-made.jpg", "wb").write(shoe((246, 245, 243), False)); W = "http://127.0.0.1:8792"
def req(path, method="GET", body=None): return json.loads(urllib.request.urlopen(urllib.request.Request(W + path, data=body, method=method, headers={"X-Drape-Code": "x"})).read() or b"{}")
def setm(**k): urllib.request.urlopen(urllib.request.Request(W + "/__set", data=json.dumps(k).encode(), method="POST")).read()
run = lambda: req("/night/run", "POST", b"")
SAY = "הוסיפה עקב שלא קיים, הסוליה שטוחה"
async def main():
    srv = subprocess.Popen(["node", HERE + "/worker_server.mjs", "8792", OUT + "f-made.jpg"], stdout=subprocess.PIPE); srv.stdout.readline()
    try:
        async with async_playwright() as p:
            b = await p.chromium.launch(); page = await (await b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2)).new_page(); errs = []; page.on("pageerror", lambda e: errs.append(str(e)))
            await use_fonts(page); await page.goto("http://localhost:8000/")
            P = lambda id, **k: {"id": id, "name": id, "type": "Shoes", "colour": "brown", "photos": 1, "claude": "done", "cutTry": "1:0", "quick": 1, **k}
            closet = [P("Tweed-shoes", photos=2, studio=1, studioV=3), P("Suede-loafers", photos=2, studio=1, studioV=3), P("Bare-boots"), P("Waiting-boots")]
            await page.evaluate("([c, w]) => { localStorage.clear(); localStorage.setItem('clothes:studio-auto', '\"off\"'); localStorage.setItem('clothes:ai', JSON.stringify({url:w, code:'x', on:true, health:{version:'1.17.0'}})); localStorage.setItem('clothes:closet', JSON.stringify(c)); }", [closet, W])
            for it in closet:
                for n in range(it["photos"]): await page.evaluate("async ([id, n, u]) => IDB.put(cKey({id}, n), await (await fetch(u)).blob())", [it["id"], n, b64(shoe((120, 110, 100), False) if n == 0 else shoe((246, 245, 243), True))])
            await page.reload(); await page.wait_for_timeout(600); await page.evaluate("ACTIONS.closet()"); await page.evaluate("nightSync()"); await page.wait_for_timeout(300)
            marks = lambda: page.evaluate("Object.fromEntries([...document.querySelectorAll('.sv-card .clk')].map((x) => [x.closest('.sv-card').dataset.v, x.classList.contains('no') ? 'refused' : 'clock']))")
            it = lambda id: page.evaluate("(id) => CLOSET.find((x) => x.id === id)", id)
            heel = lambda id: page.evaluate("async (id) => { const it = CLOSET.find((x) => x.id === id), q = await photoCanvas(await IDB.get(cKey(it, it.studio)), 864); return q.g.getImageData(q.w * .74, q.h * .66, 1, 1).data[0] < 90; }", id)
            log = lambda k: [x[k] for x in req("/__log")["log"] if k in x]
            open_ = lambda id: page.evaluate("(id) => { S.citem = id; render(); }", id)
            assert await marks() == {"Bare-boots": "clock", "Waiting-boots": "clock"}
            # 1. at night the model refuses one: the next time the app opens it has its own mark; the other still the clock; it's tried again
            setm(mode="refuse"); r = run(); print("1.", r); assert r["did"] == "refused"; no = r["id"]; other = ({"Bare-boots", "Waiting-boots"} - {no}).pop()
            await page.reload(); await page.evaluate("nightSync()"); await page.evaluate("ACTIONS.closet()"); await page.wait_for_timeout(400)
            m, t = await marks(), await page.inner_text("main"); print("  ", m); assert m == {no: "refused", other: "clock"} and "1 photo refused" in t and "1 photo pending" in t; await page.screenshot(path=OUT + "f-closet.png")
            await open_(no); t = await page.inner_text(".pc-refused"); print("  ", t); assert "refused to draw it" in t and "tried again at night" in t; await page.screenshot(path=OUT + "f-refused.png")
            # it draws by day after all: the mark goes
            setm(mode=""); assert "Say what to change" not in await page.inner_text(".pc-acts"); await page.click('[data-act="closet-studio"]'); await page.wait_for_function("(id) => !S.studioNow && Number.isInteger(CLOSET.find((x) => x.id === id).studio)", arg=no, timeout=15000)
            await page.evaluate("S.citem = null; render()"); await page.evaluate("nightSync()"); await page.wait_for_timeout(200); assert await marks() == {other: "clock"}
            # refused by day: the same mark at once, with no name and one photo on the second try; an answer about something else isn't a refusal
            setm(mode="refuse"); n0 = len(log("draw")); await open_(other); await page.click('[data-act="closet-studio"]'); await page.wait_for_selector(".pc-refused", timeout=15000); await page.wait_for_timeout(300); d = log("draw")[n0:]
            assert len(d) == 2 and other in d[0] and other not in d[1]; await page.evaluate("nightSync()"); await page.wait_for_timeout(200); assert (await marks())[other] == "refused"
            assert await page.evaluate("[isRefused('3030: Invalid input: too small'), isRefused('AI server error 500'), isRefused('')]") == [False, False, False]
            # three nights: given up, still marked; tapping undoes nothing, it asks again
            for k in range(3): setm(days=k + 1); assert run()["did"] == "refused"
            await page.evaluate("nightSync()"); await page.wait_for_timeout(200); x = await it(other); assert (await marks())[other] == "refused" and not x["studioRedo"] and "tap Studio photo" in await page.inner_text(".pc-refused") and await page.locator('[data-act="refused-ok"]').count() == 0
            # 2. what to change: said in Hebrew; the photo itself goes with it, first; the check hears it too; the heel is gone
            setm(mode="", days=5); await open_("Tweed-shoes"); assert await heel("Tweed-shoes"); await page.evaluate("document.querySelector('.pc-acts').scrollIntoView({block:'center'})"); await page.click('[data-act="closet-studio"]'); await page.fill("#fix-t", SAY); await page.evaluate("render()"); assert await page.input_value("#fix-t") == SAY, "a redraw keeps the words"
            await page.wait_for_timeout(200); await page.screenshot(path=OUT + "f-fix.png"); n0 = len(req("/__log")["log"])
            await page.click('[data-act="studio-fix"]'); await page.wait_for_function("!S.studioNow && CLOSET[0].prev", timeout=15000); L = req("/__log")["log"][n0:]; d = [x for x in L if "draw" in x][0]; print("2.", d["images"], d["draw"][:200])
            assert SAY in [x["fix"] for x in L if "fix" in x][0] and d["images"] == 2 and "Edit image 0: Remove the raised heel" in d["draw"] and SAY in [x["check"] for x in L if "check" in x][0]
            x = await it("Tweed-shoes"); assert x["told"] == [SAY] and x["fix"] == "" and x["studio"] == 1 and x["photos"] == 2 and not await heel("Tweed-shoes")
            # the photo before comes back, and again
            await page.click('[data-act="studio-prev"]'); await page.wait_for_timeout(500); assert await heel("Tweed-shoes"); await page.screenshot(path=OUT + "f-prev.png"); await page.click('[data-act="studio-prev"]'); await page.wait_for_timeout(500); assert not await heel("Tweed-shoes")
            # left empty: a whole new photo, that still knows the sole is flat
            n0 = len(log("draw")); await page.click('[data-act="closet-studio"]'); assert SAY in await page.inner_text(".pc-fix"); await page.click('[data-act="studio-fix"]'); await page.wait_for_function("!S.studioNow", timeout=15000); await page.wait_for_timeout(300); d = log("draw")[n0:]; print("  ", d[0][-520:-330]); assert "Edit image 0" not in d[0] and "It has a flat sole." in d[0]
            # 3. with the free AI used up it waits for the night with the words; from the photo itself; undone, the words go
            await page.evaluate("AI_OUT = Date.now() + 3600e3"); await open_("Suede-loafers"); await page.click('.ci-pics [data-n="1"]'); await page.screenshot(path=OUT + "f-lightbox.png"); await page.click('[data-act="fix-open"]'); await page.fill("#fix-t", "no heel"); await page.click('[data-act="studio-fix"]'); await page.wait_for_timeout(300)
            assert "To change: no heel" in await page.inner_text(".pc-wait"); await page.screenshot(path=OUT + "f-wait.png"); await page.click('[data-act="closet-studio"]'); assert (await it("Suede-loafers"))["fix"] == ""
            await page.click('[data-act="closet-studio"]'); await page.fill("#fix-t", "no heel"); await page.click('[data-act="studio-fix"]'); await page.evaluate("nightSync()"); await page.wait_for_timeout(300)
            n0 = len(log("draw")); r = run(); d = log("draw")[n0:]; print("3.", r); assert r["did"] == "made" and r["id"] == "Suede-loafers" and "Edit image 0" in d[0] and await heel("Suede-loafers"), "the old one stays meanwhile"
            await page.evaluate("nightSync()"); await page.wait_for_timeout(500); x = await it("Suede-loafers"); assert x["told"] == ["no heel"] and not x["studioRedo"] and x["prev"] and not await heel("Suede-loafers")
            # 4. a change that never comes out: two nights the photo is corrected, the third a new one is drawn; then its mark, until you keep the photo it has
            await page.evaluate("AI_OUT = Date.now() + 3600e3"); await page.click('[data-act="closet-studio"]'); await page.fill("#fix-t", "darker laces"); await page.click('[data-act="studio-fix"]'); await page.evaluate("nightSync()"); await page.wait_for_timeout(300)
            n0 = len(log("draw"))
            for k in range(3): setm(ok=False, days=7 + k); assert run()["did"] == "refused"
            assert ["Edit image 0" in d for d in log("draw")[n0:]] == [True, True, False]
            await page.evaluate("nightSync()"); await page.wait_for_timeout(300); assert (await marks())["Suede-loafers"] == "refused"; await page.screenshot(path=OUT + "f-gaveup.png")
            await page.click('[data-act="refused-ok"]'); assert "Suede-loafers" not in await marks() and await page.locator(".pc-refused").count() == 0
            # an older server: the button draws as before
            await page.evaluate("AI.health.version = '1.16.2'; render()"); assert "Say what to change" not in await page.inner_text(".pc-acts")
            assert not errs, errs; print("OK"); await b.close()
    finally: srv.kill()
asyncio.run(main())
