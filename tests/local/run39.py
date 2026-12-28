# 1.24 Adding a piece: its photos first (add, remove, add more; nothing read yet), Done reads them all at once as
# a numbered contact sheet (/closet mode "quick"): brand, size, what it is, the best photo for the main one, which are
# labels. The job survives a reload. The sheet has the button that sends the screen to Claude. A piece from before
# with little known is read again from its own photos; Claude's update for it, known by what it is ("match"),
# waits until it fits. An older server gets the sheet in "piece" mode.
import asyncio, json, base64
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); IMG = HERE + "/img/"; OUT = HERE + "/out/"; os.makedirs(OUT, exist_ok=True)
from playwright.async_api import async_playwright
from fonts import use_fonts
H = {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"}
SEEN = {"closet": [], "inbox": 0, "deleted": []}
VER = {"v": "1.11.0"}
INBOX = {"updates": [{"key": "k1", "body": {"kind": "drape-closet-update", "packshots": True, "person": "Me", "items": [
    {"match": {"brand": "nike", "types": ["Jackets", "Coats"]}, "set": {"name": "Nike Windrunner jacket", "model": "Sportswear Windrunner", "fabric": "polyester, mesh lining", "pattern": "colour-block"},
     "info": "The classic Windrunner, in blue, teal and navy.", "links": [{"title": "Nike Windrunner", "url": "https://www.nike.com/t/x"}], "photos": []}]}}]}
POLO = {"kind": "drape-closet-update", "packshots": True, "person": "Me", "items": [{"match": {"or": [{"adding": True}, {"brand": "polo", "types": ["Shoes"]}]},
    "set": {"name": "Polo Ralph Lauren Train 89 Harris Tweed sneakers", "brand": "Polo Ralph Lauren", "model": "Train 89 Harris Tweed", "colour": "brown herringbone and navy", "type": "Shoes", "kind": "sneakers", "formality": 2},
    "info": "Polo's '70s-inspired runner in Harris Tweed.", "links": [{"title": "Train 89", "url": "https://www.ralphlauren.com/x"}], "photos": []}]}
def ai(route):
    r = route.request
    if "/closet" in r.url:
        b = json.loads(r.post_data or "{}"); import io
        if len(b["photo"]) - b["photo"].index(",") - 1 > 400000: SEEN["closet"].append(("too big", len(b["photo"]))); return route.fulfill(status=413, headers=H, body=json.dumps({"error": "The photo is too big (make it smaller than 512 px)"}))
        from PIL import Image
        im = Image.open(io.BytesIO(base64.b64decode(b["photo"].split(",", 1)[1]))); SEEN["closet"].append((b["mode"], im.size))
        if b["mode"] == "quick":
            return route.fulfill(status=200, headers=H, body=json.dumps({"items": [{"name": "Blue colour-block hooded jacket", "type": "Jackets", "kind": "windbreaker", "colour": "blue", "colours": ["blue", "teal", "navy"], "brand": "Nike", "size": "S", "formality": 1}], "best": 2, "labels": [1], "model": "gemma"}))
        return route.fulfill(status=200, headers=H, body=json.dumps({"items": [{"name": "Jacket", "type": "Jackets", "kind": "jacket", "colour": "blue"}], "model": "gemma"}))
    if "/inbox" in r.url:
        if r.method == "DELETE": SEEN["deleted"].append(r.url); INBOX["updates"] = []; return route.fulfill(status=200, headers=H, body='{"ok":true}')
        SEEN["inbox"] += 1; return route.fulfill(status=200, headers=H, body=json.dumps(INBOX))
    if "/outfits" in r.url: return route.fulfill(status=200, headers=H, body='{"looks":[]}')
    if "/backup" in r.url: return route.fulfill(status=200, headers=H, body='{"ok":true}')
    return route.fulfill(status=200, headers=H, body=json.dumps({"ok": True, "version": VER["v"]}))
def b64(p): return "data:image/jpeg;base64," + base64.b64encode(open(p, "rb").read()).decode()
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); ctx = await b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
        page = await ctx.new_page(); errs = []; page.on("pageerror", lambda e: errs.append(str(e)))
        await use_fonts(page); await page.route("http://drape-ai.test/**", ai)
        await page.goto("http://localhost:8000/"); await page.wait_for_timeout(200)
        # an old piece with little known (no name, no type), two photos of its own: the label first
        await page.evaluate("""() => { localStorage.clear(); localStorage.setItem('clothes:ai', JSON.stringify({url:'http://drape-ai.test', code:'x', on:true, health:{version:'1.11.0'}})); localStorage.setItem('clothes:studio-auto', '"off"');
          localStorage.setItem('clothes:closet', JSON.stringify([{id:'old1', at:1, name:'', type:'', photos:2}])); }""")
        for k, f in enumerate(["label.jpg", "worn-navy-shirt.jpg"]): await page.evaluate("async ([n, u]) => { const b = await (await fetch(u)).blob(); await IDB.put(cKey({id:'old1'}, n), b); }", [k, b64(IMG + f)])
        await page.reload()
        # 1. the old piece is read again from its own photos; the update Claude sent for it by what it is waits, then fits
        await page.wait_for_function("CLOSET[0].quick > 0 && CLOSET[0].claude === 'done'", timeout=15000); await page.wait_for_timeout(300)
        it = await page.evaluate("CLOSET[0]"); print("1. old piece:", {k: it.get(k) for k in ("name", "type", "brand", "size", "labels", "cover", "model", "claude")}, "| reads:", SEEN["closet"])
        assert it["brand"] == "Nike" and it["size"] == "S" and it["type"] == "Jackets" and it["labels"] == [0] and it["cover"] == 1 and it["model"] == "Sportswear Windrunner" and it["name"] == "Nike Windrunner jacket"
        assert SEEN["closet"][0][0] == "quick" and SEEN["closet"][0][1] == (1120, 560) and SEEN["deleted"] and await page.evaluate("CWAIT.length") == 0
        # 2. a new piece: photos first, nothing read until Done
        n0 = len(SEEN["closet"])
        await page.click('.idx [data-act="closet"]'); await page.click('[data-act="closet-ways"]')
        async with page.expect_file_chooser() as fc: await page.click('[data-act="closet-add"][data-v="piece"]')
        await (await fc.value).set_files([IMG + "label.jpg", IMG + "prod/navy-shirt.jpg"]); await page.wait_for_function("S.cadd && S.cadd.shots.length === 2 && !S.cadd.busy", timeout=5000)
        async with page.expect_file_chooser() as fc: await page.click('[data-act="cadd-add"]')
        await (await fc.value).set_files([IMG + "shirt.jpg", IMG + "loafer.jpg"]); await page.wait_for_function("S.cadd.shots.length === 4 && !S.cadd.busy", timeout=5000)
        await page.click('[data-act="cadd-shot-del"][data-v="3"]'); await page.wait_for_timeout(150)
        print("2. collected:", await page.evaluate("[S.cadd.state, S.cadd.shots.length]"), "| reads so far:", len(SEEN["closet"]) - n0); assert len(SEEN["closet"]) == n0 and await page.evaluate("S.cadd.shots.length") == 3
        assert await page.evaluate("(() => { const r = askFab.getBoundingClientRect(); return document.elementFromPoint(r.left + 26, r.top + 26).closest('#askFab') === askFab; })()"), "the send-to-Claude button is over the sheet"
        rep = await page.evaluate("askFiles().then((f) => f[f.length - 1].text()).then((t) => { const m = JSON.parse(t.split('META: ')[1].split('\\n')[0]); return [m.adding.state, m.adding.photos.length]; })")
        print("   report while adding:", rep); assert rep == ["collect", 3]
        await page.screenshot(path=OUT + "a1-collect.png")
        # 3. it survives a reload
        await page.wait_for_timeout(400); await page.reload(); await page.wait_for_function("S.cadd && S.cadd.shots.length === 3", timeout=5000)
        print("3. after a reload:", await page.evaluate("[S.cadd.state, S.cadd.shots.length]"))
        # 4. Done: one read of all three, the best one is the main photo, the label is marked
        await page.click('[data-act="cadd-read"]'); await page.wait_for_function("S.cadd && S.cadd.state === 'review'", timeout=8000); await page.wait_for_timeout(200)
        j = await page.evaluate("({note:S.cadd.note, err:S.cadd.err, labelsAt:S.cadd.labelsAt, src:S.cadd.items[0].src === S.cadd.shots[1], extra:S.cadd.extra.length, brand:S.cadd.items[0].brand, size:S.cadd.items[0].size})")
        print("4. read:", SEEN["closet"][-1], j); assert SEEN["closet"][-1][0] == "quick" and SEEN["closet"][-1][1] == (1120, 1120) and len(SEEN["closet"]) == n0 + 1
        assert j["src"] and j["labelsAt"] == [1] and j["brand"] == "Nike" and j["size"] == "S" and j["note"].startswith("Read from the photos: Nike, size S, blue, windbreaker")
        await page.screenshot(path=OUT + "a2-review.png")
        await page.click('[data-act="closet-save"]'); await page.wait_for_timeout(500)
        new = await page.evaluate("CLOSET[0]"); print("   added:", {k: new.get(k) for k in ("name", "brand", "size", "photos", "labels", "quick")}); assert new["photos"] == 3 and new["labels"] == [1] and new["quick"] > 0
        assert await page.evaluate("IDB.get(CADD_KEY())") is None
        # 5. an older server: the sheet goes in "piece" mode
        VER["v"] = "1.10.0"; await page.evaluate("AI.health.version = '1.10.0'")
        await page.evaluate("S.cadd = {mode:'piece', state:'collect', shots:[], items:[blankPiece()], at:Date.now()}; render()")
        async with page.expect_file_chooser() as fc: await page.click('[data-act="cadd-add"]')
        await (await fc.value).set_files([IMG + "shirt.jpg"]); await page.wait_for_function("S.cadd.shots.length === 1 && !S.cadd.busy", timeout=5000)
        await page.click('[data-act="cadd-read"]'); await page.wait_for_function("S.cadd.state === 'review'", timeout=8000)
        print("5. older server:", SEEN["closet"][-1]); assert SEEN["closet"][-1][0] == "piece" and await page.evaluate("S.cadd.items[0].name") == "Jacket"
        # 6. a read that failed is tried again after six hours, not before
        w = await page.evaluate("[quickWanted({name:'', type:'', photos:2, quick:-Date.now()}), quickWanted({name:'', type:'', photos:2, quick:-(Date.now() - 7 * 3600e3)}), quickWanted({name:'', type:'', photos:2, quick:Date.now()})]")
        print("6. after a failed read: now", w[0], "| 7 h later", w[1], "| done", w[2]); assert w == [False, True, False]
        # 7. big, detailed photos: the sheet is made to fit what the server takes (it never sees one too big)
        os.system("cp /tmp/noise.jpg " + OUT + "noise.jpg")
        VER["v"] = "1.11.0"; await page.evaluate("AI.health.version = '1.11.0'")
        await page.evaluate("S.cadd = {mode:'piece', state:'collect', shots:[], items:[blankPiece()], at:Date.now()}; render()")
        async with page.expect_file_chooser() as fc: await page.click('[data-act="cadd-add"]')
        await (await fc.value).set_files([OUT + "noise.jpg", OUT + "noise.jpg", OUT + "noise.jpg"]); await page.wait_for_function("S.cadd.shots.length === 3 && !S.cadd.busy", timeout=15000)
        await page.click('[data-act="cadd-read"]'); await page.wait_for_function("S.cadd.state === 'review'", timeout=15000)
        print("7. big photos:", SEEN["closet"][-1], "| err:", await page.evaluate("S.cadd.err")); assert SEEN["closet"][-1][0] == "quick" and not await page.evaluate("S.cadd.err")
        rb = await page.evaluate("(async () => { const b = await (await fetch('/tests/local/out/noise.jpg')).blob(); const r = await refBlob(b); return [b.size, r.size]; })()"); print("   studio reference:", rb); assert rb[1] < 400000
        # 8. Claude fills in the piece being added (its update names it as "the piece you're adding"), the rest goes on it once added
        await page.evaluate("S.cadd = {mode:'piece', state:'collect', shots:[], items:[blankPiece()], at:Date.now()}; render()")
        async with page.expect_file_chooser() as fc: await page.click('[data-act="cadd-add"]')
        await (await fc.value).set_files([IMG + "loafer.jpg", IMG + "label.jpg"]); await page.wait_for_function("S.cadd.shots.length === 2 && !S.cadd.busy", timeout=5000)
        INBOX["updates"] = [{"key": "k2", "body": POLO}]
        await page.evaluate("inboxOnce()"); await page.wait_for_function("S.cadd.state === 'review' && S.cadd.items[0].brand", timeout=5000)
        f = await page.evaluate("[S.cadd.items[0].name, S.cadd.items[0].brand, S.cadd.items[0].type, S.cadd.note]"); print("8. filled by Claude:", f)
        assert f[1] == "Polo Ralph Lauren" and f[2] == "Shoes" and "Claude filled this in" in f[3] and await page.evaluate("CWAIT.length") == 0
        await page.screenshot(path=OUT + "a3-claude-filled.png")
        await page.click('[data-act="closet-save"]'); await page.wait_for_timeout(800)
        it = await page.evaluate("CLOSET[0]"); print("   added:", {k: it.get(k) for k in ("name", "brand", "model", "claude", "info")}); assert it["model"] == "Train 89 Harris Tweed" and it["claude"] == "done" and it["info"].startswith("Polo's")
        # 9. the same update when nothing is being added: it waits, then fits the Polo piece once one is in the closet
        INBOX["updates"] = [{"key": "k3", "body": POLO}]; await page.evaluate("CLOSET = CLOSET.filter((x) => x.brand !== 'Polo Ralph Lauren'); save('closet', CLOSET); S.cadd = null")
        await page.evaluate("inboxOnce()"); await page.wait_for_timeout(400); assert await page.evaluate("CWAIT.length") == 1
        await page.evaluate("CLOSET.unshift({id:'pl1', at:Date.now(), name:'Sneakers', type:'Shoes', brand:'Polo', photos:0}); save('closet', CLOSET); claudeWaitRetry()"); await page.wait_for_timeout(400)
        print("9. waited, then:", await page.evaluate("[CWAIT.length, CLOSET[0].model, CLOSET[0].claude]")); assert await page.evaluate("CWAIT.length") == 0 and await page.evaluate("CLOSET[0].model") == "Train 89 Harris Tweed"
        assert not errs, errs; print("OK"); await b.close()
asyncio.run(main())
