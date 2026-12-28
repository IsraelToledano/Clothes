# 1.29 Photos up close: in Edit the look a long press on a photo pops it up big and stays until a tap; it doesn't pick the
# piece, a tap still does, scrolling isn't a hold. Shoes are cut to the shoes themselves and get more room; a photo with
# no plain background is left as it is. The hint goes after the first hold.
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
        cdp = await ctx.new_cdp_session(page)
        async def touch(kind, x=0, y=0): await cdp.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": [] if kind == "touchEnd" else [{"x": x, "y": y}]})
        async def mid(sel):
            await page.locator(sel).scroll_into_view_if_needed(); r = await page.locator(sel).bounding_box(); return r["x"] + r["width"] / 2, r["y"] + r["height"] / 2
        async def hold(sel, ms=600):
            x, y = await mid(sel); await touch("touchStart", x, y); await page.wait_for_timeout(ms); seen = await page.locator("#peek").count(); await touch("touchEnd"); await page.wait_for_timeout(500); return seen
        peek = lambda: page.locator("#peek").count()
        await page.click('[data-act="td-edit"]'); await page.wait_for_selector(".td-edit"); await page.wait_for_timeout(500)
        assert "Hold it to see it bigger" in await page.inner_text(".td-edit")
        # 1. the shoes: cut to the piece, in the plate and in the row; so are the other pieces (1.32)
        sh = await page.evaluate("""() => { const f = (q) => { const i = document.querySelector(q), r = i.getBoundingClientRect(), k = Math.min(r.width / i.naturalWidth, r.height / i.naturalHeight); return {nat:[i.naturalWidth, i.naturalHeight], shown:[Math.round(i.naturalWidth * k), Math.round(i.naturalHeight * k)]}; };
          return {plate:f('.td-edit .pl-shoes img'), tile:f('.te-pc[data-v="nb"] img'), shirt:f('.te-pc[data-v="hm"] img'), same:cover(CLOSET.find((x) => x.id === 'hm')) === document.querySelector('.te-pc[data-v="hm"] img').src}; }""")
        print("1. shoes:", sh); assert sh["plate"]["nat"][1] < 1200 and sh["plate"]["shown"][0] >= 90 and sh["tile"]["shown"][0] >= 100 and sh["shirt"]["nat"][0] < 900 and sh["same"]   # 1.32: every piece is cut close
        await page.screenshot(path=OUT + "z1-edit.png")
        # 2. where the piece is: a white shoe on white is found by its edges; a busy background or a full photo is left alone
        bx = await page.evaluate("""() => { const mk = (draw) => { const c = document.createElement('canvas'); c.width = 180; c.height = 240; const g = c.getContext('2d'); g.fillStyle = '#fff'; g.fillRect(0, 0, 180, 240); draw(g); return pieceBox(g.getImageData(0, 0, 180, 240).data, 180, 240); };
          return [mk((g) => { g.strokeStyle = '#f4f4f4'; g.lineWidth = 2; g.strokeRect(30, 100, 120, 50); }), mk((g) => { const k = g.createLinearGradient(0, 0, 180, 240); k.addColorStop(0, '#abc'); k.addColorStop(1, '#321'); g.fillStyle = k; g.fillRect(0, 0, 180, 240); }), mk((g) => { g.fillStyle = '#123'; g.fillRect(5, 5, 170, 230); }), mk(() => {})]; }""")
        print("2. boxes:", bx); assert bx[1:] == [None, None, None] and bx[0]["x"] * 180 <= 29 and bx[0]["y"] * 240 <= 99 and (bx[0]["x"] + bx[0]["w"]) * 180 >= 151 and bx[0]["h"] < .35
        # 3. hold: it pops up while the finger is down, stays after, picks nothing; a tap closes it
        before = await page.evaluate("S.tdEdit.ids.slice()")
        assert await hold('.te-pc[data-v="uq"]') == 1 and await peek() == 1 and await page.evaluate("S.tdEdit.ids") == before
        assert "Olive corduroy trousers" in await page.inner_text("#peek"); await page.screenshot(path=OUT + "z2-peek.png")
        await page.touchscreen.tap(195, 300); await page.wait_for_timeout(200); assert await peek() == 0 and await page.locator(".td-edit").count() == 1 and await page.evaluate("S.tdEdit.ids") == before
        # the shoes in the plate: big, and the piece's page doesn't open
        assert await hold(".td-edit .pl-shoes") == 1 and not await page.evaluate("S.citem")
        w = await page.evaluate("(() => { const i = document.querySelector('#peek img'), r = i.getBoundingClientRect(); return Math.round(i.naturalWidth * Math.min(r.width / i.naturalWidth, r.height / i.naturalHeight)); })()")
        print("3. shoes held, width:", w); assert w > 280; await page.screenshot(path=OUT + "z3-peek-shoes.png")
        await page.keyboard.press("Escape"); assert await peek() == 0
        # 4. a short tap still picks; a scroll isn't a hold
        await page.tap('.te-pc[data-v="sc"]'); await page.wait_for_timeout(600); ids = await page.evaluate("S.tdEdit.ids"); assert await peek() == 0 and ("sc" in ids) != ("sc" in before), ids
        x, y = await mid('.te-pc[data-v="nt"]'); ids = await page.evaluate("S.tdEdit.ids.slice()")
        await touch("touchStart", x, y); await touch("touchMove", x - 30, y); await page.wait_for_timeout(600); n = await peek(); await touch("touchEnd"); await page.wait_for_timeout(200)
        assert n == 0 and await peek() == 0 and await page.evaluate("S.tdEdit.ids") == ids; print("4. tap picks, scroll is quiet")
        # 5. the hint is gone; Home's plate has the hold too, and a tap there still opens the piece
        await page.click('[data-act="te-close"]'); await page.click('[data-act="td-edit"]'); assert "Hold a photo" not in await page.inner_text(".td-edit"); await page.click('[data-act="te-close"]')
        assert await hold(".plate .pl-top") == 1 and not await page.evaluate("S.citem"); await page.click(".peek-x"); assert await peek() == 0
        await page.tap(".plate .pl-shoes"); await page.wait_for_timeout(300); assert await page.evaluate("S.citem") == "nb" and await peek() == 0
        assert not errs, errs; print("OK"); await b.close()
asyncio.run(main())
