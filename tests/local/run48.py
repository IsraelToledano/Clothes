# 1.32 A status bar says what's being made, how long is left and when Drape can be closed (the phone's screen stays on meanwhile);
# catalogue photos are framed close to the piece, whole, on an even ground, worked out once on the phone; own photos stay as they are.
import asyncio, json, base64, io
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); IMG = HERE + "/img/"; OUT = HERE + "/out/"; os.makedirs(OUT, exist_ok=True)
from playwright.async_api import async_playwright
from PIL import Image, ImageDraw
from fonts import use_fonts
H = {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"}; ALL = []
def pic(bg, fg, box, fmt="JPEG", mode="RGB", size=(900, 1200)):
    m = Image.new(mode, size, bg); ImageDraw.Draw(m).rectangle(box, fill=fg); b = io.BytesIO(); m.save(b, fmt, quality=92); return b.getvalue()
STUDIO = pic((235, 232, 228), (60, 90, 140), (300, 350, 600, 850)); CUT = pic((0, 0, 0, 0), (150, 80, 90, 255), (200, 250, 700, 950), "PNG", "RGBA")
async def ai(route):
    r = route.request; ALL.append(r.url.split("test")[-1].split("?")[0])
    if "/cutout" in r.url: await asyncio.sleep(.25); return await route.fulfill(status=200, headers={**H, "Content-Type": "image/png"}, body=CUT)
    if "/studio-check" in r.url: return await route.fulfill(status=200, headers=H, body='{"ok":true,"problems":[]}')
    if "/studio" in r.url: await asyncio.sleep(.35); return await route.fulfill(status=200, headers=H, body=json.dumps({"image": base64.b64encode(STUDIO).decode(), "type": "image/jpeg"}))
    if "/inbox" in r.url: return await route.fulfill(status=200, headers=H, body='{"updates":[]}')
    if "/backup" in r.url: return await route.fulfill(status=200, headers=H, body='{"ok":true,"bytes":10}')
    return await route.fulfill(status=200, headers=H, body=json.dumps({"ok": True, "version": "1.14.0"}))
b64 = lambda x: "data:image/jpeg;base64," + base64.b64encode(x).decode()
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); page = await (await b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2)).new_page()
        errs = []; page.on("pageerror", lambda e: errs.append(str(e)))
        await use_fonts(page); await page.route("http://drape-ai.test/**", ai)
        await page.add_init_script("window.LOCKS = []; Object.defineProperty(navigator, 'wakeLock', {value:{request:async () => { LOCKS.push('on'); return {addEventListener(){}, release:async () => { LOCKS.push('off'); }}; }}});")
        await page.goto("http://localhost:8000/")
        P = lambda id, **k: {"id": id, "name": id + " piece", "type": "Shirts", "colour": "navy", "photos": 1, "claude": "done", **k}
        closet = [P("w%d" % k) for k in range(6)] + [P("ask", claude=""), P("stuck", studioBad=2, studioAt=9e12, cutTry="1:0", studioErr="x didn't look right"), P("grey", web=[0], pack=[0]), P("busy", web=[0], pack=[0]), P("mine", cover=0, coverMine=True), P("pale", web=[0], pack=[0]), P("edge", web=[0], pack=[0])]
        await page.evaluate("""(c) => { localStorage.clear(); localStorage.setItem('clothes:ai', JSON.stringify({url:'http://drape-ai.test', code:'x', on:true, health:{version:'1.14.0'}})); localStorage.setItem('clothes:studio-auto', '"off"'); localStorage.setItem('clothes:closet', JSON.stringify(c)); }""", closet)
        await page.reload(); await page.wait_for_timeout(300)
        own = open(IMG + "shirt.jpg", "rb").read()
        PH = {"grey": pic((236, 233, 230), (30, 50, 90), (350, 400, 560, 800)), "busy": open(IMG + "worn-olive-cords.jpg", "rb").read(), "pale": pic((250, 250, 250), (241, 241, 240), (250, 300, 650, 900)), "edge": pic((255, 255, 255), (90, 20, 20), (300, 400, 600, 1199))}
        for it in closet: await page.evaluate("async ([id, u]) => IDB.put(cKey({id}, 0), await (await fetch(u)).blob())", [it["id"], b64(PH.get(it["id"], own))])
        await page.reload(); await page.wait_for_timeout(400); await page.evaluate("ACTIONS.closet()"); await page.wait_for_timeout(900)
        # 1. framing: the piece whole with a sliver of space, the ground white, its colour kept; kept on the phone, the original untouched
        f = await page.evaluate("""async () => { const r = {}; for (const id of ['grey', 'pale', 'busy', 'edge', 'mine']){ const it = CLOSET.find((x) => x.id === id), k = cKey(it, 0), t = await IDB.get(k + '|t2');
            r[id] = {shown:cover(it) === (S.tight[k] || S.cimg[k]) && !!cover(it), tight:!!S.tight[k]};
            if (t && t.blob){ const m = await createImageBitmap(t.blob), c = new OffscreenCanvas(m.width, m.height), g = c.getContext('2d'); g.drawImage(m, 0, 0); const at = (x, y) => [...g.getImageData(x, y, 1, 1).data].slice(0, 3); Object.assign(r[id], {w:m.width, h:m.height, corner:at(1, 1), mid:at(m.width >> 1, m.height >> 1)}); } }
          r.orig = await createImageBitmap(await IDB.get(cKey({id:'grey'}, 0))).then((m) => m.width); return r; }"""); print("1.", f)
        g = f["grey"]; assert 211 <= g["w"] <= 245 and 401 <= g["h"] <= 435 and min(g["corner"]) >= 250 and max(abs(a - c) for a, c in zip(g["mid"], (30, 50, 90))) <= 12 and f["orig"] == 900
        assert 401 <= f["pale"]["w"] <= 460, "a white piece on white is found, not cut into"
        assert not f["busy"]["tight"] and not f["mine"]["tight"] and all(f[k]["shown"] for k in ("busy", "edge", "mine"))
        assert 300 <= f["edge"]["w"] <= 335 and f["edge"]["h"] >= 799, "a piece that runs to an edge: the empty sides still go"
        # 1b. no frame: in the closet the picture has the piece's own shape, and the piece takes at least 94% of its width and height
        fr = await page.evaluate("""() => ['grey', 'pale', 'edge'].map((id) => { const b = document.querySelector(`.cl-cols [data-v="${id}"] .sv-ph`), i = b.querySelector('img'), r = b.getBoundingClientRect(), k = Math.min(r.width / i.naturalWidth, r.height / i.naturalHeight); return [id, r.width, i.naturalWidth * k / r.width, i.naturalHeight * k / r.height, getComputedStyle(b).backgroundColor === getComputedStyle(document.body).backgroundColor]; })"""); print("1b.", fr)
        assert all(x[1] >= 175 and max(x[2], x[3]) >= .98 and x[4] for x in fr)
        # 1.35.4: lined up: in every row both photos start and end on the same lines, the names too, and each piece is in the middle of its place
        rows = await page.evaluate("""() => { const t = [...document.querySelectorAll('.cl-cols .sv-card')].map((b) => ({p:b.querySelector('.sv-ph').getBoundingClientRect(), n:b.querySelector('.sv-t').getBoundingClientRect()})), r = []; for (let i = 0; i + 1 < t.length; i += 2) r.push([t[i].p.top - t[i + 1].p.top, t[i].p.bottom - t[i + 1].p.bottom, t[i].n.top - t[i + 1].n.top, t[i].p.left - t[0].p.left, t[i + 1].p.left - t[1].p.left].map((v) => Math.round(v * 10) / 10)); return r; }"""); print("1b. rows", rows)
        assert len(rows) >= 5 and all(abs(v) < 1 for r in rows for v in r)
        pr = await page.evaluate("""() => { return closetRows([1, .45, .95, .5, 1.8, 1.02, .44, 1.7, .8].map((r, id) => ({id, r})), (it) => it.r).map((w) => [w.map((x) => x.it.id), w[0].r]); }"""); print("    pairs", pr); assert [x[0] for x in pr] == [[0, 2], [1, 6], [3, 8], [4, 7], [5]] and pr[1][1] == .44 and pr[2][1] == .62
        # and in a look the pieces fill the plate, inside it and never over each other
        lk = await page.evaluate("""() => [[.97, .44, 1.8], [.8, .5], [.8, .9, .42, 1.8], [.8, .9, .7, .42, 1.8], [1]].map((rs) => { const p = packLook(rs, 1.3), a = p.at; const y0 = a.map((q) => q.y), ends = [0, 1].map((c) => Math.max(...a.filter((q) => (q.x > .2 && q.x + q.w > .75 ? 1 : 0) === c).map((q) => q.y + q.h), 0)); return {h:p.h, even:Math.abs(ends[0] - ends[1]), tops:y0.filter((v) => v < .001).length, fill:a.reduce((t, q) => t + q.w * q.h, 0) / p.h, ok:a.every((q, i) => Math.abs(q.w / q.h - rs[i]) < .01 && q.x > -.001 && q.y > -.001 && q.x + q.w < 1.001 && q.y + q.h < p.h + .001 && a.every((o, j) => i === j || q.x + q.w <= o.x + .001 || o.x + o.w <= q.x + .001 || q.y + q.h <= o.y + .001 || o.y + o.h <= q.y + .001))}; })"""); print("1c.", lk)
        assert all(x["ok"] and x["fill"] > .6 and x["h"] <= 1.301 for x in lk) and all(x["tops"] == 2 and x["even"] < .01 for x in lk[:4])
        # 1d. the closet: pieces with a photo first, each group nearly in its own order (a piece may come forward to stand by one of its shape)
        o = await page.evaluate("""() => { const ids = [...document.querySelectorAll('.cl-cols [data-act="closet-open"]')].map((b) => b.dataset.v), pic = ids.map((id) => !!hasPic(CLOSET.find((x) => x.id === id))); return {all:new Set(ids).size === CLOSET.length && ids.length === CLOSET.length, first:pic.every((v, k) => !k || !v || pic[k - 1]), mixed:new Set(pic).size}; }"""); print("1d.", o)
        assert o["all"] and o["first"] and o["mixed"] == 2
        # 2. what waits, said at the top of the closet, and nothing to keep the app open for
        note = await page.inner_text(".c-note"); print("2.", note); assert "7 photos pending. 1 more needs a photo from you." in note and await page.locator("#work").count() == 0
        # 3. the run: a bar with the count and the time, the screen kept on, on any screen
        await page.evaluate("localStorage.setItem('clothes:studio-auto', '\"on\"'); studioQueue(); 0"); await page.wait_for_timeout(500)
        t = await page.inner_text("#work"); print("3.", t.replace("\n", " | ")); assert "Making photos: " in t and " of 11" in t and "Keep Drape open, " in t and "left" in t
        assert await page.evaluate("LOCKS.join()") == "on"; await page.screenshot(path=OUT + "v132-working.png")
        await page.evaluate("go('hub')"); assert await page.locator("#work").count() == 1
        await page.wait_for_function("!STUDIO_Q", timeout=30000); await page.wait_for_timeout(200)
        t = await page.inner_text("#work"); print("  ", t.replace("\n", " | ")); assert "Done. You can close Drape" in t and "1 needs a better photo" in t and await page.evaluate("LOCKS.join()") == "on,off"
        await page.screenshot(path=OUT + "v132-done.png")
        # 4. a tap goes to the list; the bar is gone
        await page.click("#work"); await page.wait_for_timeout(500); assert await page.evaluate("S.screen") == "closet" and await page.locator("#work").count() == 0
        assert await page.evaluate("CLOSET.filter((x) => x.id[0] === 'w').every((x) => S.tight[cKey(x, coverN(x) < 0 ? 'cut' : coverN(x))])"), "new photos are framed too"
        # 5. zoom in on the piece from its photo; the free AI isn't used by any of the framing
        await page.evaluate("S.citem = 'grey'; render()"); await page.click('.pc-gal [data-act="cphoto-open"]'); await page.click('[data-act="lb-zoom"]'); await page.wait_for_timeout(400)
        assert await page.evaluate("Z.open && document.getElementById('zImg').src === S.lightbox"); await page.screenshot(path=OUT + "v132-zoom.png"); await page.click("#zClose"); await page.wait_for_timeout(300); assert not await page.evaluate("Z.open")
        # 6. a run with nothing to make shows nothing
        n = len(ALL); await page.evaluate("S.lightbox = null; S.citem = null; WORK.end = null; studioQueue()"); await page.wait_for_timeout(300); assert await page.locator("#work").count() == 0 and "/studio" not in ALL[n:]
        assert not errs, errs; await b.close(); print("OK")
asyncio.run(main())
