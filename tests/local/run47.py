# 1.31.2 Cut-outs three at a time, one that fails doesn't hold up the rest, one run at a time; the cloud backup goes up packed,
# a dropped upload goes again by itself, a big one isn't started on leaving, and old (unpacked) backups still open.
import asyncio, json, gzip
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); IMG = HERE + "/img/"
from playwright.async_api import async_playwright
from fonts import use_fonts
from PIL import Image, ImageDraw; import io
def whole():
    m = Image.new("RGBA", (300, 400), (0, 0, 0, 0)); ImageDraw.Draw(m).rectangle((80, 80, 220, 320), fill=(150, 80, 90, 255)); b = io.BytesIO(); m.save(b, "PNG"); return b.getvalue()
WHOLE = whole()
def tiny():
    m = Image.new("RGBA", (300, 400), (0, 0, 0, 0)); ImageDraw.Draw(m).rectangle((100, 100, 110, 110), fill=(9, 9, 9, 255)); b = io.BytesIO(); m.save(b, "PNG"); return b.getvalue()
TINY = tiny()
H = {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"}
N = {"cut": 0, "now": 0, "most": 0, "studio": 0, "put": 0}; FAIL = {"cut": set(), "put": 0}; STORE = {}; SCRAP = []
async def ai(route):
    r = route.request
    if "/cutout" in r.url:
        N["cut"] += 1; k = N["cut"]; N["now"] += 1; N["most"] = max(N["most"], N["now"]); await asyncio.sleep(.15); N["now"] -= 1
        if k in FAIL["cut"]: return await route.fulfill(status=502, headers=H, body='{"error":"The photo couldn\'t be cut out"}')
        return await route.fulfill(status=200, headers={**H, "Content-Type": "image/png"}, body=TINY if SCRAP and SCRAP.pop() else WHOLE)
    if "/studio-check" in r.url: return await route.fulfill(status=200, headers=H, body='{"ok":true,"problems":[]}')
    if "/studio" in r.url: N["studio"] += 1; return await route.fulfill(status=502, headers=H, body='{"error":"no"}')
    if "/inbox" in r.url: return await route.fulfill(status=200, headers=H, body='{"updates":[]}')
    if "/backup" in r.url and r.method == "PUT":
        N["put"] += 1
        if FAIL["put"]: FAIL["put"] -= 1; return await route.abort()
        STORE["latest"] = r.post_data_buffer; return await route.fulfill(status=200, headers=H, body=json.dumps({"ok": True, "bytes": len(r.post_data_buffer)}))
    if "/backup?" in r.url: return await route.fulfill(status=200, headers=H, body=STORE["latest"])
    return await route.fulfill(status=200, headers=H, body=json.dumps({"ok": True, "version": "1.14.0"}))
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); page = await (await b.new_context(viewport={"width": 390, "height": 844})).new_page()
        errs = []; page.on("pageerror", lambda e: errs.append(str(e)))
        await use_fonts(page); await page.route("http://drape-ai.test/**", ai); await page.goto("http://localhost:8000/")
        closet = [{"id": "p%d" % k, "name": "Piece %d" % k, "type": "Shirts", "colour": "navy", "photos": 1, "claude": "", "photoAt": 1} for k in range(8)]
        await page.evaluate("""async (c) => { localStorage.clear(); localStorage.setItem('clothes:ai', JSON.stringify({url:'http://drape-ai.test', code:'x', on:true, health:{version:'1.14.0'}})); localStorage.setItem('clothes:studio-auto', '"off"'); localStorage.setItem('clothes:closet', JSON.stringify(c)); }""", closet)
        await page.reload(); await page.wait_for_timeout(300)
        await page.evaluate("async () => { const f = await (await fetch('tests/local/img/shirt.jpg')).blob(); for (const it of CLOSET) await IDB.put(cKey(it, 0), f); }")
        assert "next time you open" in await page.evaluate("fillWhy(CLOSET[0])")
        # 1. eight pieces, the first and third calls fail: the other six are made, three at a time, though started twice
        FAIL["cut"] = {1, 3}
        await page.evaluate("Promise.all([cutQueue(), cutQueue()])")
        made = await page.evaluate("CLOSET.filter((x) => x.cut).length"); print("1.", made, N, await page.evaluate("S.cutErr"))
        assert made == 6 and N["cut"] == 8 and N["most"] == 3 and "couldn't be cut out" in await page.evaluate("S.cutErr")
        snap = await page.evaluate("askSnapshot()"); assert "CUT-OUTS: 2 to make" in snap and snap.count("cut-out not made yet") == 2
        # 2. the next time only those two
        await page.evaluate("cutQueue()"); assert N["cut"] == 10 and await page.evaluate("CLOSET.every((x) => x.cut) && S.cutErr === ''")
        # 2b. closed halfway: a photo already found not good enough isn't sent again
        await page.evaluate("async () => { const f = await IDB.get(cKey(CLOSET[7], 0)); await IDB.put(cKey(CLOSET[7], 1), f); closetUpdate('p7', {photos:2, cut:0, cutTry:'', cutNo:{sig:'1:0,1', n:[0]}}); }")
        n = N["cut"]; await page.evaluate("cutQueue()"); assert N["cut"] == n + 1 and await page.evaluate("!!CLOSET[7].cut && !CLOSET[7].cutNo && CLOSET[7].cutTry === '1:0,1'")
        SCRAP.append(1); n = N["cut"]; await page.evaluate("closetUpdate('p7', {cut:0, cutTry:''}); window.keepU = closetUpdate; window.seen = []; closetUpdate = (id, x) => { seen.push(x); keepU(id, x); }; 0"); await page.evaluate("cutQueue()"); await page.evaluate("closetUpdate = keepU")
        assert N["cut"] == n + 2 and await page.evaluate("JSON.stringify(seen[0])") == '{"cutNo":{"sig":"1:0,1","n":[0]}}'
        # 3. two starts at once are one run: each piece drawn once
        await page.evaluate("""async () => { for (const x of CLOSET.slice(0, 2)) closetUpdate(x.id, {claude:"done"}); localStorage.setItem('clothes:studio-auto', '"on"'); await Promise.all([studioQueue(), studioQueue()]); }"""); print("3. drawn", N["studio"]); assert N["studio"] == 2
        # 4. a dropped upload goes again by itself, packed; it opens again; so does an unpacked one from before
        FAIL["put"] = 1; await page.evaluate("(() => { const t = window.setTimeout; window.setTimeout = (f, ms, ...a) => t(f, ms === 30000 ? 200 : ms, ...a); })()")
        await page.evaluate("cloudBackup(true)"); line = await page.evaluate("cloudLine()"); print("4.", line); assert "tried again by itself" in line
        await page.wait_for_function("CLOUD.at > 0 && !CLOUD.err && !CLOUD.dirty", timeout=5000)
        raw = STORE["latest"]; full = gzip.decompress(raw); print("  ", len(full), "->", len(raw)); assert len(raw) < len(full) * .85
        for body in (raw, full):
            STORE["latest"] = body; await page.evaluate("async () => { CLOSET = CLOSET.slice(0, 3); await cloudRestore('latest'); }"); assert await page.evaluate("CLOSET.length") == 8
        # 5. leaving: a small one goes, a big one waits for the return
        n = N["put"]; await page.evaluate("""async () => { Object.defineProperty(document, 'visibilityState', {value:'hidden', configurable:true}); CLOUD.dirty = true; CLOUD.bytes = 19e6; document.dispatchEvent(new Event('visibilitychange')); await new Promise((r) => setTimeout(r, 300)); }"""); assert N["put"] == n
        await page.evaluate("""async () => { CLOUD.bytes = 1000; document.dispatchEvent(new Event('visibilitychange')); await new Promise((r) => setTimeout(r, 500)); }"""); assert N["put"] == n + 1
        assert not errs, errs; await b.close(); print("OK")
asyncio.run(main())
