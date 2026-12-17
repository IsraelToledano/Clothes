# 1.23 Packing: a new trip (a city, dates, what for), the weather there (the forecast within 16 days, last year's
# weather beyond), a capsule from the closet for it, a look for each day, the basics, ticking things off (kept),
# what's missing for the trip (Find it), a hot beach trip, and Home's index showing the next trip.
import asyncio, json, base64, datetime
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); IMG = HERE + "/img/"; OUT = HERE + "/out/"; os.makedirs(OUT, exist_ok=True)
from urllib.parse import urlparse, parse_qs
from playwright.async_api import async_playwright
from fonts import use_fonts
H = {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"}
CALLS = []
WX = {"max": 16.0, "min": 9.0, "rainy": 2, "code": 3}
def wx(route):
    u = route.request.url; CALLS.append(u); q = parse_qs(urlparse(u).query)
    a = datetime.date.fromisoformat(q["start_date"][0]); b = datetime.date.fromisoformat(q["end_date"][0])
    days = [(a + datetime.timedelta(days=k)).isoformat() for k in range((b - a).days + 1)]; n = len(days)
    d = {"time": days, "weather_code": [61 if k < WX["rainy"] else WX["code"] for k in range(n)], "temperature_2m_max": [WX["max"]] * n, "temperature_2m_min": [WX["min"]] * n,
         "apparent_temperature_max": [WX["max"] - 1] * n, "apparent_temperature_min": [WX["min"] - 2] * n, "wind_speed_10m_max": [15] * n}
    if "archive" in u: d["precipitation_sum"] = [4.0 if k < WX["rainy"] else 0 for k in range(n)]
    else: d["precipitation_probability_max"] = [70 if k < WX["rainy"] else 10 for k in range(n)]
    return route.fulfill(status=200, headers=H, body=json.dumps({"daily": d}))
def geo(route): return route.fulfill(status=200, headers=H, body=json.dumps({"results": [{"name": "Lisbon", "latitude": 38.7167, "longitude": -9.1333, "country": "Portugal", "admin1": "Lisbon"}]}))
def ai(route):
    r = route.request
    if "/outfits" in r.url: return route.fulfill(status=200, headers=H, body='{"looks":[],"model":"x"}')
    if "/inbox" in r.url: return route.fulfill(status=200, headers=H, body='{"updates":[]}')
    return route.fulfill(status=200, headers=H, body=json.dumps({"ok": True, "version": "1.10.0"}))
def b64(p): return "data:image/jpeg;base64," + base64.b64encode(open(p, "rb").read()).decode()
P = IMG + "prod/"
PIECES = [("hm", "Navy textured shirt", "Shirts", "navy", "cotton", "", "navy-shirt.jpg"), ("wo", "White oxford shirt", "Shirts", "white", "cotton oxford", "", "white-tee.jpg"),
  ("nt", "Grey tee", "T-shirts", "grey", "cotton", "", "grey-tee.jpg"), ("pk", "Pink tee", "T-shirts", "pink", "cotton", "", "pink-tee.jpg"), ("kn", "Navy merino crew neck", "Knitwear", "navy", "merino wool", "", "navy-tee.jpg"),
  ("uq", "Olive corduroy trousers", "Trousers", "olive", "corduroy", "", "olive-cords.jpg"), ("sc", "Stone chinos", "Trousers", "stone", "cotton twill", "", "stone-chinos.jpg"),
  ("sh", "Navy chino shorts", "Shorts", "navy", "cotton", "", "navy-linen.jpg"), ("jk", "Olive harrington jacket", "Jackets", "olive", "cotton", "", "olive-cords.jpg"),
  ("bl", "Navy blazer", "Blazers", "navy", "wool", "", "navy-shirt.jpg"), ("nb", "New Balance 530 sneakers", "Shoes", "white", "mesh", "sneakers", "nb530.jpg"), ("lf", "Brown penny loafers", "Shoes", "brown", "leather", "loafers", "nb530.jpg")]
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); ctx = await b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
        page = await ctx.new_page(); errs = []; page.on("pageerror", lambda e: errs.append(str(e)))
        await use_fonts(page); await page.route("http://drape-ai.test/**", ai); await page.route("https://api.open-meteo.com/**", wx); await page.route("https://archive-api.open-meteo.com/**", wx); await page.route("https://geocoding-api.open-meteo.com/**", geo)
        await page.goto("http://localhost:8000/"); await page.wait_for_timeout(200)
        closet = [{"id": i, "name": n, "type": t, "colour": c, "fabric": f, "kind": k, "photos": 1, "web": [0], "webSrc": ["https://example.com/" + i + ".jpg"], "pack": [0], "claude": "done"} for (i, n, t, c, f, k, _) in PIECES]
        await page.evaluate("""(c) => { localStorage.clear(); localStorage.setItem('clothes:ai', JSON.stringify({url:'http://drape-ai.test', code:'x', on:true, health:{version:'1.10.0'}})); localStorage.setItem('clothes:studio-auto', '"off"'); localStorage.setItem('clothes:closet', JSON.stringify(c)); }""", closet)
        for (i, n, t, c, f, k, ph) in PIECES: await page.evaluate("async ([id, u]) => { const b = await (await fetch(u)).blob(); await IDB.put(cKey({id}, 0), b); }", [i, b64(P + ph)])
        await page.reload(); await page.wait_for_timeout(600)
        today = datetime.date.today(); d0 = (today + datetime.timedelta(days=3)).isoformat(); d1 = (today + datetime.timedelta(days=7)).isoformat()
        # 1. a new trip: Lisbon, five days, for the city and an evening
        await page.click('.idx [data-act="packing"]'); await page.click('[data-act="trip-new"]'); await page.wait_for_selector("#tr-q")
        await page.fill("#tr-q", "Lisbon"); await page.press("#tr-q", "Enter"); await page.click('[data-act="trip-pick"][data-v="0"]'); await page.wait_for_timeout(150)
        await page.fill("#tr-from", d0); await page.dispatch_event("#tr-from", "change"); await page.fill("#tr-to", d1); await page.dispatch_event("#tr-to", "change")
        await page.click('[data-act="trip-for"][data-v="Evening"]'); await page.wait_for_timeout(100)
        await page.screenshot(path=OUT + "p1-new.png")
        await page.click('[data-act="trip-make"]'); await page.wait_for_function("S.tripId && !S.trip", timeout=8000); await page.wait_for_timeout(500)
        tr = await page.evaluate("TRIPS[0]"); print("1. trip:", tr["place"]["name"], tr["from"], tr["to"], tr["for"], tr["wxSrc"], "| packed:", tr["ids"])
        assert "api.open-meteo.com" in CALLS[-1] and "start_date=" + d0 in CALLS[-1] and tr["wxSrc"] == "forecast" and len(tr["days"]) == 5
        ids = tr["ids"]; assert "sh" not in ids and "jk" in ids and "kn" in ids and "lf" in ids and "nb" in ids and "bl" in ids, ids
        assert sum(1 for i in ids if i in ("uq", "sc")) >= 1 and len([i for i in ids if i in ("hm", "wo", "nt", "pk")]) <= 4
        L = tr["dayLooks"]; print("   days:", [(x["date"][5:], x["occ"], x["ids"]) for x in L]); assert len(L) == 5 and all(x["ids"] for x in L) and all(set(x["ids"]) <= set(ids) for x in L)
        tops = [[i for i in x["ids"] if i in ("hm", "wo", "nt", "pk")] for x in L]; assert all(not (set(tops[k]) & set(tops[k + 1])) for k in range(4)), tops
        assert L[3]["occ"] == "Evening"
        sub = await page.inner_text("main .sub"); print("   ", sub); assert "5 days. 9° to 16°, rain likely on 2 days." in sub
        basics = await page.locator(".pk-list button").all_inner_texts(); print("   basics:", basics); assert "6 underwear" in basics and "A small umbrella" in basics and "A belt" in basics
        await page.screenshot(path=OUT + "p2-trip.png", full_page=True)
        # 2. tick things off: kept
        n0 = await page.inner_text(".pk-h small"); await page.click('.pk-it[data-v="kn"]'); await page.click('.pk-list [data-v="b:Toiletries"]'); await page.wait_for_timeout(100)
        n1 = await page.inner_text(".pk-h small"); print("2. to pack:", n0, "->", n1); assert int(n0.split()[0]) - 2 == int(n1.split()[0])
        await page.reload(); await page.wait_for_timeout(500); assert await page.evaluate("TRIPS[0].ticked") == ["kn", "b:Toiletries"]
        # 3. Home's index shows it
        note = await page.inner_text('.idx [data-act="packing"]'); print("3. Home:", note.replace("\n", " | ")); assert "Lisbon" in note
        # 4. far away: last year's weather; a hot beach trip without swim shorts
        WX.update({"max": 31, "min": 23, "rainy": 0, "code": 0})
        await page.evaluate("""([a, b]) => tripMake({place:{name:'Tel Aviv', lat:32.08, lon:34.78}, from:a, to:b, for:['Beach']})""", [(today + datetime.timedelta(days=40)).isoformat(), (today + datetime.timedelta(days=43)).isoformat()])
        await page.wait_for_function("TRIPS.length === 2 && !S.trip", timeout=8000); t2 = await page.evaluate("TRIPS[0]")
        last = (today + datetime.timedelta(days=40 - 364)).isoformat(); print("4. far:", t2["wxSrc"], CALLS[-1].split("?")[0], "| packed:", t2["ids"], "| missing:", [m["k"] for m in t2["miss"]])
        assert "archive-api" in CALLS[-1] and "start_date=" + last in CALLS[-1] and t2["wxSrc"] == "last year"
        assert "sh" in t2["ids"] and "kn" not in t2["ids"] and "jk" not in t2["ids"] and "swim" in [m["k"] for m in t2["miss"]]
        await page.click('.idx [data-act="packing"]'); await page.click('[data-act="trip-open"][data-v="' + t2["id"] + '"]'); await page.wait_for_timeout(300)
        assert "last year's weather" in await page.inner_text("main .sub")
        await page.click('[data-act="trip-find"][data-v="swim"]'); await page.wait_for_timeout(200); q = await page.evaluate("[S.screen, Q.type, Q.text]"); print("   find it:", q); assert q == ["start", "Swimwear", "swim shorts"]
        # 5. remove a trip; backup carries trips
        bk = await page.evaluate("backupData().then((d) => d.more.trips.length)"); assert bk == 2
        await page.click('[data-act="hub"]'); await page.click('.idx [data-act="packing"]'); await page.click('[data-act="trip-open"][data-v="' + t2["id"] + '"]'); await page.click('[data-act="trip-del"]'); await page.wait_for_timeout(200)
        assert await page.evaluate("TRIPS.length") == 1
        await page.screenshot(path=OUT + "p3-list.png")
        assert not errs, errs; print("OK"); await b.close()
asyncio.run(main())
