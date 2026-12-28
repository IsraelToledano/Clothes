import asyncio, json, sys, re
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); IMG = HERE + "/img/"; OUT = HERE + "/out/"; os.makedirs(OUT, exist_ok=True)
from playwright.async_api import async_playwright
AI = "localStorage.setItem('clothes:ai', JSON.stringify({url:'http://drape-ai.test', code:'x', on:true, health:{ideas:true,images:true,version:'1.4.0'}}));"
calls = []

def ai_route(route):
    req = route.request; path = req.url.split("drape-ai.test")[1].split("?")[0]
    body = {}
    try: body = json.loads(req.post_data or "{}")
    except Exception: pass
    calls.append((path, body))
    if path == "/closet":
        m = body.get("mode")
        assert body.get("photo", "").startswith("data:image/jpeg;base64,")
        if m == "piece": j = {"items": [{"name": "Navy oxford shirt", "type": "Shirts", "kind": "oxford shirt", "colour": "navy", "colours": ["navy"], "pattern": "solid", "fabric": "cotton oxford", "brand": "", "fit": "regular", "details": ["button-down collar", "chest pocket"], "formality": 3, "seasons": ["spring", "autumn"], "box": None}]}
        elif m == "worn": j = {"items": [
            {"name": "Navy crew-neck sweater", "type": "Knitwear", "kind": "crew neck sweater", "colour": "navy", "fabric": "wool", "formality": 3, "box": [0.32, 0.18, 0.68, 0.54]},
            {"name": "Stone chinos", "type": "Trousers", "kind": "chinos", "colour": "stone", "fabric": "cotton twill", "formality": 3, "box": [0.35, 0.52, 0.65, 0.9]},
            {"name": "Brown leather loafers", "type": "Shoes", "kind": "penny loafers", "colour": "brown", "fabric": "leather", "formality": 3, "box": [0.34, 0.87, 0.66, 0.95]}]}
        elif m == "quick": j = {"items": [{"name": "A label", "brand": "Drake's"}], "best": 1, "labels": [1]}
        else: j = {"label": {"brand": "Drake's", "size": "M", "fabric": "100% cotton", "made_in": "England", "care": "Wash at 30"}}
        j.update({"model": "gemma-4-26b-a4b-it", "ms": 3000, "mode": m})
        return route.fulfill(status=200, headers={"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"}, body=json.dumps(j))
    if path == "/find":
        prods = [{"id": "p-x-1", "store": body["stores"][0]["name"], "brand": "Drake's", "title": "Navy Cotton Oxford Button-Down Shirt", "price": 195, "currency": "GBP", "url": "https://" + body["stores"][0]["d"] + "/products/navy-oxford", "image": "https://cdn.shopify.com/s/files/1/x/navy.jpg?width=900", "available": False}]
        return route.fulfill(status=200, headers={"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"}, body=json.dumps({"products": prods, "timing": {}}))
    return route.fulfill(status=200, headers={"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"}, body=json.dumps({"ok": True, "version": "1.4.0", "keywords": [], "avoid": [], "ideas": []}))

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); ctx = await b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, accept_downloads=True); page = await ctx.new_page()
        errs = []; page.on("pageerror", lambda e: errs.append(str(e)))
        await page.route("**/fonts.googleapis.com/**", lambda r: r.abort())
        await page.route("https://cdn.shopify.com/**", lambda r: r.fulfill(status=200, headers={"Content-Type": "image/jpeg"}, body=open(IMG + "loafer.jpg", "rb").read()))
        await page.route("http://drape-ai.test/**", ai_route)
        await page.goto("http://localhost:8000/"); await page.wait_for_timeout(200)
        await page.evaluate(f"() => {{ localStorage.clear(); {AI} }}"); await page.evaluate("indexedDB.deleteDatabase('drape')")
        await page.reload(); await page.wait_for_timeout(500)
        # 1. The closet, from the header
        await page.click('.idx [data-act="closet"]'); await page.wait_for_timeout(300)
        assert await page.evaluate("S.screen") == "closet"
        await page.click('[data-act="closet-ways"]'); await page.wait_for_timeout(200)
        adds = await page.locator(".add-way").all_inner_texts(); print("1. ways to add:", [a.split("\n")[0] for a in adds]); assert len(adds) == 3
        await page.screenshot(path=OUT + "c1-empty.png")
        # 2. A piece from a photo: read, reviewed, a field fixed, added
        async with page.expect_file_chooser() as fc: await page.click('[data-act="closet-add"][data-v="piece"]')
        await (await fc.value).set_files(IMG + "shirt.jpg")
        await page.wait_for_function("S.cadd && S.cadd.state === 'collect' && S.cadd.shots.length === 1 && !S.cadd.busy", timeout=5000); await page.click('[data-act="cadd-read"]')  # 1.24: photos first, then Done
        await page.wait_for_selector('[data-act="closet-save"]', timeout=8000); await page.wait_for_timeout(200)
        name = await page.input_value('[data-cf="name"][data-k="0"]'); typ = await page.input_value('select[data-cf="type"][data-k="0"]'); print("2. read as:", name, "|", typ); assert name == "Navy oxford shirt" and typ == "Shirts"
        await page.fill('[data-cf="size"][data-k="0"]', "M"); await page.press('[data-cf="size"][data-k="0"]', "Tab")
        await page.screenshot(path=OUT + "c2-review.png")
        await page.click('[data-act="closet-save"]'); await page.wait_for_timeout(800)
        cl = await page.evaluate("CLOSET"); assert len(cl) == 1 and cl[0]["size"] == "M" and cl[0]["photos"] == 1 and cl[0]["type"] == "Shirts"
        assert await page.evaluate("IDB.keys().then(k => k.length)") == 1
        assert await page.locator(".sv-grid .c-pend").count() == 1; print("   added, its photo in IndexedDB; the closet shows its name until a catalogue photo comes (1.20)")
        # 3. What I'm wearing: three pieces, each cut out; one unticked
        async with page.expect_file_chooser() as fc: await page.click('[data-act="closet-ways"]'); await page.click('[data-act="closet-add"][data-v="worn"]')
        await (await fc.value).set_files(IMG + "outfit.jpg")
        await page.wait_for_selector('[data-act="closet-save"]', timeout=8000); await page.wait_for_timeout(300)
        srcs = await page.evaluate("S.cadd.items.map(x => x.src.length)"); full = await page.evaluate("S.cadd.photo.url.length"); print("3. found", len(srcs), "pieces; cut-outs", srcs, "of a", full, "photo")
        assert len(srcs) == 3 and all(s < full for s in srcs)
        await page.screenshot(path=OUT + "c3-worn.png")
        await page.click('[data-cf="on"][data-k="2"]'); await page.wait_for_timeout(200)
        btn = await page.inner_text('[data-act="closet-save"]'); assert "add 2 pieces" in btn.lower()
        await page.click('[data-act="closet-save"]'); await page.wait_for_timeout(900)
        cl = await page.evaluate("CLOSET.map(x => [x.name, x.type, x.photos, x.src])"); print("   closet:", cl); assert len(cl) == 3 and cl[0][2] == 2
        # 4. Typed in, with a photo
        await page.click('[data-act="closet-ways"]'); await page.click('[data-act="closet-add"][data-v="manual"]'); await page.wait_for_selector('[data-cf="name"][data-k="0"]')
        await page.fill('[data-cf="name"][data-k="0"]', "Brown suede loafers"); await page.press('[data-cf="name"][data-k="0"]', "Tab")
        await page.select_option('select[data-cf="type"][data-k="0"]', "Shoes"); await page.fill('[data-cf="colour"][data-k="0"]', "brown"); await page.press('[data-cf="colour"][data-k="0"]', "Tab")
        async with page.expect_file_chooser() as fc: await page.click('[data-act="cadd-more"]')
        await (await fc.value).set_files(IMG + "loafer.jpg"); await page.wait_for_timeout(600)
        await page.click('[data-act="closet-save"]'); await page.wait_for_timeout(800)
        cl = await page.evaluate("CLOSET[0]"); print("4. typed:", cl["name"], cl["type"], cl["colour"], "photos", cl["photos"]); assert cl["type"] == "Shoes" and cl["photos"] == 1
        chips = await page.locator('[data-act="closet-group"]').all_inner_texts(); print("   groups:", [c.replace("\n", " ") for c in chips])
        await page.screenshot(path=OUT + "c4-grid.png")
        # 5. Find it online: the catalog and the stores; link one
        sid = await page.evaluate("CLOSET.find(x => x.type === 'Shirts').id")
        await page.click(f'[data-act="closet-open"][data-v="{sid}"]'); await page.wait_for_selector("#ci-t")
        await page.wait_for_timeout(400); assert await page.locator(".ci-pics img").count() >= 1, "the piece's photo in its sheet"
        await page.click('[data-act="closet-find"]'); await page.wait_for_function("S.cfound && S.cfound.state === 'done'", timeout=20000); await page.wait_for_timeout(300)
        f = await page.evaluate("[S.cfound.cat.map(p => p.store + ' | ' + p.title), S.cfound.web.map(p => p.title), S.cfound.searched]"); print("5. catalog:", f[0][:4], "| stores:", f[1], "searched", f[2])
        fc_ = [c for c in calls if c[0] == "/find"][-1][1]; print("   asked the stores:", fc_["q"], [x["d"] for x in fc_["stores"]])
        assert f[0] and f[1] and len(fc_["stores"]) <= 6
        await page.screenshot(path=OUT + "c5-find.png")
        await page.click('[data-act="closet-link"][data-from="cat"][data-v="0"]'); await page.wait_for_timeout(300)
        m = await page.evaluate(f"CLOSET.find(x => x.id === '{sid}').match"); print("   linked:", m["store"], m["title"]); assert m["url"].startswith("https://")
        # 6. Its label, through Add photos (1.35): found by itself; brand, size, fabric. Found online: no "Find it online" any more
        assert await page.locator('[data-act="closet-find"]').count() == 0 and await page.locator('[data-act="closet-label"]').count() == 0
        await page.evaluate("AI.health.version = '1.14.0'")
        async with page.expect_file_chooser() as fc: await page.click('[data-act="closet-more"]')
        await (await fc.value).set_files(IMG + "label.jpg"); await page.wait_for_function(f"CLOSET.find(x => x.id === '{sid}').brand === \"Drake's\"", timeout=8000); await page.wait_for_timeout(300)
        it = await page.evaluate(f"CLOSET.find(x => x.id === '{sid}')"); print("6. after the label:", it["brand"], it["size"], it["fabric"], it["photos"], "photos |", it["notes"].replace("\n", " / ")); assert it["fabric"] == "100% cotton" and it["photos"] == 2 and it["labels"] == [1] and it["newPh"] == []
        await page.evaluate("AI.health.version = '1.4.0'")
        # edit a field in the sheet (no redraw while typing)
        await page.evaluate("S.pcEdit = true; render()"); await page.fill('[data-cf="notes"][data-k="item"]', "Bought in London"); await page.press('[data-cf="notes"][data-k="item"]', "Tab")
        assert (await page.evaluate(f"CLOSET.find(x => x.id === '{sid}').notes")) == "Bought in London"
        await page.click('[data-act="closet-close"]'); await page.wait_for_timeout(300)
        assert await page.evaluate("CLOSET.filter((x) => x.match).length") == 1
        # 7. Backup out, closet emptied, backup in
        async with page.expect_download() as dl: await page.click('[data-act="closet-export"]')
        path = await (await dl.value).path(); data = json.load(open(path)); print("7. backup:", len(data["items"]), "pieces,", len(data["photos"]), "photos,", round(len(open(path).read()) / 1024), "KB")
        assert len(data["items"]) == 4 and len(data["photos"]) == 7
        await page.evaluate("async () => { for (const k of await IDB.keys()) await IDB.del(k); CLOSET = []; save('closet', CLOSET); S.cimg = {}; render(); }")
        await page.set_input_files("#backup-in", path); await page.wait_for_timeout(1200)
        back = await page.evaluate("[CLOSET.length, IDB.keys().then(k => k.length)]"); n_keys = await page.evaluate("IDB.keys().then(k => k.length)"); print("   back in:", back[0], "pieces,", n_keys, "photos"); assert back[0] == 4 and n_keys == 7
        # 8. Remove one
        await page.click(f'[data-act="closet-open"][data-v="{sid}"]'); await page.wait_for_selector("#ci-t")
        await page.click('[data-act="closet-remove"]'); await page.wait_for_selector(".modal"); await page.click('[data-act="modal-ok"]'); await page.wait_for_timeout(400)
        assert await page.evaluate("CLOSET.length") == 3 and await page.evaluate("IDB.keys().then(k => k.length)") == 5; print("8. removed, its photos too")
        # 9. Report
        snap = await page.evaluate("askSnapshot()"); line = [l for l in snap.split("\n") if l.startswith("CLOSET:")][0]; print("9.", line)
        # 10. Another person: their own closet
        await page.click('[data-act="closet-back"]'); await page.wait_for_timeout(300)
        await page.click('.who [data-act="people"]'); await page.fill("#pp-name", "Nadav")
        async with page.expect_navigation(): await page.click('[data-act="person-add"]')
        await page.wait_for_timeout(400)
        assert await page.evaluate("CLOSET.length") == 0; print("10. Nadav's closet is empty; Me's has", len(json.loads(await page.evaluate("localStorage.getItem('clothes:closet')"))))
        # 11. The search still works
        await page.click('[data-act="profile-back"]'); await page.wait_for_timeout(200)
        await page.click('.idx [data-act="discover"]'); await page.wait_for_timeout(200)
        await page.select_option("#cat", "Shirts"); await page.click('[data-act="go"]'); await page.wait_for_selector("#card", timeout=10000)
        print("11. search card:", await page.evaluate("S.current.title"))
        assert not errs, errs
        print("OK")
        await b.close()
asyncio.run(main())
