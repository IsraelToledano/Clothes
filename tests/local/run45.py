# 1.30 A photo for every piece, whole ones only: a piece with no photo gets a cut-out of its own photo (scraps, cut-off ones
# and ones the check refuses are left out, the next photo tried), a studio photo that runs into the edge is refused without the AI,
# older studio photos are checked again, looks never crop a piece, all the pieces go in one report, and redo_studio.
import asyncio, json, base64, io
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); IMG = HERE + "/img/"; OUT = HERE + "/out/"; os.makedirs(OUT, exist_ok=True)
from playwright.async_api import async_playwright
from PIL import Image, ImageDraw
from fonts import use_fonts
C = {"Access-Control-Allow-Origin": "*"}; H = {"Content-Type": "application/json", **C}
def img(draw, bg, mode="RGBA", size=(300, 400), fmt="PNG"):
    m = Image.new(mode, size, bg); draw(ImageDraw.Draw(m)); b = io.BytesIO(); m.save(b, fmt); return b.getvalue()
def tee(d): d.polygon([(100, 90), (200, 90), (270, 150), (235, 185), (210, 165), (210, 320), (90, 320), (90, 165), (65, 185), (30, 150)], fill=(150, 80, 90, 255)); d.rectangle((5, 5, 20, 20), fill=(0, 0, 0, 255))
WHOLE = img(tee, (0, 0, 0, 0))
CUTOFF = img(lambda d: d.rectangle((0, 100, 299, 399), fill=(40, 50, 90, 255)), (0, 0, 0, 0))
SCRAPS = img(lambda d: [d.rectangle((0, k * 40, 299, k * 40 + 20), fill=(200, 0, 0, 90)) for k in range(10)] and d.rectangle((90, 90, 190, 190), fill=(9, 9, 9, 255)), (0, 0, 0, 0))
LEGS = lambda y: img(lambda d: (d.rectangle((100, 40, 145, y), fill=(120, 150, 190)), d.rectangle((155, 40, 200, y), fill=(120, 150, 190))), (238, 236, 232), "RGB", fmt="JPEG")
CUTS, CUT, CHECKS, STUDIO = [], [], [], []; REFUSE = []; INBOX = []
def ai(route):
    r = route.request
    if "/cutout" in r.url:
        CUTS.append(1); return route.fulfill(status=200, headers={**C, "Content-Type": "image/png"}, body=CUT.pop(0) if CUT else WHOLE)
    if "/studio-check" in r.url:
        b = json.loads(r.post_data or "{}"); CHECKS.append(b); ok = not (REFUSE and REFUSE.pop(0))
        return route.fulfill(status=200, headers=H, body=json.dumps({"ok": ok, "problems": [] if ok else ["a person's arm"]}))
    if "/studio" in r.url:
        STUDIO.append(1); return route.fulfill(status=200, headers=H, body=json.dumps({"image": base64.b64encode(LEGS(340)).decode(), "type": "image/jpeg"}))
    if "/inbox" in r.url:
        if r.method == "DELETE": INBOX.clear()
        return route.fulfill(status=200, headers=H, body=json.dumps({"updates": INBOX}))
    if "/backup" in r.url: return route.fulfill(status=200, headers=H, body='{"ok":true,"bytes":10,"items":1}')
    return route.fulfill(status=200, headers=H, body=json.dumps({"ok": True, "version": "1.14.0"}))
