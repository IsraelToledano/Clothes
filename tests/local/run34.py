# Looks: the AI's looks (bad ids dropped), the fallback by colour and dress level, love / not for me (remembered,
# sent next time), occasions, looks with one piece, and the empty state.
import asyncio, json
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); IMG = HERE + "/img/"; OUT = HERE + "/out/"; os.makedirs(OUT, exist_ok=True)
from playwright.async_api import async_playwright
H = {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"}
state = {"mode": "ai", "bodies": []}
def ai(route):
    r = route.request
    if "/outfits" in r.url:
        body = json.loads(r.post_data or "{}"); state["bodies"].append(body)
        if state["mode"] == "down": return route.fulfill(status=503, headers=H, body='{"error":"Gemma is busy"}')
        looks = [{"title": "Navy over olive", "ids": ["hm", "nt", "uq", "nb"], "why": "Quiet colours together."},
                 {"title": "Made up", "ids": ["nope", "nt"], "why": "an id that isn't in the closet"},
                 {"title": "Two tops", "ids": ["nt", "pk", "uq"], "why": "not a look"},
                 {"title": "Soft pink", "ids": ["pk", "sc", "nb"], "why": "Pink on stone."},
                 {"title": "All navy", "ids": ["ut", "ln", "nb"], "why": "Tonal."}]
        if body.get("must"): looks = [l for l in looks if body["must"] in l["ids"]] + [{"title": "With it", "ids": [body["must"], "sc", "nb"] if body["must"] != "sc" else [body["must"], "nt", "nb"], "why": "x"}]
        return route.fulfill(status=200, headers=H, body=json.dumps({"looks": looks, "model": "gemma-4-26b-a4b-it"}))
    if "/inbox" in r.url: return route.fulfill(status=200, headers=H, body='{"updates":[]}')
    if "/backup" in r.url: return route.fulfill(status=200, headers=H, body='{"ok":true,"bytes":10,"items":1}')
    return route.fulfill(status=200, headers=H, body=json.dumps({"ok": True, "version": "1.7.0"}))
CLOSET = [{"id": "hm", "name": "H&M Regular Fit Textured Shirt, Navy", "type": "Overshirts", "colour": "navy", "brand": "H&M"},
          {"id": "uq", "name": "UNIQLO Corduroy Easy Ankle Pants, Olive", "type": "Trousers", "colour": "olive", "brand": "UNIQLO"},
          {"id": "nt", "name": "Nautica Performance Tee, light grey", "type": "T-shirts", "colour": "light grey", "brand": "Nautica"},
          {"id": "nb", "name": "New Balance 530 White/Silver/Navy", "type": "Shoes", "colour": "white, silver and navy", "brand": "New Balance"},
          {"id": "pk", "name": "Pink crew neck t-shirt", "type": "T-shirts", "colour": "dusty pink"},
          {"id": "ut", "name": "Navy crew neck t-shirt", "type": "T-shirts", "colour": "navy", "brand": "UNIQLO"},
          {"id": "ln", "name": "Navy linen trousers", "type": "Trousers", "colour": "navy"},
          {"id": "sc", "name": "Stone chinos", "type": "Trousers", "colour": "stone"},
          {"id": "bl", "name": "Belt", "type": "Accessories", "colour": "brown"}]
for x in CLOSET: x.update({"photos": 1, "studio": 0, "studioV": 3})   # 1.30: only pieces with a photo go in a look
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); page = await b.new_page(viewport={"width": 390, "height": 844}); errs = []; page.on("pageerror", lambda e: errs.append(str(e)))
        await page.route("**/fonts.googleapis.com/**", lambda r: r.abort()); await page.route("http://drape-ai.test/**", ai)
        await page.goto("http://localhost:8000/"); await page.wait_for_timeout(200)
        # an empty closet: no looks yet, a way to the closet
        await page.evaluate("""() => { localStorage.clear(); localStorage.setItem('clothes:ai', JSON.stringify({url:'http://drape-ai.test', code:'x', on:true, health:{version:'1.7.0'}})); localStorage.setItem('clothes:closet', JSON.stringify([{id:'x', name:'Tee', type:'T-shirts'}])); }""")
        await page.reload(); await page.wait_for_timeout(400)
        await page.click('.idx [data-act="outfits"]'); await page.wait_for_timeout(300)
        t = await page.inner_text("main"); assert "Add at least a top and a pair of trousers" in t and await page.locator('[data-act="lk-go"]').count() == 0 and not state["bodies"]; print("1. one tee: no looks, a way to the closet")
        # a closet to dress from: the AI's looks, minus the ones that break the rules
        await page.evaluate(f"(c) => {{ localStorage.setItem('clothes:closet', JSON.stringify(c)); }}", CLOSET); await page.reload(); await page.wait_for_timeout(400)
        await page.click('.idx [data-act="outfits"]'); await page.wait_for_function("S.looks && S.looks.state === 'done'", timeout=8000); await page.wait_for_timeout(200)
        L = await page.evaluate("S.looks"); print("2. AI looks:", [l["title"] for l in L["list"]], L["src"])
        assert [l["title"] for l in L["list"]] == ["Navy over olive", "Soft pink", "All navy"] and L["src"] == "ai"
        assert L["list"][0]["ids"] == ["hm", "nt", "uq", "nb"]  # layer, top, bottom, shoes
        sent = state["bodies"][-1]; assert sent["occasion"] == "Any day" and len(sent["pieces"]) == 8 and all(p["id"] != "bl" for p in sent["pieces"])
        assert await page.locator(".look").count() == 3 and await page.locator(".look-col").count() == 3
        # love one, turn one down: remembered, and sent next time
        await page.click('[data-act="lk-love"][data-v="0"]'); await page.wait_for_timeout(200)
        await page.click('[data-act="lk-skip"][data-v="1"]'); await page.wait_for_timeout(200)
        o = await page.evaluate("JSON.parse(localStorage.getItem('clothes:outfits'))"); print("3. saved", [x["title"] for x in o["saved"]], "votes", [(v["key"], v["v"]) for v in o["votes"]])
        assert len(o["saved"]) == 1 and o["saved"][0]["title"] == "Navy over olive" and sorted(v["v"] for v in o["votes"]) == [-1, 1]
        assert await page.locator(".look").count() == 2 + 1  # two left, and "Your looks" holds the loved one
        await page.click('[data-act="lk-occ"][data-v="Work"]'); await page.wait_for_function("S.looks && S.looks.state === 'done' && S.looks.occ === 'Work'", timeout=8000)
        sent = state["bodies"][-1]; print("   Work: sent liked", sent["liked"], "disliked", sent["disliked"]); assert sent["occasion"] == "Work" and sent["liked"] and sent["disliked"]
        titles = await page.evaluate("S.looks.list.map((l) => l.title)"); assert "Soft pink" not in titles, "a look turned down doesn't come back"
        # the AI down: looks by colour and dress level, and a word about why
        state["mode"] = "down"; await page.click('[data-act="lk-go"]'); await page.wait_for_function("S.looks && S.looks.state === 'done'", timeout=8000)
        L = await page.evaluate("S.looks"); print("4. AI down:", L["src"], L["err"], [(l["title"], l["ids"]) for l in L["list"]])
        assert L["src"] == "rules" and "busy" in L["err"] and 2 <= len(L["list"]) <= 4 and await page.evaluate("S.looks.list.every((l) => lookOk(l.ids))")
        assert "the AI stylist didn't answer" in await page.inner_text("main")
        # no AI at all: still looks
        await page.evaluate("AI.on = false"); await page.click('[data-act="lk-go"]'); await page.wait_for_function("S.looks && S.looks.state === 'done'", timeout=8000)
        n = await page.evaluate("S.looks.list.length"); print("   AI off:", n, "looks"); assert n >= 2; await page.evaluate("AI.on = true")
        # looks with one piece, from its page
        state["mode"] = "ai"
        await page.click('[data-act="closet-open"][data-v="sc"] >> nth=0') if await page.locator('[data-act="closet-open"][data-v="sc"]').count() else await page.evaluate("S.citem = 'sc'; render()")
        await page.wait_for_selector('[data-act="outfits-with"]'); await page.click('[data-act="outfits-with"]'); await page.wait_for_function("S.looks && S.looks.state === 'done' && !S.citem", timeout=8000)
        L = await page.evaluate("S.looks.list"); sent = state["bodies"][-1]; print("5. with the chinos:", [(l["title"], l["ids"]) for l in L], "must", sent["must"])
        assert sent["must"] == "sc" and L and all("sc" in l["ids"] for l in L) and "Looks with your Stone chinos" in await page.inner_text("main")
        await page.click('[data-act="lk-with-clear"]'); await page.wait_for_function("S.looks.state === 'done'", timeout=8000); assert not state["bodies"][-1]["must"]
        # the fallback never pairs two loud colours and keeps to the rules, over many tries
        bad = await page.evaluate("""() => { let bad = 0; for (let k = 0; k < 40; k++) for (const l of composeLooks(['Any day','Work','Evening','Weekend','Travel'][k % 5], 4)) if (!lookOk(l.ids)) bad++; return bad; }"""); print("6. fallback, 40 runs: looks breaking the rules:", bad); assert bad == 0
        # Home shows the saved look
        await page.click('[data-act="hub"]'); await page.wait_for_timeout(300); t = await page.inner_text('.idx [data-act="outfits"]'); print("7. Home:", t.replace("\n", " | ")); assert "1 saved" in t
        assert not errs, errs; print("OK"); await b.close()
asyncio.run(main())
