# 1.22 Inspiration: a look from a screenshot is read (/closet mode "inspo"), each piece matched to yours (same, closest,
# missing); your version side by side; Wear my version today; Find it for a missing piece; missing pieces lead What's
# missing; the looks you saved go to the AI stylist as taste; backup; remove; an older server can't read a look.
import asyncio, json, base64
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); IMG = HERE + "/img/"; OUT = HERE + "/out/"; os.makedirs(OUT, exist_ok=True)
from playwright.async_api import async_playwright
from fonts import use_fonts
H = {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"}
SEEN = {"closet": [], "outfits": []}
INSP = {"items": [
    {"name": "Camel wool overcoat", "type": "Coats", "kind": "overcoat", "colour": "camel", "fabric": "wool", "formality": 4, "box": [0.2, 0.1, 0.8, 0.7]},
    {"name": "White oxford shirt", "type": "Shirts", "kind": "oxford shirt", "colour": "white", "fabric": "cotton oxford", "formality": 3, "box": [0.3, 0.15, 0.7, 0.45]},
    {"name": "Grey wool trousers", "type": "Trousers", "kind": "trousers", "colour": "grey", "fabric": "wool flannel", "formality": 4, "box": [0.3, 0.45, 0.7, 0.9]},
    {"name": "Brown suede loafers", "type": "Shoes", "kind": "penny loafers", "colour": "brown", "fabric": "suede", "formality": 4, "box": [0.3, 0.9, 0.7, 1]}],
  "look": {"title": "Camel over grey", "words": ["classic", "tonal", "tailored"], "palette": ["camel", "grey", "white"]}, "model": "gemma-4-26b-a4b-it", "ms": 3000, "mode": "inspo"}
VER = {"v": "1.10.0"}
def ai(route):
    r = route.request
    if "/closet" in r.url:
        b = json.loads(r.post_data or "{}"); SEEN["closet"].append(b["mode"])
        return route.fulfill(status=200, headers=H, body=json.dumps(INSP))
    if "/outfits" in r.url:
        b = json.loads(r.post_data or "{}"); SEEN["outfits"].append(b)
        return route.fulfill(status=200, headers=H, body=json.dumps({"looks": [], "model": "x"}))
    if "/inbox" in r.url: return route.fulfill(status=200, headers=H, body='{"updates":[]}')
    if "/backup" in r.url: return route.fulfill(status=200, headers=H, body='{"ok":true,"bytes":10,"items":1}')
    return route.fulfill(status=200, headers=H, body=json.dumps({"ok": True, "version": VER["v"]}))
def b64(p): return "data:image/jpeg;base64," + base64.b64encode(open(p, "rb").read()).decode()
P = IMG + "prod/"
PIECES = [("wo", "White oxford shirt", "Shirts", "white", "white-tee.jpg"), ("hm", "Navy textured shirt", "Shirts", "navy", "navy-shirt.jpg"),
          ("sc", "Stone chinos", "Trousers", "stone", "stone-chinos.jpg"), ("jk", "Olive harrington jacket", "Jackets", "olive", "olive-cords.jpg"), ("nb", "New Balance 530 sneakers", "Shoes", "white", "nb530.jpg")]
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); ctx = await b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
        page = await ctx.new_page(); errs = []; page.on("pageerror", lambda e: errs.append(str(e)))
        await use_fonts(page); await page.route("http://drape-ai.test/**", ai)
        await page.goto("http://localhost:8000/"); await page.wait_for_timeout(200)
        closet = [{"id": i, "name": n, "type": t, "colour": c, "photos": 1, "web": [0], "webSrc": ["https://example.com/" + i + ".jpg"], "pack": [0], "claude": "done"} for (i, n, t, c, _) in PIECES]
        await page.evaluate("""(c) => { localStorage.clear(); localStorage.setItem('clothes:ai', JSON.stringify({url:'http://drape-ai.test', code:'x', on:true, health:{version:'1.10.0'}})); localStorage.setItem('clothes:studio-auto', '"off"'); localStorage.setItem('clothes:closet', JSON.stringify(c)); }""", closet)
        for (i, n, t, c, ph) in PIECES: await page.evaluate("async ([id, u]) => { const b = await (await fetch(u)).blob(); await IDB.put(cKey({id}, 0), b); }", [i, b64(P + ph)])
        await page.reload(); await page.wait_for_timeout(800)
        # 1. Home's index has Inspiration; add a look from a "screenshot"
        assert "Inspiration" in await page.locator(".idx b").all_inner_texts()
        await page.click('.idx [data-act="inspo"]'); await page.wait_for_timeout(200)
        await page.screenshot(path=OUT + "i0-empty.png")
        async with page.expect_file_chooser() as fc: await page.click('[data-act="inspo-add"]')
        await (await fc.value).set_files(IMG + "outfit.jpg")
        await page.wait_for_function("INSPO.length === 1 && !S.inspoBusy", timeout=8000); await page.wait_for_timeout(500)
        x = await page.evaluate("INSPO[0]"); print("1. read:", SEEN["closet"], x["title"], x["words"], [q["name"] for q in x["pieces"]])
        assert SEEN["closet"] == ["inspo"] and x["title"] == "Camel over grey" and len(x["pieces"]) == 4
        # 2. matched: the oxford is yours, the chinos are the closest, the coat and loafers are missing
        m = await page.evaluate("inspoMatch(INSPO[0]).map((r) => [r.p.name, r.it ? r.it.id : null, r.how])"); print("2. match:", m)
        assert m == [["Camel wool overcoat", None, ""], ["White oxford shirt", "wo", "same"], ["Grey wool trousers", "sc", "close"], ["Brown suede loafers", None, ""]]
        txt = await page.inner_text(".insp-ps"); assert "Yours: White oxford shirt" in txt and "Closest of yours: Stone chinos" in txt and txt.count("Not in your closet") == 2
        assert await page.locator(".insp-pair figure > img").count() == 1 and await page.locator(".insp .plate img").count() == 2
        await page.screenshot(path=OUT + "i1-inspo.png", full_page=True)
        # 3. Find it for the loafers: the search, set to smart shoes
        await page.click('[data-act="inspo-find"][data-k="3"]'); await page.wait_for_timeout(300)
        q = await page.evaluate("[S.screen, Q.type, Q.text]"); print("3. find it:", q); assert q == ["start", "Smart shoes", "brown suede loafers"]
        await page.click('[data-act="hub"]'); await page.wait_for_timeout(300)
        # 4. What's missing starts with what the look has and the closet doesn't
        G = await page.evaluate("gapsList().map((g) => [g.st.k, g.st.name, g.why])"); print("4. missing:", G[:3])
        top = [g[0] for g in G[:3]]; assert G[0][0].startswith("insp:") and "insp:Coats:camel" in top and "insp:Shoes:brown" in top and all("In a look you saved." in g[2] for g in G if g[0].startswith("insp:"))
        assert not any(g[0] == "loafers" for g in G), "the staple loafers aren't listed twice"
        await page.click('.idx [data-act="missing"]'); await page.click(f'[data-act="gap-find"][data-v="{G[0][0]}"]'); await page.wait_for_timeout(200)
        print("   find it from missing:", await page.evaluate("[S.screen, Q.type, Q.text]")); assert await page.evaluate("S.screen") == "start"
        await page.click('[data-act="hub"]'); await page.wait_for_timeout(200)
        # 5. the stylist hears about the look you saved
        await page.evaluate("composeAI('Any day').catch(() => {})"); await page.wait_for_timeout(300)
        o = SEEN["outfits"][-1]; print("5. liked:", o["liked"][:1], "styles:", o["styles"]); assert o["liked"][0].startswith("a look he saved for inspiration: Camel wool overcoat") and "classic" in o["styles"]
        # 6. Wear my version today: Home shows it
        await page.click('.idx [data-act="inspo"]'); await page.click('[data-act="inspo-wear"]'); await page.wait_for_timeout(400)
        print("6. Home:", await page.inner_text(".td-t"), await page.evaluate("TODAY.looks[0].ids")); assert await page.inner_text(".td-t") == "Camel over grey" and await page.evaluate("TODAY.looks[0].ids") == ["wo", "sc", "nb"]
        # 7. backup carries it and its photo; remove
        bk = await page.evaluate("backupData().then((d) => [d.more.inspo.length, Object.keys(d.photos).filter((k) => k.startsWith('inspo-')).length])"); print("7. backup:", bk); assert bk == [1, 1]
        await page.click('.idx [data-act="inspo"]'); await page.click('[data-act="inspo-del"]'); await page.wait_for_timeout(300)
        assert await page.evaluate("INSPO.length") == 0 and await page.evaluate("IDB.keys().then((k) => k.filter((x) => String(x).includes('inspo-')).length)") == 0
        # 8. an older server: no reading
        VER["v"] = "1.9.0"; await page.evaluate("AI.health.version = '1.9.0'; render()"); n0 = len(SEEN["closet"])
        await page.click('[data-act="inspo-add"]'); await page.wait_for_timeout(300); assert len(SEEN["closet"]) == n0 and "1.10" in await page.inner_text("main")
        assert not errs, errs; print("OK"); await b.close()
asyncio.run(main())