def b64(x): return "data:image/jpeg;base64," + base64.b64encode(x).decode()
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); ctx = await b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2); page = await ctx.new_page()
        errs = []; page.on("pageerror", lambda e: errs.append(str(e)))
        await use_fonts(page); await page.route("http://drape-ai.test/**", ai)
        await page.goto("http://localhost:8000/"); await page.wait_for_timeout(200)
        P = lambda id, type, photos=1, **k: {"id": id, "name": id + " piece", "type": type, "colour": "navy", "photos": photos, "claude": "", **k}
        closet = [P("tee", "T-shirts"), P("two", "Shirts", 2), P("bad", "Shirts"), P("arm", "Knitwear"),
                  P("jeans", "Jeans", 2, studio=1, studioV=2, claude="done"), P("fine", "Trousers", 2, studio=1, studioV=2, claude="done")] + [P("x%d" % k, "Shirts", 0) for k in range(9)]
        await page.evaluate("""(c) => { localStorage.clear(); localStorage.setItem('clothes:ai', JSON.stringify({url:'http://drape-ai.test', code:'x', on:true, health:{version:'1.14.0'}})); localStorage.setItem('clothes:studio-auto', '"off"'); localStorage.setItem('clothes:closet', JSON.stringify(c)); }""", closet)
        await page.reload(); await page.wait_for_timeout(300)
        own = open(IMG + "shirt.jpg", "rb").read()
        for it in closet:
            for k in range(it["photos"]):
                u = LEGS(399) if it["id"] == "jeans" and k == 1 else LEGS(340) if k == 1 and it["id"] == "fine" else own
                await page.evaluate("async ([id, k, u]) => { await IDB.put(cKey({id}, k), await (await fetch(u)).blob()); }", [it["id"], k, b64(u)])
        await page.reload(); await page.wait_for_timeout(600)
        # 1. measured: the jeans run out of the photo, the trousers don't; no AI asked
        e = await page.evaluate("Promise.all(['jeans', 'fine'].map(async (id) => runsOff(await IDB.get(cKey({id}, 1)))))"); print("1.", e); assert e == [True, False]
        # 2. the queue: jeans' photo out (then cut out and drawn again), fine kept; cut-outs for the rest
        CUT[:] = [WHOLE, CUTOFF, WHOLE, SCRAPS, WHOLE, WHOLE]; REFUSE[:] = [False, False, False, True]   # checks: fine, tee, two, arm
        await page.evaluate("localStorage.setItem('clothes:studio-auto', '\"on\"')")
        await page.evaluate("CUT_LANES = 1; studioQueue()"); await page.wait_for_timeout(500)   # one at a time, for the order of the answers
        c = await page.evaluate("Object.fromEntries(CLOSET.map((x) => [x.id, {cut:!!x.cut, v:x.studioV, studio:x.studio, kind:coverKind(x), err:x.studioErr || ''}]))")
        for k in ["tee", "two", "bad", "arm", "jeans", "fine"]: print("2.", k, c[k])
        assert c["tee"]["kind"] == "cut" and c["two"]["kind"] == "cut", "a cut-off photo is passed over for the next one"
        assert c["bad"]["kind"] == "none" and c["arm"]["kind"] == "none"
        assert c["fine"]["v"] == 3 and c["fine"]["studio"] == 1
        assert c["jeans"]["cut"] and c["jeans"]["kind"] == "studio" and c["jeans"]["v"] == 3 and len(STUDIO) == 1
        assert [x["cut"] for x in CHECKS] == [False, True, True, True, True, False]
        n = len(CUTS); await page.evaluate("studioQueue()"); await page.wait_for_timeout(300); assert len(CUTS) == n, "not tried again with the same photos"
        # 3. a cut-out is one piece on white, the stray square gone, whole
        px = await page.evaluate("""async () => { const b = await createImageBitmap(await IDB.get(cKey({id:'tee'}, 'cut'))), c = new OffscreenCanvas(b.width, b.height), g = c.getContext('2d'); g.drawImage(b, 0, 0); const at = (x, y) => [...g.getImageData(x, y, 1, 1).data].slice(0, 3); return {w:b.width, h:b.height, corner:at(20, 20), mid:at(450, 600)}; }""")
        print("3.", px); assert px["w"] == 900 and px["h"] == 1200 and min(px["corner"]) > 245 and px["mid"][0] < 170
        # 4. shown whole everywhere: the closet, the piece's page, a look
        await page.evaluate("ACTIONS.closet()"); await page.wait_for_timeout(500); await page.screenshot(path=OUT + "v130-closet.png")
        assert await page.evaluate("document.querySelectorAll('.sv-ph.own img').length") == 4 and await page.evaluate("getComputedStyle(document.querySelector('.sv-ph.own img')).objectFit") == "contain"
        await page.evaluate("S.citem = 'tee'; render()"); await page.wait_for_timeout(300); await page.screenshot(path=OUT + "v130-piece.png")
        assert await page.locator(".pc-gal .whole img").count() == 1
        await page.wait_for_timeout(1200); await page.evaluate("S.citem = null; render(); const d = document.createElement('div'); d.id = 'lk'; d.innerHTML = lookCollage(['tee', 'two', 'jeans']) + lookPlate(['tee', 'jeans']); document.querySelector('main').prepend(d); scrollTo(0, 0)")
        await page.wait_for_timeout(300); await page.screenshot(path=OUT + "v130-look.png")
        assert await page.evaluate("[...document.querySelectorAll('#lk img')].length === 5 && [...document.querySelectorAll('#lk img')].every((x) => getComputedStyle(x).objectFit === 'contain')")
        # nothing to wear without a photo: not suggested, a look with such a piece isn't today's, and What's missing still counts it
        lp = await page.evaluate("lookPieces().map((x) => x.id)"); print("   to wear:", lp); assert lp == ["tee", "two", "jeans", "fine"]
        assert await page.evaluate("composeLooks('Any day', 6).every((l) => l.ids.every((id) => hasPic(CLOSET.find((x) => x.id === id))))")
        assert await page.evaluate("[lookLive({ids:['tee', 'jeans']}), lookLive({ids:['arm', 'jeans']})]") == [True, False] and await page.evaluate("allPieces().length") == 15
        assert await page.evaluate("(() => { const c = CLOSET; CLOSET = c.map((x) => Object.assign({}, x, {cut:0, studio:null})); const r = [looksReady(), picsMissing()]; CLOSET = c; return r; })()") == [False, True]
        # 5. every waiting piece in one report
        t = await page.evaluate("claudeTask()"); print("5.", t.strip()[:60]); assert "improve these 13 closet pieces)" in t
        # 6. Claude takes a bad studio photo out by the piece's id: made again; an id that isn't here waits and matches nothing else
        INBOX[:] = [{"key": "k", "body": {"kind": "drape-closet-update", "packshots": True, "items": [{"match": {"id": "fine", "words": ["zz-no-such"]}, "redo_studio": True}, {"match": {"id": "gone"}, "set": {"name": "WRONG"}}]}}]
        s = len(STUDIO); await page.evaluate("checkInbox(true)"); await page.wait_for_timeout(1500)
        f = await page.evaluate("[CLOSET.find((x) => x.id === 'fine').studioV, CLOSET.find((x) => x.id === 'fine').studio, CLOSET.some((x) => x.name === 'WRONG'), CWAIT.length]"); print("6.", f, len(STUDIO) - s)
        assert f == [3, 1, False, 1] and len(STUDIO) == s + 1
        # 7. the picture gone (a restored backup): made again
        await page.evaluate("IDB.del(cKey({id:'tee'}, 'cut'))"); await page.reload(); await page.wait_for_timeout(500); await page.evaluate("closetImgs(CLOSET)"); await page.wait_for_timeout(300)
        assert await page.evaluate("cutWanted(CLOSET[0])"); await page.evaluate("studioQueue()"); await page.wait_for_timeout(500); assert await page.evaluate("coverKind(CLOSET[0])") == "cut"
        assert not errs, errs; await b.close(); print("OK")
asyncio.run(main())
