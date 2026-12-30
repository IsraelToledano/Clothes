# 1.21 Home is today: a look from the closet for the day's weather (Open-Meteo), Wear this / Undo / Another look,
# the place (a city, or where you are), the rules when the AI is off (hot day: no knits; cool day: a layer),
# what you wore on the piece's page and in the backup; What's missing (ranked, Find it, Not for me); an empty closet.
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
        ctx = await b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True, geolocation={"latitude": 32.0684, "longitude": 34.8248}, permissions=["geolocation"])
        page = await ctx.new_page(); errs = []; page.on("pageerror", lambda e: errs.append(str(e)))
        await use_fonts(page); await page.route("http://drape-ai.test/**", ai); await page.route("https://api.open-meteo.com/**", wx); await page.route("https://geocoding-api.open-meteo.com/**", geo)
        await page.goto("http://localhost:8000/"); await page.wait_for_timeout(200)
        closet = [{"id": i, "name": n, "type": t, "colour": c, "fabric": f, "photos": 1, "web": [0], "webSrc": ["https://example.com/" + i + ".jpg"], "pack": [0], "claude": "done"} for (i, n, t, c, f, _) in PIECES]
        await page.evaluate("""(c) => { localStorage.clear(); localStorage.setItem('clothes:ai', JSON.stringify({url:'http://drape-ai.test', code:'x', on:true, health:{version:'1.9.0'}})); localStorage.setItem('clothes:studio-auto', '"off"'); localStorage.setItem('clothes:closet', JSON.stringify(c)); }""", closet)
        for (i, n, t, c, f, ph) in PIECES: await page.evaluate("async ([id, u]) => { const b = await (await fetch(u)).blob(); await IDB.put(cKey({id}, 0), b); }", [i, b64(P + ph)])
        await page.reload(); await page.wait_for_function("TODAY && TODAY.looks.length && !S.todayBusy", timeout=10000); await page.wait_for_timeout(600)
        # 1. no place yet: a look anyway (no weather sent), the plate shows the pieces' catalogue photos
        o = CALLS["outfits"][-1]; print("1. asked:", o["count"], "looks, weather:", repr(o["weather"]), "pieces", len(o["pieces"]))
        assert o["count"] == 3 and o["weather"] == "" and len(o["pieces"]) == 8 and o["must"] == ""
        assert "Add the weather" in await page.inner_text(".td-head"); assert await page.inner_text(".td-t") == "Navy and stone"
        imgs = await page.evaluate("[...document.querySelectorAll('.plate img')].map((i) => i.src.startsWith('blob:'))"); assert len(imgs) == 4 and all(imgs), imgs
        idx = await page.locator(".idx b").all_inner_texts(); print("   index:", idx); assert idx == ["Closet", "Looks", "Inspiration", "Packing", "What's missing", "Find something new", "Saved"]
        await page.screenshot(path=OUT + "t1-home.png", full_page=True)
        # 2. Wear this: it's today's, on the piece's page, in the backup; Undo
        await page.click('[data-act="td-wear"]'); await page.wait_for_timeout(200)
        assert "Wearing it today" in await page.inner_text(".td-acts") and await page.locator('[data-act="td-next"]').count() == 0
        w = await page.evaluate("WORN"); print("2. worn:", [(x["d"], x["ids"]) for x in w]); assert len(w) == 1 and w[0]["ids"] == ["jk", "hm", "sc", "nb"]
        await page.screenshot(path=OUT + "t2-worn.png")
        await page.click('.plate [data-v="hm"]'); await page.wait_for_timeout(300)
        assert "Worn today" in await page.inner_text(".pc-worn"); await page.click('[data-act="closet-close"]')
        bk = await page.evaluate("backupData().then((d) => d.more)"); assert len(bk["worn"]) == 1 and "gaps" in bk and "outfits" in bk
        await page.reload(); await page.wait_for_timeout(700)
        assert "Wearing it today" in await page.inner_text(".td-acts"); assert CALLS["outfits"].__len__() == 1, "worn today: nothing asked again"
        await page.click('[data-act="td-undo"]'); await page.wait_for_timeout(200); assert await page.evaluate("WORN.length") == 0
        # 3. Another look: the next of the three, then the AI is asked again without the ones shown
        await page.click('[data-act="td-next"]'); await page.wait_for_timeout(200); t2 = await page.inner_text(".td-t")
        await page.click('[data-act="td-next"]'); await page.wait_for_timeout(200); t3 = await page.inner_text(".td-t")
        await page.click('[data-act="td-next"]'); await page.wait_for_function("!S.todayBusy && TODAY.looks.length > 3", timeout=8000); await page.wait_for_timeout(200); t4 = await page.inner_text(".td-t")
        print("3. another:", t2, "|", t3, "|", t4); assert (t2, t3) == ("Grey and olive", "Easy navy") and t4 == "Round 2" and len(CALLS["outfits"]) == 2
        # 4. a city: the weather line, the look put together again for it (shorts left out on a cool day)
        await page.click('[data-act="place"]'); await page.wait_for_selector("#pl-q"); await page.fill("#pl-q", "Tel Aviv"); await page.press("#pl-q", "Enter")
        await page.wait_for_selector('[data-act="place-pick"]'); await page.screenshot(path=OUT + "t3-place.png")
        await page.click('[data-act="place-pick"][data-v="0"]')
        await page.wait_for_function("S.wx && TODAY && TODAY.looks.length && !S.todayBusy", timeout=8000); await page.wait_for_timeout(300)
        line = await page.inner_text(".td-wx"); o = CALLS["outfits"][-1]; print("4. weather line:", line, "| sent:", o["weather"], "| pieces:", [x["id"] for x in o["pieces"]])
        assert line.startswith("Tel Aviv. 15° and light rain, 9° at night. Rain likely.") and "high 15°C (feels like 13°C), low 9°C, light rain, 70% chance of rain" in o["weather"]
        assert "sh" not in [x["id"] for x in o["pieces"]] and "nb" in [x["id"] for x in o["pieces"]], "no shorts on a cool day; the only shoes stay even in rain (1.37)"
        assert "latitude=32.081" in CALLS["wx"][-1] and await page.evaluate("PLACE.by") == "city"
        await page.screenshot(path=OUT + "t4-home-weather.png", full_page=True)
        # 5. the AI off: rules. A hot day: no knit, jacket or cords; a cool one: a layer
        await page.evaluate("AI.on = false; TODAY = null; S.wx = null; localStorage.removeItem('clothes:wx')")
        WX.update({"max": 31, "min": 24, "fmax": 33, "fmin": 25, "code": 0, "rain": 0}); n0 = len(CALLS["outfits"])
        await page.evaluate("todayCompose(false)"); await page.wait_for_function("!S.todayBusy", timeout=5000)
        L = await page.evaluate("TODAY.looks"); print("5. hot day, rules:", [(l["title"], l["ids"]) for l in L]); assert len(CALLS["outfits"]) == n0
        assert L and all(not set(l["ids"]) & {"kn", "jk", "uq"} for l in L) and all("Light pieces for 31°" in l["why"] for l in L)
        await page.evaluate("TODAY = null; S.wx = null; localStorage.removeItem('clothes:wx')"); WX.update({"max": 14, "min": 8, "fmax": 13, "fmin": 6, "code": 3, "rain": 10})
        await page.evaluate("todayCompose(false)"); await page.wait_for_function("!S.todayBusy", timeout=5000)
        L = await page.evaluate("TODAY.looks"); print("   cool day, rules:", [l["ids"] for l in L], "|", L[0]["why"]); assert all(set(l["ids"]) & {"kn", "jk"} for l in L) and all("sh" not in l["ids"] for l in L)
        ok = await page.evaluate("[wxOk({type:'T-shirts', name:'White tee', seasons:['summer']}, {max:14, min:8, fmax:13, fmin:6, rain:10}), wxOk({type:'T-shirts', name:'White tee', seasons:['summer']}, {max:8, min:2, fmax:6, fmin:0, rain:10})]")
        print("   a summer tee: cool day", ok[0], "cold day", ok[1]); assert ok == [True, False]
        # 6. where I am (location)
        await page.click('[data-act="place"]'); await page.click('[data-act="place-here"]'); await page.wait_for_function("PLACE && PLACE.by === 'here' && S.wx", timeout=8000); await page.wait_for_timeout(300)
        print("6. here:", await page.evaluate("PLACE"), "|", await page.inner_text(".td-wx")); assert re.match(r"^14° and overcast", await page.inner_text(".td-wx"))
        # 7. the weather service down: the look still comes
        WX["fail"] = True; await page.evaluate("AI.on = true; TODAY = null; S.wx = null; localStorage.removeItem('clothes:wx')")
        await page.evaluate("todayCompose(false)"); await page.wait_for_function("!S.todayBusy", timeout=8000); await page.wait_for_timeout(200)
        print("7. no weather:", await page.inner_text(".td-wx"), "| look:", await page.inner_text(".td-t")); assert "No weather just now" in await page.inner_text(".td-wx") and CALLS["outfits"][-1]["weather"] == ""
        WX["fail"] = False
        # 8. What's missing: ranked, why, Find it opens the search with it, Not for me hides it
        await page.click('.idx [data-act="missing"]'); await page.wait_for_selector(".gap")
        G = await page.evaluate("gapsList(true).map((g) => [g.st.k, g.looks, g.why])"); print("8. missing:"); [print("  ", g) for g in G]
        names = [g[0] for g in G]; assert "white-oxford" in names and "navy-knit" not in names and "stone-chinos" not in names and "white-sneakers" not in names
        assert await page.locator(".gap").count() == min(6, len(G))
        assert all(g[1] > 0 for g in G)
        await page.screenshot(path=OUT + "t5-missing.png", full_page=True)
        first = names[0]; await page.click(f'[data-act="gap-no"][data-v="{first}"]'); await page.wait_for_timeout(150)
        assert first not in await page.evaluate("gapsList().map((g) => g.st.k)") and "Show the 1 you hid" in await page.inner_text("main")
        await page.click('[data-act="gap-reset"]'); await page.wait_for_timeout(150)
        await page.click('[data-act="gap-find"][data-v="white-oxford"]'); await page.wait_for_timeout(300)
        q = await page.evaluate("[S.screen, Q.type, Q.text]"); print("   Find it:", q, "| note:", await page.input_value("#txt")); assert q == ["start", "Shirts", "white oxford shirt"]
        await page.click('[data-act="hub"]'); await page.wait_for_timeout(200)
        # 9. an empty closet: an invitation, no look
        await page.evaluate("CLOSET = []; TODAY = null; render()"); await page.wait_for_timeout(200)
        assert await page.inner_text(".td-t") == "Start your closet" and "Empty" in await page.inner_text(".idx")
        await page.screenshot(path=OUT + "t6-empty.png", full_page=True)
        assert not errs, errs; print("OK"); await b.close()
asyncio.run(main())
