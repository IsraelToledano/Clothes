# Doubles: a pair of shoes is one piece; what you're wearing that's already in the closet starts unticked;
# Claude can say a piece is one you have (Remove / Keep); a new label sends a done piece back to Claude.
import asyncio, json
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); IMG = HERE + "/img/"; OUT = HERE + "/out/"; os.makedirs(OUT, exist_ok=True)
from playwright.async_api import async_playwright
H = {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"}
WORN = {"items": [
  {"name": "White sneakers", "type": "Shoes", "kind": "sneakers", "colour": "white", "box": [0.3, 0.8, 0.7, 1]},
  {"name": "White sneakers", "type": "Shoes", "kind": "sneakers", "colour": "white", "box": [0.3, 0.8, 0.7, 1]},
  {"name": "Olive green trousers", "type": "Trousers", "kind": "trousers", "colour": "olive green", "box": [0.2, 0.5, 0.8, 0.9]},
  {"name": "Black overshirt", "type": "Overshirts", "kind": "overshirt", "colour": "black", "box": [0.1, 0.2, 0.9, 0.6]},
  {"name": "White T-shirt", "type": "T-shirts", "kind": "t-shirt", "colour": "white", "box": [0.3, 0.2, 0.7, 0.5]}], "model": "test", "ms": 10}
inbox = {"k": []}
def ai(route):
    r = route.request
    if "/closet" in r.url:
        body = json.loads(r.post_data or "{}")
        if body.get("mode") == "label": return route.fulfill(status=200, headers=H, body=json.dumps({"label": {"brand": "Uniqlo", "size": "S"}}))
        return route.fulfill(status=200, headers=H, body=json.dumps(WORN))
    if "/inbox" in r.url and r.method == "GET": return route.fulfill(status=200, headers=H, body=json.dumps({"updates": inbox["k"]}))
    if "/inbox" in r.url and r.method == "DELETE": inbox["k"] = []; return route.fulfill(status=200, headers=H, body='{"ok":true}')
    if "/backup" in r.url: return route.fulfill(status=200, headers=H, body='{"ok":true,"bytes":10,"items":1}')
    return route.fulfill(status=200, headers=H, body=json.dumps({"ok": True, "version": "1.6.1"}))
MK = """async (name) => { const c = document.createElement('canvas'); c.width = 600; c.height = 800; const g = c.getContext('2d'); g.fillStyle = '#556'; g.fillRect(0, 0, 600, 800); g.fillStyle = '#fff'; g.fillText(name, 50, 50);
  const b = await new Promise((r) => c.toBlob(r, 'image/jpeg', 0.9)); return new File([b], name + '.jpg', {type:'image/jpeg'}); }"""
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); page = await b.new_page(viewport={"width": 390, "height": 844}); errs = []; page.on("pageerror", lambda e: errs.append(str(e)))
        await page.route("**/fonts.googleapis.com/**", lambda r: r.abort()); await page.route("http://drape-ai.test/**", ai)
        await page.goto("http://localhost:8000/"); await page.wait_for_timeout(200)
        await page.evaluate("""() => { localStorage.clear(); localStorage.setItem('clothes:ai', JSON.stringify({url:'http://drape-ai.test', code:'x', on:true, health:{version:'1.6.1'}}));
          localStorage.setItem('clothes:closet', JSON.stringify([
            {id:'nb', name:'New Balance 530 White/Silver/Navy', type:'Shoes', colour:'white, silver and navy', photos:0, claude:'done'},
            {id:'uq', name:'UNIQLO Corduroy Easy Ankle Pants, Olive', type:'Trousers', colour:'olive', photos:0, claude:'done'},
            {id:'hm', name:'H&M Regular Fit Textured Shirt, Navy', type:'Overshirts', colour:'navy', photos:0, claude:'done'}])); }""")
        await page.reload(); await page.wait_for_timeout(500)
        await page.click('.idx [data-act="closet"]'); await page.wait_for_timeout(300)
        # 1. what I'm wearing
        await page.evaluate(f"(async () => {{ const f = await ({MK})('worn'); await closetFromPhotos([f], 'worn'); }})()"); await page.wait_for_timeout(500)
        rows = await page.evaluate("S.cadd.items.map((x) => ({name:x.name, on:x.on, dupOf:x.dupOf || ''}))"); print("1. review:", rows)
        assert len(rows) == 4 and rows[0] == {"name": "White sneakers", "on": False, "dupOf": "nb"} and rows[1]["on"] is False and rows[1]["dupOf"] == "uq" and rows[2]["on"] and rows[3]["on"]
        txt = await page.inner_text(".sheet"); assert "Already in your closet? Looks like your New Balance 530 White/Silver/Navy: tick to add it anyway" in txt
        await page.screenshot(path=OUT + "d1-review.png")
        await page.click('button[data-act="closet-save"]'); await page.wait_for_timeout(500)
        names = await page.evaluate("CLOSET.map((x) => x.name)"); print("   added:", names[:2]); assert len(names) == 5 and set(names[:2]) == {"Black overshirt", "White T-shirt"}
        # 2. Claude's task lists the rest of the closet with ids; Claude says the overshirt is the H&M shirt
        task = await page.evaluate("claudeTask()"); assert '"same_as":"<that piece\'s id>"' in task and '"id":"hm"' in task; print("2. task offers same_as with the other pieces' ids")
        ov = await page.evaluate("CLOSET.find((x) => x.name === 'Black overshirt').id"); tee = await page.evaluate("CLOSET.find((x) => x.name === 'White T-shirt').id")
        inbox["k"] = [{"key": "1", "body": {"kind": "drape-closet-update", "person": "Me", "items": [
            {"id": ov, "tried": True, "same_as": "hm", "info": "Most likely your H&M shirt."}, {"id": tee, "tried": True, "same_as": "nope", "info": "x"}]}}]
        await page.evaluate("checkInbox(true)"); await page.wait_for_function(f"CLOSET.find((x) => x.id === '{ov}').claude === 'done'", timeout=8000); await page.wait_for_timeout(300)
        await page.click('[data-act="dups-toggle"]'); await page.wait_for_timeout(200)
        card = await page.inner_text('section[aria-label="Already in your closet"]'); print("   card:", card.replace("\n", " | ")[:200])
        assert "Black overshirt" in card and "Same as your H&M Regular Fit Textured Shirt, Navy" in card and "White T-shirt" not in card
        await page.screenshot(path=OUT + "d2-card.png", full_page=True)
        # Keep, then flag again and Remove
        await page.click('[data-act="dup-keep"]'); await page.wait_for_timeout(200); assert await page.locator('section[aria-label="Already in your closet"]').count() == 0
        await page.evaluate(f"closetUpdate('{ov}', {{sameAs:'hm'}}); render()"); await page.click('[data-act="dup-remove"]'); await page.wait_for_timeout(200)
        await page.evaluate("(() => { const m = S.modal; S.modal = null; return m.run(); })()"); await page.wait_for_timeout(300)
        assert await page.evaluate(f"!CLOSET.some((x) => x.id === '{ov}') && CLOSET.some((x) => x.id === 'hm')"); print("3. Keep clears it; Remove takes the double out, the original stays")
        # 4. a label on a done piece sends it back to Claude
        await page.evaluate(f"(async () => {{ const f = await ({MK})('label'); await closetAddPhotos(CLOSET.find((x) => x.id === 'uq'), [f]); }})()"); await page.wait_for_timeout(400)
        st = await page.evaluate("[CLOSET.find((x) => x.id === 'uq').claude, CLOSET.find((x) => x.id === 'uq').photos, claudePending().map((x) => x.id).includes('uq')]"); print("4. after a label:", st)
        assert st == ["", 1, True]
        t2 = await page.evaluate("claudeTask()"); P = json.loads(t2.split("PIECES: ")[1]); uq = [x for x in P if x["id"] == "uq"][0]; print("   in the report, photos:", 1 + len(uq["more_photos"]) if uq["photo"] else 0)
        assert not errs, errs; print("OK"); await b.close()
asyncio.run(main())
