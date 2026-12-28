# Several photos of one piece: a new piece from front + back + label; more photos on a piece you have;
# make one the main photo, remove one; labels fill in brand/size/fabric; the piece goes back to Claude.
import asyncio, json
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); IMG = HERE + "/img/"; OUT = HERE + "/out/"; os.makedirs(OUT, exist_ok=True)
from playwright.async_api import async_playwright
H = {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"}
calls = []
def ai(route):
    r = route.request
    if "/closet" in r.url:
        body = json.loads(r.post_data or "{}"); calls.append(body.get("mode"))
        if body.get("mode") == "quick": return route.fulfill(status=200, headers=H, body=json.dumps({"items": [{"name": "x"}], "best": 1, "labels": [1]}))
        if body.get("mode") == "label":
            # the photo's colour tells this mock which photo it is: the label one is a real label, the back says nothing
            return route.fulfill(status=200, headers=H, body=json.dumps({"label": {"brand": "UNIQLO", "size": "S", "fabric": "100% linen", "made_in": "China", "care": ""} }))
        return route.fulfill(status=200, headers=H, body=json.dumps({"items": [{"name": "Navy linen trousers", "type": "Trousers", "kind": "trousers", "colour": "navy", "fabric": "linen"}], "model": "t", "ms": 5}))
    if "/backup" in r.url: return route.fulfill(status=200, headers=H, body='{"ok":true,"bytes":10,"items":1}')
    if "/inbox" in r.url: return route.fulfill(status=200, headers=H, body='{"updates":[]}')
    return route.fulfill(status=200, headers=H, body=json.dumps({"ok": True, "version": "1.6.1"}))
MK = """async (name, col) => { const c = document.createElement('canvas'); c.width = 600; c.height = 800; const g = c.getContext('2d'); g.fillStyle = col; g.fillRect(0, 0, 600, 800); g.fillStyle = '#fff'; g.font = '60px sans-serif'; g.fillText(name, 50, 400);
  const b = await new Promise((r) => c.toBlob(r, 'image/jpeg', 0.9)); return new File([b], name + '.jpg', {type:'image/jpeg'}); }"""
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); page = await b.new_page(viewport={"width": 390, "height": 844}); errs = []; page.on("pageerror", lambda e: errs.append(str(e)))
        await page.route("**/fonts.googleapis.com/**", lambda r: r.abort()); await page.route("http://drape-ai.test/**", ai)
        await page.goto("http://localhost:8000/"); await page.wait_for_timeout(200)
        await page.evaluate("""() => { localStorage.clear(); localStorage.setItem('clothes:ai', JSON.stringify({url:'http://drape-ai.test', code:'x', on:true, health:{version:'1.6.1'}}));
          localStorage.setItem('clothes:closet', JSON.stringify([{id:'uq', name:'UNIQLO tee', type:'T-shirts', colour:'navy', brand:'UNIQLO', size:'S', photos:0, claude:'done'}])); }""")
        await page.reload(); await page.wait_for_timeout(500)
        await page.click('.idx [data-act="closet"]'); await page.wait_for_timeout(300)
        # the button asks for several photos
        await page.evaluate("window.__pick = []; CLOSET_IN.click = () => window.__pick.push([CLOSET_IN.dataset.mode, CLOSET_IN.multiple]); 0")
        await page.click('[data-act="closet-ways"]'); await page.click('[data-act="closet-add"][data-v="piece"]'); await page.wait_for_timeout(200); print("1. A piece asks for:", await page.evaluate("__pick"))
        assert await page.evaluate("__pick") == [["piece", True]]
        # a new piece from three photos: front, back, label
        calls.clear()
        await page.evaluate(f"(async () => {{ const mk = {MK}; await caddCollect([await mk('front', '#223'), await mk('back', '#334'), await mk('LABEL', '#eee')]); await caddRead(); }})()"); await page.wait_for_timeout(400)
        it = await page.evaluate("({n:S.cadd.items.length, extra:S.cadd.extra.length, brand:S.cadd.items[0].brand, size:S.cadd.items[0].size, fabric:S.cadd.items[0].fabric, notes:S.cadd.items[0].notes})"); print("   review:", it, "calls:", calls)
        assert it["n"] == 1 and it["extra"] == 2 and it["brand"] == "" and calls == ["piece"]
        assert "+ 2 more photos of it, kept with it" in await page.inner_text(".sheet")
        await page.screenshot(path=OUT + "m1-review.png")
        await page.click('button[data-act="closet-save"]'); await page.wait_for_timeout(500)
        new = await page.evaluate("CLOSET[0]"); print("   saved:", new["name"], "photos", new["photos"]); assert new["photos"] == 3 and new["name"] == "Navy linen trousers"
        # more photos on a piece Claude has done: two at once
        await page.click('[data-act="closet-open"][data-v="uq"]'); await page.wait_for_timeout(300)
        await page.evaluate("__pick = []"); await page.click('[data-act="closet-more"]'); assert await page.evaluate("__pick[0]") == ["more", True]
        calls.clear()
        await page.evaluate(f"(async () => {{ const mk = {MK}; const it = CLOSET.find((x) => x.id === 'uq'); await closetAddPhotos(it, [await mk('A', '#a33'), await mk('B', '#3a3'), await mk('C', '#33a')]); }})()"); await page.wait_for_timeout(500)
        u = await page.evaluate("CLOSET.find((x) => x.id === 'uq')"); print("2. after 3 photos:", {k: u.get(k) for k in ["photos", "claude", "brand", "size", "fabric"]}, "calls", calls)
        assert u["photos"] == 3 and u["claude"] == "" and calls == [] and u["brand"] == "UNIQLO" and not u.get("fabric")
        # 1.35: a label among the photos is found and read (and one with no label in it changes nothing)
        assert u["newPh"] == [0, 1, 2] or u["newPh"] == [1, 2], u["newPh"]; await page.evaluate("closetUpdate('uq', {newPh:[]}); AI.health.version = '1.14.0'")
        await page.evaluate(f"(async () => {{ const mk = {MK}; await closetAddPhotos(CLOSET.find((x) => x.id === 'uq'), [await mk('LABEL', '#eee')]); }})()"); await page.wait_for_timeout(300)
        u2 = await page.evaluate("CLOSET.find((x) => x.id === 'uq')"); print("   + a label photo:", {k: u2.get(k) for k in ["photos", "brand", "size", "fabric", "notes"]}, calls); assert calls == ["quick", "label"] and u2["fabric"] == "100% linen" and u2["photos"] == 4
        await page.evaluate("labelPatch(CLOSET[0], [{seen:false, brand:'Made Up'}])") ; assert await page.evaluate("JSON.stringify(labelPatch(CLOSET[0], [{seen:false, brand:'Made Up', size:'L'}])) === '{}'")
        await page.evaluate("closetPhotoDel('uq', 3)"); await page.wait_for_timeout(100); await page.evaluate("(() => { const m = S.modal; S.modal = null; return m.run(); })()"); await page.wait_for_timeout(300)
        pend = await page.evaluate("claudePending().map((x) => x.id)"); assert "uq" in pend
        t = await page.evaluate("claudeTask()"); P = json.loads(t.split("PIECES: ")[1]); q = [x for x in P if x["id"] == "uq"][0]; print("   in Claude's report: 1 +", len(q["more_photos"]), "more"); assert len(q["more_photos"]) == 2
        await page.wait_for_timeout(300); assert await page.locator(".ci-pics .web-ph[data-act='cphoto-open']").count() == 3
        await page.screenshot(path=OUT + "m2-piece.png")
        # what each photo is (by its colour)
        col = """async (n) => { const b = await IDB.get(cKey(CLOSET.find((x) => x.id === 'uq'), n)); const u = URL.createObjectURL(b); const i = new Image(); i.src = u; await i.decode(); const c = document.createElement('canvas'); c.width = 4; c.height = 4; const g = c.getContext('2d'); g.drawImage(i, 0, 0, 4, 4); const d = g.getImageData(0, 0, 1, 1).data; return d[0] > d[1] && d[0] > d[2] ? 'A' : d[1] > d[2] ? 'B' : 'C'; }"""
        order = lambda: page.evaluate(f"(async () => {{ const f = {col}; const out = []; for (let n = 0; n < CLOSET.find((x) => x.id === 'uq').photos; n++) out.push(await f(n)); return out.join(''); }})()")
        print("   order:", await order())
        # make the third the main photo
        await page.click(".ci-pics .web-ph[data-n='2']"); await page.wait_for_timeout(200)
        assert "Make it the main photo" in await page.inner_text(".lightbox"); await page.screenshot(path=OUT + "m3-lightbox.png")
        await page.click('[data-act="cphoto-main"]'); await page.wait_for_timeout(400); o = await order(); cv = await page.evaluate("coverN(CLOSET.find((x) => x.id === 'uq'))"); print("3. main photo C: order", o, "main", cv); assert o == "ABC" and cv == 2
        # the main photo's lightbox says so; remove the middle one
        await page.click(".ci-pics .web-ph[data-n='2']"); await page.wait_for_timeout(200); assert "The main photo" in await page.inner_text(".lightbox")
        await page.click('[data-act="lightbox-close"]'); await page.wait_for_timeout(100)
        await page.click(".ci-pics .web-ph[data-n='1']"); await page.wait_for_timeout(200); await page.click('[data-act="cphoto-del"]'); await page.wait_for_timeout(200)
        assert await page.evaluate("!!S.modal"); await page.evaluate("(() => { const m = S.modal; S.modal = null; return m.run(); })()"); await page.wait_for_timeout(400)
        o = await order(); n = await page.evaluate("CLOSET.find((x) => x.id === 'uq').photos"); cv = await page.evaluate("coverN(CLOSET.find((x) => x.id === 'uq'))"); print("4. after removing B:", o, n, "main", cv); assert o == "AC" and n == 2 and cv == 1
        assert await page.evaluate("IDB.get(cKey(CLOSET.find((x) => x.id === 'uq'), 2)).then((b) => !b)")
        assert await page.locator(".ci-pics .web-ph[data-act='cphoto-open']").count() == 2
        # web photos still open a plain lightbox
        await page.evaluate("S.lightbox = 'x'; S.lbOwn = null; render()"); assert await page.locator(".lb-acts").count() == 0
        assert not errs, errs; print("OK"); await b.close()
asyncio.run(main())
