import asyncio, json, base64, gzip
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); IMG = HERE + "/img/"; OUT = HERE + "/out/"; os.makedirs(OUT, exist_ok=True)
from playwright.async_api import async_playwright
AI = "localStorage.setItem('clothes:ai', JSON.stringify({url:'http://drape-ai.test', code:'x', on:true, health:{ideas:true,images:true,version:'1.5.0'}}));"
calls, store = [], {}
JPG = open(IMG + "loafer.jpg", "rb").read()
H = {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"}

def ai_route(route):
    req = route.request; path = req.url.split("drape-ai.test")[1].split("?")[0]; q = req.url.split("?")[1] if "?" in req.url else ""
    calls.append((req.method, path, q, req.headers.get("x-drape-code")))
    if path == "/backup" and req.method == "PUT":
        store["latest"] = req.post_data_buffer; return route.fulfill(status=200, headers=H, body=json.dumps({"ok": True, "bytes": len(req.post_data_buffer), "items": 1, "at": "2026-11-26T08:00:00Z"}))
    if path == "/backups": return route.fulfill(status=200, headers=H, body=json.dumps({"backups": [{"key": "latest", "at": "2026-11-26T08:00:00Z", "bytes": len(store.get("latest", b"")), "items": 1}]}))
    if path == "/backup": return route.fulfill(status=200, headers=H, body=store["latest"])
    if path == "/img":
        if "blocked" in req.url: return route.fulfill(status=502, headers=H, body=json.dumps({"error": "The photo didn't load (403)"}))
        return route.fulfill(status=200, headers={"Content-Type": "image/jpeg", "Access-Control-Allow-Origin": "*"}, body=JPG)
    if path == "/tryon":
        body = req.post_data_buffer; calls.append(("files", body.count(b'name="garment_files"'), body.count(b'name="garments"')))
        return route.fulfill(status=200, headers=H, body=json.dumps({"image": base64.b64encode(JPG).decode(), "type": "image/jpeg", "ms": 4000}))
    if path == "/closet":
        b = json.loads(req.post_data); j = {"items": [{"name": "Grey New Balance sneakers", "type": "Shoes", "kind": "sneakers", "colour": "grey", "fabric": "suede and mesh", "brand": "New Balance", "formality": 2}], "model": "gemma", "ms": 2000, "mode": b["mode"]}
        return route.fulfill(status=200, headers=H, body=json.dumps(j))
    return route.fulfill(status=200, headers=H, body=json.dumps({"ok": True, "version": "1.5.0", "keywords": [], "ideas": []}))

async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); ctx = await b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
        await ctx.grant_permissions(["clipboard-read", "clipboard-write"], origin="http://localhost:8000")
        page = await ctx.new_page()
        errs = []; page.on("pageerror", lambda e: errs.append(str(e)))
        await page.route("**/fonts.googleapis.com/**", lambda r: r.abort())
        await page.route("https://cdn.shopify.com/**", lambda r: r.fulfill(status=200, headers={"Content-Type": "image/jpeg"}, body=JPG))
        await page.route("https://nb.example/**", lambda r: r.fulfill(status=200, headers={"Content-Type": "image/jpeg"}, body=JPG))
        await page.route("http://drape-ai.test/**", ai_route)
        await page.goto("http://localhost:8000/"); await page.wait_for_timeout(200)
        await page.evaluate(f"() => {{ localStorage.clear(); {AI} }}"); await page.evaluate("indexedDB.deleteDatabase('drape')")
        await page.reload(); await page.wait_for_timeout(500)
        await page.click('.idx [data-act="closet"]'); await page.wait_for_timeout(300)
        line = await page.inner_text('[aria-label="Backup"] p'); print("1. backup line:", line)
        # a shoe from a photo
        async with page.expect_file_chooser() as fc: await page.click('[data-act="closet-ways"]'); await page.click('[data-act="closet-add"][data-v="piece"]')
        await (await fc.value).set_files(IMG + "loafer.jpg"); await page.wait_for_function("S.cadd && S.cadd.shots.length === 1 && !S.cadd.busy", timeout=5000); await page.click('[data-act="cadd-read"]')
        await page.wait_for_selector('[data-act="closet-save"]', timeout=8000)
        await page.fill('[data-cf="size"][data-k="0"]', "44"); await page.press('[data-cf="size"][data-k="0"]', "Tab")
        await page.click('[data-act="closet-save"]'); await page.wait_for_timeout(800)
        assert await page.evaluate("CLOUD.dirty") is True
        await page.click('[data-act="cloud-now"]'); await page.wait_for_function("CLOUD.at > 0 && !S.cloudBusy", timeout=8000); await page.wait_for_timeout(200)
        put = [c for c in calls if c[0] == "PUT"][-1]; d = json.loads(gzip.decompress(store["latest"])); print("2. backed up:", put[2], "| code header:", put[3], "| items", len(d["items"]), "photos", len(d["photos"]), "| more:", sorted(d["more"].keys()))
        assert put[3] == "x" and "person=Me" in put[2] and "daily=1" in put[2] and len(d["items"]) == 1 and len(d["photos"]) == 1
        line = await page.inner_text('[aria-label="Backup"] p'); print("   line:", line); assert "backed up just now" in line
        # 3. Mark it for Claude: the report carries the task with a small photo
        iid = await page.evaluate("CLOSET[0].id")
        await page.click(f'[data-act="closet-open"][data-v="{iid}"]'); await page.wait_for_selector("#ci-t")
        assert "Claude" not in await page.inner_text(".sheet") and await page.locator("#askFab").count() == 1, "1.35: sending is the round button, not on the piece's page"
        await page.wait_for_function("S.claudeTask && S.claudeTask.includes('PIECES')", timeout=5000)
        snap = await page.evaluate("askSnapshot()"); task = [l for l in snap.split("\n") if l.startswith("PIECES:")][0]
        pieces = json.loads(task[len("PIECES: "):]); print("3. report task:", pieces[0]["name"], pieces[0]["brand"], pieces[0]["size"], "| photo", len(pieces[0]["photo"]), "chars")
        assert pieces[0]["photo"].startswith("data:image/jpeg;base64,") and "CLAUDE TASK" in snap
        await page.click('[data-act="closet-close"]'); await page.wait_for_timeout(200)
        assert await page.locator(".c-care-row").count() == 1
        await page.screenshot(path=OUT + "d1-closet.png")
        # 4. Claude's answer, pasted
        upd = {"kind": "drape-closet-update", "packshots": True, "person": "Me", "items": [{"id": iid, "set": {"name": "New Balance 990v6 Grey", "brand": "New Balance", "model": "990v6 (M990GL6)", "colour": "grey", "fabric": "pigskin suede and mesh", "details": ["ENCAP midsole", "made in USA"]}, "info": "The sixth 990, released in 2022; made in the USA.", "links": [{"title": "New Balance", "url": "https://www.newbalance.com/pd/made-in-usa-990v6/M990V6-40366.html"}], "photos": ["https://nb.example/990v6-side.jpg", "https://nb.example/990v6-top.jpg", "https://nb.example/blocked-1.jpg"]}]}
        await page.evaluate("(t) => navigator.clipboard.writeText(t)", "Here you go:\n```json\n" + json.dumps(upd) + "\n```")
        await page.evaluate("navigator.clipboard.readText().then(claudePaste)"); await page.wait_for_selector('[data-act="claude-apply"]', timeout=4000); await page.wait_for_timeout(300)
        diff = await page.locator(".cu-diff li").all_inner_texts(); print("4. update shows:", [x.replace("\n", " ") for x in diff])
        await page.screenshot(path=OUT + "d2-update.png")
        await page.click('[data-act="claude-apply"]'); await page.wait_for_function("!S.cupd", timeout=8000); await page.wait_for_timeout(500)
        it = await page.evaluate(f"CLOSET.find(x => x.id === '{iid}')"); print("   now:", it["name"], "|", it["model"], "| photos", it["photos"], "web", it.get("web"), "| claude", it["claude"], "| size kept:", it["size"])
        assert it["model"].startswith("990v6") and it["photos"] == 3 and it["web"] == [1, 2] and it["size"] == "44" and it["claude"] == "done"
        assert len(it["webPhotos"]) == 3 and "403" in it["webErr"]
        # the grid: Claude's mark and the model
        brand = await page.inner_text(".sv-grid .sv-b"); cov = await page.evaluate(f"coverN(CLOSET.find(x => x.id === '{iid}'))"); print("   grid:", brand, "| main photo", cov, "(the first packshot kept)"); assert cov == 1
        await page.click(f'[data-act="closet-open"][data-v="{iid}"]'); await page.wait_for_selector("#ci-t"); await page.wait_for_timeout(500)
        assert await page.locator(".pc-gal img").count() == 3 and await page.locator(".pc-web img").count() == 1; await page.screenshot(path=OUT + "d3-item.png")
        ab = await page.locator(".about-it").bounding_box(); fld = await page.locator('details.pc-edit').bounding_box(); print("   About it at", round(ab["y"]), "above the fields at", round(fld["y"])); assert ab["y"] < fld["y"]
        assert await page.locator(".about-it a").count() == 0; await page.click('[data-act="closet-about"]'); assert await page.locator(".about-it a").count() == 1 and await page.locator(".about-it li").count() == 2; about = await page.inner_text(".about-it"); model = await page.inner_text(".pc-model"); assert "990v6 (M990GL6)" in model and "sixth 990" in about
        await page.click('.pc-web button'); await page.wait_for_selector(".lightbox"); assert "Make it the main photo" in await page.inner_text(".lightbox"); await page.screenshot(path=OUT + "d3b-lightbox.png")
        await page.click(".lightbox"); await page.wait_for_timeout(200); assert await page.locator(".lightbox").count() == 0
        print("   pending", await page.evaluate("claudePending().map((x) => x.id)"), "send buttons", await page.locator('.c-care [data-act="ask-report"]').count()); assert await page.evaluate("claudePending().length") == 0 and await page.locator('.c-care [data-act="ask-report"]').count() == 0
        await page.click("#askFab"); await page.wait_for_timeout(1500)
        assert await page.evaluate("claudePending().map(x => x.id)") == [iid]; print("   done, then 'Improve again' puts it back in line")
        # thirteen pieces: all in one report (1.30)
        task = await page.evaluate("async () => { for (let k = 0; k < 12; k++) CLOSET.push({id:'z' + k, name:'Piece ' + k, type:'Shirts', photos:0}); const t = await claudeTask(); CLOSET = CLOSET.filter(x => !x.id.startsWith('z')); return t; }")
        n = len(json.loads(task.split("PIECES: ")[1].strip())); print("   13 waiting:", n, "in this report"); assert n == 13 and "more come in the next report" not in task
        await page.click('[data-act="closet-close"]'); await page.wait_for_timeout(200)
        await page.click(f'[data-act="closet-open"][data-v="{iid}"]'); await page.wait_for_selector("#ci-t")
        # 5. Try it on: needs a photo of you; the store's photos of it go to the try-on
        await page.click('[data-act="closet-close"]'); await page.wait_for_timeout(200)
        await page.set_input_files("#photo-in", IMG + "outfit.jpg"); await page.wait_for_timeout(800)
        await page.click(f'[data-act="closet-open"][data-v="{iid}"]'); await page.wait_for_selector('[data-act="closet-tryon"]')
        await page.click('[data-act="closet-tryon"]'); await page.wait_for_function("S.tryon && S.tryon.state === 'ok'", timeout=8000)
        f = [c for c in calls if c[0] == "files"][-1]; print("5. try-on sent", f[1], "photos of the piece,", f[2], "store addresses"); assert f[1] == 2 and f[2] == 0
        await page.screenshot(path=OUT + "d4-tryon.png")
        await page.click('[data-act="tryon-close"]'); await page.wait_for_timeout(200)
        # 6. Lose the closet, bring it back from the cloud
        await page.click('[data-act="cloud-now"]'); await page.wait_for_timeout(800)
        await page.evaluate("async () => { for (const k of await IDB.keys()) await IDB.del(k); CLOSET = []; save('closet', CLOSET); S.cimg = {}; render(); }")
        await page.click('[data-act="cloud-list"]'); await page.wait_for_selector('[data-act="cloud-restore"]', timeout=4000)
        print("6. in the cloud:", await page.inner_text(".cl-list"))
        await page.click('[data-act="cloud-restore"][data-v="latest"]'); await page.wait_for_timeout(1200)
        back = await page.evaluate("[CLOSET.length, CLOSET[0] && CLOSET[0].model, CLOSET[0] && CLOSET[0].photos]"); keys = await page.evaluate("IDB.keys().then(k => k.length)")
        print("   back:", back, "photos in IndexedDB", keys); assert back[0] == 1 and back[1].startswith("990v6") and keys == 3
        # 7. a file update works too, and the report says where the backup is
        snap = await page.evaluate("askSnapshot()"); print("7.", [l for l in snap.split("\n") if l.startswith("CLOUD:")][0])
        assert not errs, errs
        print("OK")
        await b.close()
asyncio.run(main())
