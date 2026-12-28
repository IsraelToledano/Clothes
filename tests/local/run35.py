# Studio photos: pieces without a shop photo get one made by themselves (one at a time) and it becomes the
# main photo; a shop photo from Claude later wins; labels aren't used to draw it; New studio photo replaces it;
# removing it isn't undone; errors wait; an older server or "off" means none.
import asyncio, json, base64
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); IMG = HERE + "/img/"; OUT = HERE + "/out/"; os.makedirs(OUT, exist_ok=True)
from playwright.async_api import async_playwright
from fonts import use_fonts
H = {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"}
STUDIO = {"n": 0, "files": [], "fail": False, "ver": "1.14.0"}
CHECK = {"ok": True}; CHECKS = []
STUDIO_IMG = base64.b64encode(open(IMG + "prod/navy-linen.jpg", "rb").read()).decode()
def ai(route):
    r = route.request
    if "/studio-check" in r.url:
        CHECKS.append(json.loads(r.post_data or "{}"))
        return route.fulfill(status=200, headers=H, body=json.dumps({"ok": CHECK["ok"], "problems": [] if CHECK["ok"] else ["three shoes"], "model": "gemma-4-26b-a4b-it"}))
    if "/studio" in r.url:
        STUDIO["n"] += 1
        body = r.post_data_buffer or b""; STUDIO["files"].append(body.count(b'name="photo_files"'))
        if STUDIO["fail"]: return route.fulfill(status=503, headers=H, body='{"error":"FLUX.2 klein is busy"}')
        return route.fulfill(status=200, headers=H, body=json.dumps({"image": STUDIO_IMG, "type": "image/jpeg", "model": "flux-2-klein-4b", "ms": 900}))
    if "/inbox" in r.url: return route.fulfill(status=200, headers=H, body='{"updates":[]}')
    if "/backup" in r.url: return route.fulfill(status=200, headers=H, body='{"ok":true,"bytes":10,"items":1}')
    if "/img" in r.url: return route.fulfill(status=200, headers={"Content-Type": "image/jpeg", "Access-Control-Allow-Origin": "*"}, body=open(IMG + "prod/nb530.jpg", "rb").read())
    return route.fulfill(status=200, headers=H, body=json.dumps({"ok": True, "version": STUDIO["ver"]}))
def b64(p): return "data:image/jpeg;base64," + base64.b64encode(open(p, "rb").read()).decode()
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); ctx = await b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2); page = await ctx.new_page()
        errs = []; page.on("pageerror", lambda e: errs.append(str(e)))
        await use_fonts(page); await page.route("http://drape-ai.test/**", ai)
        await page.goto("http://localhost:8000/"); await page.wait_for_timeout(200)
        closet = [{"id": "ln", "name": "Navy linen trousers", "type": "Trousers", "colour": "navy", "photos": 2, "labels": [1], "claude": "done"},
                  {"id": "ut", "name": "Navy crew neck t-shirt", "type": "T-shirts", "colour": "navy", "brand": "UNIQLO", "photos": 1, "claude": "done"},
                  {"id": "nb", "name": "New Balance 530", "type": "Shoes", "colour": "white", "photos": 2, "web": [1], "webSrc": ["https://x/nb.jpg"], "pack": [1]},
                  {"id": "dd", "name": "Double", "type": "T-shirts", "photos": 1, "sameAs": "ut", "claude": "done"},
                  {"id": "er", "name": "Erred lately", "type": "Shirts", "photos": 1, "studioErr": "busy", "studioAt": 9999999999999, "claude": "done"},
                  {"id": "no", "name": "No photo", "type": "Shirts", "photos": 0, "claude": "done"}]
        await page.evaluate("""(c) => { localStorage.clear(); localStorage.setItem('clothes:ai', JSON.stringify({url:'http://drape-ai.test', code:'x', on:true, health:{version:'1.14.0'}})); localStorage.setItem('clothes:studio-auto', '"off"'); localStorage.setItem('clothes:closet', JSON.stringify(c)); }""", closet)
        await page.reload(); await page.wait_for_timeout(300)
        for id_, files in [("ln", [IMG + "worn-navy-linen.jpg", IMG + "worn-grey-tee.jpg"]), ("ut", [IMG + "worn-navy-tee.jpg"]), ("nb", [IMG + "prod/nb530.jpg", IMG + "prod/nb530.jpg"]), ("dd", [IMG + "worn-navy-tee.jpg"]), ("er", [IMG + "worn-navy-shirt.jpg"])]:
            for k, f in enumerate(files): await page.evaluate("async ([id, k, u]) => { const b = await (await fetch(u)).blob(); await IDB.put(cKey({id}, k), b); }", [id_, k, b64(f)])
        await page.reload(); await page.wait_for_timeout(7000)
        assert STUDIO["n"] == 0, "off: none made by themselves"; print("1. studio-auto off: none made")
        wanted = await page.evaluate("CLOSET.filter(studioWanted).map((x) => x.id)"); print("   wanted:", wanted); assert wanted == ["ln", "ut"]
        # on: the closet opens and they're made, one at a time
        await page.evaluate("localStorage.setItem('clothes:studio-auto', '\"on\"')")
        await page.click('.idx [data-act="closet"]'); await page.wait_for_timeout(150)
        line = await page.locator('[role="status"]').all_inner_texts(); print("2. while making:", line)
        await page.wait_for_function("!STUDIO_RUN", timeout=15000); await page.wait_for_timeout(500)
        c = await page.evaluate("CLOSET.map((x) => ({id:x.id, photos:x.photos, studio:x.studio, cover:coverN(x)}))"); print("   after:", c, "calls", STUDIO["n"], "files per call", STUDIO["files"])
        ln = c[0]; ut = c[1]
        assert STUDIO["n"] == 2 and ln["studio"] == 2 and ln["cover"] == 2 and ln["photos"] == 3 and ut["studio"] == 1 and ut["cover"] == 1
        assert STUDIO["files"] == [1, 1], "the label isn't used to draw it"
        grid = await page.evaluate("[...document.querySelectorAll('.sv-card img')].map((i) => i.src.startsWith('blob:'))"); assert all(grid)
        await page.screenshot(path=OUT + "s1-closet.png", full_page=True)
        # the piece's page: the AI's photo is marked, and New studio photo replaces it
        await page.click('[data-act="closet-open"][data-v="ln"]'); await page.wait_for_timeout(500)
        assert "AI STUDIO PHOTO" in (await page.inner_text(".pc-gal")).upper() and await page.locator('[data-act="closet-studio"]').count() == 1
        await page.screenshot(path=OUT + "s2-piece.png")
        await page.click('[data-act="closet-studio"]'); await page.wait_for_function("!S.studioNow", timeout=10000); await page.wait_for_timeout(300)
        x = await page.evaluate("CLOSET.find((y) => y.id === 'ln')"); print("3. new studio photo: photos", x["photos"], "studio", x["studio"]); assert x["photos"] == 3 and x["studio"] == 2
        # a shop photo from Claude: one that may show a model stays behind the studio photo; one of the piece alone (pack) wins
        await page.evaluate("(async () => { const it = CLOSET.find((y) => y.id === 'ut'); await addWebPhoto(it, 'https://example.com/ut.jpg'); closetUpdate(it.id, {photos:it.photos, web:it.web, webSrc:['https://example.com/ut.jpg']}); })()"); await page.wait_for_timeout(500)
        cv = await page.evaluate("(() => { const it = CLOSET.find((y) => y.id === 'ut'); return [coverN(it), it.web, it.studio]; })()"); print("4. a shop photo came:", cv); assert cv[0] == cv[2]
        await page.evaluate("(() => { const it = CLOSET.find((y) => y.id === 'ut'); closetUpdate(it.id, {pack:[it.web[0]]}); })()")
        cv = await page.evaluate("(() => { const it = CLOSET.find((y) => y.id === 'ut'); return [coverN(it), it.web, it.studio]; })()"); print("   marked as the piece alone:", cv); assert cv[0] == cv[1][0]
        assert not await page.evaluate("studioWanted(CLOSET.find((y) => y.id === 'ut'))")
        # removing the studio photo: gone, and not made again by itself
        await page.click('[data-act="closet-close"]'); await page.click('[data-act="closet-open"][data-v="ln"]'); await page.wait_for_timeout(300)
        await page.evaluate("closetPhotoDel('ln', 2)"); await page.evaluate("(() => { const m = S.modal; S.modal = null; return m.run(); })()"); await page.wait_for_timeout(300)
        x = await page.evaluate("CLOSET.find((y) => y.id === 'ln')"); print("5. removed:", {k: x.get(k) for k in ["photos", "studio", "studioOff"]}); assert x["photos"] == 2 and x.get("studio") is None and x["studioOff"] and not await page.evaluate("studioWanted(CLOSET.find((y) => y.id === 'ln'))")
        # an error: said on the page, and not tried again for a while
        STUDIO["fail"] = True; n0 = STUDIO["n"]
        await page.evaluate("closetUpdate('ut', {web:[], webSrc:[], pack:[], studio:null, cover:null})")
        await page.evaluate("studioQueue()"); await page.wait_for_function("!STUDIO_RUN", timeout=15000); await page.wait_for_timeout(300)
        x = await page.evaluate("CLOSET.find((y) => y.id === 'ut')"); print("6. the AI busy:", x.get("studioErr"), "calls", STUDIO["n"] - n0); assert "busy" in x["studioErr"] and not await page.evaluate("studioWanted(CLOSET.find((y) => y.id === 'ut'))")
        # a tiny crop (a pair of shoes from a photo of you) goes out big enough for the model
        dims = await page.evaluate("""async () => { const c = document.createElement('canvas'); c.width = 52; c.height = 30; c.getContext('2d').fillRect(0, 0, 52, 30); const b = await new Promise((r) => c.toBlob(r, 'image/jpeg')); const o = await refBlob(b); const i = new Image(); i.src = URL.createObjectURL(o); await i.decode(); return [i.naturalWidth, i.naturalHeight]; }""")
        print("   a 52x30 crop goes out as", dims); assert min(dims) >= 384 and max(dims) <= 1024
        # 1.35.1: his photo goes to the image model with a plain margin around it, so a close photo isn't drawn cut off
        rm = await page.evaluate("""async () => { const c = document.createElement('canvas'); c.width = 600; c.height = 800; const g = c.getContext('2d'); g.fillStyle = '#204080'; g.fillRect(0, 0, 600, 800); const q = await photoCanvas(await refBlob(await roomBlob(await new Promise((r) => c.toBlob(r, 'image/jpeg')))), 2000), at = (x, y) => q.g.getImageData(q.w * x, q.h * y, 1, 1).data[0]; return [q.w, q.h, at(.05, .5), at(.5, .05), at(.95, .95), at(.5, .5), at(.18, .5)]; }""")
        print("   with room:", rm); assert max(rm[:2]) <= 1024 and min(rm[2:5]) > 225 and max(rm[5:]) < 60
        # an older server: no studio photos, no button
        await page.evaluate("AI.health.version = '1.7.0'; S.citem = 'ut'; render()"); await page.wait_for_timeout(200)
        assert await page.locator('[data-act="closet-studio"]').count() == 0 and not await page.evaluate("studioOn()"); print("7. server 1.7.0: off")
        assert not errs, errs; print("OK"); await b.close()
asyncio.run(main())
