# 1.26 Today's look: Love it (saved to your looks, again to undo), Not for me (noted, another look shown), Edit
# (swap, add or take out pieces in a sheet; a look needs a top and trousers; the change stays, also once worn).
import asyncio, json, base64, re
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); IMG = HERE + "/img/"; OUT = HERE + "/out/"; os.makedirs(OUT, exist_ok=True)
from playwright.async_api import async_playwright
from fonts import use_fonts
H = {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"}
CALLS = {"outfits": [], "wx": [], "geo": []}
WX = {"max": 15.2, "min": 9.1, "fmax": 13.0, "fmin": 6.5, "code": 61, "rain": 70, "wind": 22, "fail": False}
LOOKS = {"n": 0}
def ai(route):
    r = route.request
    if "/outfits" in r.url:
        b = json.loads(r.post_data or "{}"); CALLS["outfits"].append(b); LOOKS["n"] += 1
        ids = [p["id"] for p in b["pieces"]]
        pick = lambda *xs: [x for x in xs if x in ids]
        looks = [{"title": "Navy and stone", "ids": pick("jk", "hm", "sc", "nb"), "why": "A light jacket over a navy shirt for a cool, wet day."},
                 {"title": "Grey and olive", "ids": pick("kn", "nt", "uq", "nb"), "why": "A knit over the tee, cords for the cold."},
                 {"title": "Easy navy", "ids": pick("hm", "uq", "nb"), "why": "Navy over olive."}]
        if LOOKS["n"] > 1: looks = [{"title": "Round %d" % LOOKS["n"], "ids": pick("kn", "hm", "sc", "nb"), "why": "Another one."}]
        return route.fulfill(status=200, headers=H, body=json.dumps({"looks": looks, "model": "gemma-4-26b-a4b-it"}))
    if "/inbox" in r.url: return route.fulfill(status=200, headers=H, body='{"updates":[]}')
    if "/backup" in r.url: return route.fulfill(status=200, headers=H, body='{"ok":true,"bytes":10,"items":1}')
    return route.fulfill(status=200, headers=H, body=json.dumps({"ok": True, "version": "1.9.0"}))
def wx(route):
    CALLS["wx"].append(route.request.url)
    if WX["fail"]: return route.fulfill(status=503, headers=H, body="{}")
    import datetime
    days = [(datetime.date.today() + datetime.timedelta(days=k)).isoformat() for k in range(16)]
    n = len(days); f = lambda v: [v] * n
    body = {"daily": {"time": days, "weather_code": f(WX["code"]), "temperature_2m_max": f(WX["max"]), "temperature_2m_min": f(WX["min"]),
            "apparent_temperature_max": f(WX["fmax"]), "apparent_temperature_min": f(WX["fmin"]), "precipitation_probability_max": f(WX["rain"]), "wind_speed_10m_max": f(WX["wind"])}}
    return route.fulfill(status=200, headers=H, body=json.dumps(body))
def geo(route):
    CALLS["geo"].append(route.request.url)
    return route.fulfill(status=200, headers=H, body=json.dumps({"results": [{"name": "Tel Aviv", "latitude": 32.08088, "longitude": 34.78057, "country": "Israel", "admin1": "Tel Aviv District"}, {"name": "Tel Aviv", "latitude": 40.1, "longitude": -75.1, "country": "United States", "admin1": "Pennsylvania"}]}))
def b64(p): return "data:image/jpeg;base64," + base64.b64encode(open(p, "rb").read()).decode()
P = IMG + "prod/"
PIECES = [  # id, name, type, colour, fabric, photo
  ("hm", "Navy textured shirt", "Shirts", "navy", "cotton", "navy-shirt.jpg"),
  ("nt", "Grey performance tee", "T-shirts", "light grey", "cotton", "grey-tee.jpg"),
  ("kn", "Navy merino crew neck", "Knitwear", "navy", "merino wool", "navy-tee.jpg"),
  ("uq", "Olive corduroy trousers", "Trousers", "olive", "corduroy", "olive-cords.jpg"),
  ("sc", "Stone chinos", "Trousers", "stone", "cotton twill", "stone-chinos.jpg"),
  ("sh", "Navy chino shorts", "Shorts", "navy", "cotton", "navy-linen.jpg"),
  ("jk", "Olive harrington jacket", "Jackets", "olive", "cotton", "olive-cords.jpg"),
  ("nb", "New Balance 530", "Shoes", "white", "mesh and suede", "nb530.jpg"),
]
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        ctx = await b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
        page = await ctx.new_page(); errs = []; page.on("pageerror", lambda e: errs.append(str(e)))
        await use_fonts(page); await page.route("http://drape-ai.test/**", ai); await page.route("https://api.open-meteo.com/**", wx); await page.route("https://geocoding-api.open-meteo.com/**", geo)
        await page.goto("http://localhost:8000/"); await page.wait_for_timeout(200)
        closet = [{"id": i, "name": n, "type": t, "colour": c, "fabric": f, "photos": 1, "web": [0], "webSrc": ["https://example.com/" + i + ".jpg"], "pack": [0], "claude": "done"} for (i, n, t, c, f, _) in PIECES]
        await page.evaluate("""(c) => { localStorage.clear(); localStorage.setItem('clothes:ai', JSON.stringify({url:'http://drape-ai.test', code:'x', on:true, health:{version:'1.9.0'}})); localStorage.setItem('clothes:studio-auto', '"off"'); localStorage.setItem('clothes:closet', JSON.stringify(c)); }""", closet)
        for (i, n, t, c, f, ph) in PIECES: await page.evaluate("async ([id, u]) => { const b = await (await fetch(u)).blob(); await IDB.put(cKey({id}, 0), b); }", [i, b64(P + ph)])
        await page.reload(); await page.wait_for_function("TODAY && TODAY.looks.length && !S.todayBusy", timeout=10000); await page.wait_for_timeout(600)
        assert await page.inner_text(".td-t") == "Navy and stone"
        say = await page.locator(".td-say button").all_inner_texts(); print("1. buttons:", say); assert say == ["Love it", "Not for me", "Edit"]
        await page.screenshot(path=OUT + "u1-home.png", full_page=True)
        # 2. Love it: pressed, saved to your looks; again: taken back
        await page.click('[data-act="td-love"]'); await page.wait_for_timeout(200)
        assert await page.get_attribute('[data-act="td-love"]', "aria-pressed") == "true" and "Loved" in await page.inner_text('[data-act="td-love"]')
        o = await page.evaluate("OUTFITS"); print("2. saved:", [x["title"] for x in o["saved"]], "votes:", [(v["key"], v["v"]) for v in o["votes"]])
        assert [x["ids"] for x in o["saved"]] == [["jk", "hm", "sc", "nb"]] and o["votes"][-1]["v"] == 1
        await page.screenshot(path=OUT + "u2-loved.png")
        await page.click('[data-act="td-love"]'); await page.wait_for_timeout(200)
        o = await page.evaluate("OUTFITS"); assert not o["saved"] and not o["votes"] and await page.inner_text('[data-act="td-love"]') == "Love it"
        # 3. Not for me: noted (the AI is told next time), another look comes
        await page.click('[data-act="td-no"]'); await page.wait_for_timeout(300)
        o = await page.evaluate("OUTFITS"); t = await page.inner_text(".td-t"); print("3. not for me -> now:", t, "votes:", [(v["key"], v["v"]) for v in o["votes"]])
        assert t == "Grey and olive" and o["votes"][-1]["v"] == -1 and o["votes"][-1]["key"] == "hm+jk+nb+sc"
        # 4. Edit: swap the trousers, take the tee out, the shirt in; without a top Done is off
        before = await page.evaluate("todayLook().ids"); print("4. before:", before)
        await page.click('[data-act="td-edit"]'); await page.wait_for_selector(".td-edit")
        heads = await page.locator(".te-g h3").all_inner_texts(); print("   groups:", heads); assert heads == ["JACKETS AND COATS", "KNITS AND SWEATSHIRTS", "SHIRTS", "T-SHIRTS AND POLOS", "TROUSERS AND SHORTS", "SHOES"] or [h.upper() for h in heads] == ["JACKETS AND COATS", "KNITS AND SWEATSHIRTS", "SHIRTS", "T-SHIRTS AND POLOS", "TROUSERS AND SHORTS", "SHOES"]
        on = await page.evaluate("[...document.querySelectorAll('.te-pc[aria-pressed=true]')].map((b) => b.dataset.v).sort()"); assert on == sorted(before), on
        await page.screenshot(path=OUT + "u3-edit.png", full_page=True)
        await page.click('.te-pc[data-v="sc"]'); await page.wait_for_timeout(100)   # stone chinos replace the cords
        ids = await page.evaluate("S.tdEdit.ids"); assert "sc" in ids and "uq" not in ids, ids
        await page.click('.te-pc[data-v="nt"]'); await page.wait_for_timeout(100)   # the tee out: the knit is still a top
        await page.click('.te-pc[data-v="kn"]'); await page.wait_for_timeout(100)   # the knit out: no top
        assert await page.is_disabled('[data-act="te-save"]') and "needs a top" in await page.inner_text(".td-edit")
        await page.click('.te-pc[data-v="hm"]'); await page.wait_for_timeout(100)   # the shirt in
        await page.click('.te-pc[data-v="kn"]'); await page.wait_for_timeout(100)   # the knit over it
        ids = await page.evaluate("S.tdEdit.ids"); print("   draft:", ids); assert set(ids) == {"sc", "hm", "kn", "nb"}
        await page.click('.te-pc[data-v="nt"]'); await page.wait_for_timeout(100)   # 1.39: the tee in, under the shirt and the knit
        ids = await page.evaluate("S.tdEdit.ids"); assert set(ids) == {"sc", "hm", "nt", "kn", "nb"}, ids
        await page.click('.te-pc[data-v="nt"]'); await page.wait_for_timeout(100)
        await page.click('.te-pc[data-v="jk"]'); await page.wait_for_timeout(100)   # and the jacket
        await page.screenshot(path=OUT + "u4-edit-changed.png")
        await page.click('[data-act="te-save"]'); await page.wait_for_timeout(300)
        l = await page.evaluate("todayLook()"); print("   saved:", l); assert l["ids"] == ["jk", "kn", "hm", "sc", "nb"] and l["edited"] and await page.locator(".td-edit").count() == 0
        assert await page.locator(".plate button").count() == 5 and await page.locator(".td-why").count() == 0
        await page.screenshot(path=OUT + "u5-edited.png", full_page=True)
        # Cancel leaves it as it was
        await page.click('[data-act="td-edit"]'); await page.click('.te-pc[data-v="uq"]'); await page.click('[data-act="te-close"]'); await page.wait_for_timeout(100)
        assert (await page.evaluate("todayLook().ids")) == ["jk", "kn", "hm", "sc", "nb"]
        # 5. the edit stays after a reload; wear it; edit and love it once worn
        await page.reload(); await page.wait_for_timeout(700); assert (await page.evaluate("todayLook().ids")) == ["jk", "kn", "hm", "sc", "nb"]
        await page.click('[data-act="td-wear"]'); await page.wait_for_timeout(200)
        await page.click('[data-act="td-edit"]'); await page.click('.te-pc[data-v="jk"]'); await page.click('[data-act="te-save"]'); await page.wait_for_timeout(200)
        w = await page.evaluate("WORN"); print("5. worn:", [(x["ids"], x["title"]) for x in w]); assert w[0]["ids"] == ["kn", "hm", "sc", "nb"] and "Wearing it today" in await page.inner_text(".td-acts")
        await page.click('[data-act="td-love"]'); await page.wait_for_timeout(200)
        o = await page.evaluate("OUTFITS.saved.map((x) => x.ids)"); assert o == [["kn", "hm", "sc", "nb"]], o
        await page.click('[data-act="td-no"]'); await page.wait_for_timeout(200)
        assert "Wearing it today" in await page.inner_text(".td-acts") and await page.get_attribute('[data-act="td-no"]', "aria-pressed") == "true" and not await page.evaluate("OUTFITS.saved.length")
        await page.screenshot(path=OUT + "u6-worn.png", full_page=True)
        assert not errs, errs; print("OK"); await b.close()
asyncio.run(main())
