# 1.35.4 A studio photo on a grey, shaded background is cut out by the server (no AI) and stands like the others: no box, big, lined up.
# In "Edit the look" every chosen piece has a cross, a tap takes it off, and nothing jumps.
import asyncio, json, base64, io
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); OUT = HERE + "/out/"; os.makedirs(OUT, exist_ok=True)
from playwright.async_api import async_playwright
from PIL import Image, ImageDraw
from fonts import use_fonts
H = {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"}; CUTS = []; FAIL = {"on": False}
INK = (40, 70, 120)
def draw(kind, boxes):
    # the drawing: a room that's light on one side and dark on the other; the cut-out: only the piece, on nothing
    if kind == "room": m = Image.linear_gradient("L").rotate(90).resize((900, 1200)).point(lambda v: 150 + v * 90 // 255).convert("RGB")
    else: m = Image.new("RGBA", (900, 1200), (0, 0, 0, 0))
    d = ImageDraw.Draw(m); [d.rectangle(x, fill=INK if kind == "room" else INK + (255,)) for x in boxes]
    b = io.BytesIO(); m.save(b, "JPEG" if kind == "room" else "PNG", quality=92); return b.getvalue()
TOP, PAIR = [(330, 420, 570, 780)], [(200, 500, 420, 800), (480, 500, 700, 800)]
async def ai(route):
    r = route.request
    if "/cutout" in r.url:
        CUTS.append(1)
        if FAIL["on"]: return await route.fulfill(status=502, headers=H, body='{"error":"busy"}')
        await asyncio.sleep(.1); body = r.post_data_buffer; m = Image.open(io.BytesIO(body[body.index(b'\xff\xd8'):])).convert('RGB'); two = m.getpixel((m.width // 2, m.height * 65 // 120))[0] > 100; return await route.fulfill(status=200, headers={**H, "Content-Type": "image/png"}, body=draw("cut", PAIR if two else TOP))
    if "/inbox" in r.url: return await route.fulfill(status=200, headers=H, body='{"updates":[]}')
    return await route.fulfill(status=200, headers=H, body=json.dumps({"ok": True, "version": "1.14.0"}))
TOPJPG, PAIRJPG = draw("room", TOP), draw("room", PAIR)
b64 = lambda x: "data:image/jpeg;base64," + base64.b64encode(x).decode()
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); page = await (await b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2)).new_page()
        errs = []; page.on("pageerror", lambda e: errs.append(str(e)))
        await use_fonts(page); await page.route("http://drape-ai.test/**", ai); await page.goto("http://localhost:8000/")
        P = lambda id, t, **k: {"id": id, "name": id + " piece", "type": t, "colour": "navy", "photos": 1, "studio": 0, "claude": "done", **k}
        closet = [P("s%d" % k, "Shirts") for k in range(9)] + [P("tr", "Trousers"), P("sh", "Shoes")]
        await page.evaluate("""(c) => { localStorage.clear(); localStorage.setItem('clothes:ai', JSON.stringify({url:'http://drape-ai.test', code:'x', on:true, health:{version:'1.14.0'}})); localStorage.setItem('clothes:studio-auto', '"off"'); localStorage.setItem('clothes:closet', JSON.stringify(c)); }""", closet)
        await page.reload(); await page.wait_for_timeout(300)
        for it in closet: await page.evaluate("async ([id, u]) => IDB.put(cKey({id}, 0), await (await fetch(u)).blob())", [it["id"], b64(PAIRJPG if it["id"] == "sh" else TOPJPG)])
        # 1. the server is down: the photos stay as they are, nothing breaks, and it's tried again next time
        FAIL["on"] = True; await page.evaluate("localStorage.setItem('clothes:studio-auto', '\"on\"')"); await page.reload(); await page.evaluate("ACTIONS.closet()"); await page.wait_for_function("BOX_RUN === null && S.boxErr", timeout=20000)
        assert await page.evaluate("CLOSET.every((it) => cover(it) === S.cimg[cKey(it, 0)])"); print("1. down:", len(CUTS), "tries, photos kept")
        await page.evaluate("localStorage.setItem('clothes:studio-auto', '\"off\"')")
        # 2. it's back: each photo once; the piece fills its picture, its colour kept, both shoes there, the original untouched
        FAIL["on"] = False; CUTS.clear(); await page.evaluate("localStorage.setItem('clothes:studio-auto', '\"on\"')"); await page.reload(); await page.evaluate("ACTIONS.closet()")
        await page.wait_for_function("CLOSET.every((it) => S.tight[cKey(it, 0)])", timeout=20000); await page.wait_for_function("!BOX_RUN")
        r = await page.evaluate("""async () => { const r = {}; for (const id of ['s0', 'sh']){ const k = cKey({id}, 0), m = await createImageBitmap((await IDB.get(k + '|t2')).blob), c = new OffscreenCanvas(m.width, m.height), g = c.getContext('2d'); g.drawImage(m, 0, 0); const at = (x, y) => [...g.getImageData(x * m.width, y * m.height, 1, 1).data].slice(0, 3);
            r[id] = {r:m.width / m.height, l:at(.2, .5), m:at(.5, .5), rt:at(.8, .5), orig:(await createImageBitmap(await IDB.get(k))).width}; } return r; }"""); print("2.", len(CUTS), r)
        near = lambda c, d: max(abs(a - b) for a, b in zip(c, d)) <= 10
        assert len(CUTS) == 11 and abs(r["s0"]["r"] - 240 / 360) < .04 and near(r["s0"]["m"], INK) and r["s0"]["orig"] == 900
        assert abs(r["sh"]["r"] - 500 / 300) < .08 and near(r["sh"]["l"], INK) and near(r["sh"]["rt"], INK) and min(r["sh"]["m"]) > 245
        await page.wait_for_timeout(300); await page.screenshot(path=OUT + "v1354-closet.png")
        n = len(CUTS); await page.reload(); await page.evaluate("ACTIONS.closet()"); await page.wait_for_timeout(800); assert len(CUTS) == n and await page.evaluate("CLOSET.every((it) => S.tight[cKey(it, 0)])"), "once a photo"
        # 3. Edit the look: a top from the end of the row stays in sight with a cross; the plate has a cross on every piece, and a tap takes one off
        await page.evaluate("todayLook = () => null, hubLook = () => ({ids:['s0', 'tr', 'sh']}); go('hub'); todayEditOpen(); 0"); await page.wait_for_selector(".td-edit"); await page.wait_for_timeout(200)
        assert await page.locator(".td-edit .plate .te-x").count() == 3
        await page.evaluate("document.querySelector('.te-pc[data-v=s8]').scrollIntoView({inline:'center', block:'center'})"); left = await page.evaluate("document.querySelector('.te-pc[data-v=s8]').parentElement.scrollLeft"); top = await page.evaluate("document.querySelector('.sheet').scrollTop")
        await page.click('.te-pc[data-v="s8"]'); await page.wait_for_timeout(200)
        s = await page.evaluate("""() => { const e = document.querySelector('.te-pc[data-v=s8]'), x = e.querySelector('.te-x'), q = x && x.getBoundingClientRect(); return {ids:S.tdEdit.ids, left:e.parentElement.scrollLeft, top:document.querySelector('.sheet').scrollTop, seen:!!q && q.left >= 0 && q.right <= innerWidth}; }"""); print("3.", left, top, s)
        assert left > 200 and "s8" in s["ids"] and s["left"] == left and abs(s["top"] - top) < 40 and s["seen"]
        await page.screenshot(path=OUT + "v1354-edit.png")
        await page.evaluate("document.querySelector('.sheet').scrollTop = 0"); await page.click('.td-edit .plate [data-v="s8"]'); await page.wait_for_timeout(200)
        assert "s8" not in await page.evaluate("S.tdEdit.ids") and await page.locator('.td-edit .plate [data-v="s8"]').count() == 0
        await page.screenshot(path=OUT + "v1354-edit-top.png")
        assert not errs, errs; await b.close(); print("OK")
asyncio.run(main())
