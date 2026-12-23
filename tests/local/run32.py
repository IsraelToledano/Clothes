# 1.18 look: Home, the closet as a shop, a piece, Looks, Find something new and its Mood sheet. Screenshots to review.
import asyncio, json, base64, sys
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); IMG = HERE + "/img/"; OUT = HERE + "/out/"; os.makedirs(OUT, exist_ok=True)
from playwright.async_api import async_playwright
from fonts import use_fonts
H = {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"}
P = IMG + "prod/"
PIECES = [  # id, name, type, colour, brand, own photo, shop photo, claude
  ("hm", "H&M Regular Fit Textured Shirt, Navy", "Overshirts", "navy", "H&M", IMG + "worn-navy-shirt.jpg", P + "navy-shirt.jpg", "done"),
  ("uq", "UNIQLO Corduroy Easy Ankle Pants, Olive", "Trousers", "olive", "UNIQLO", IMG + "worn-olive-cords.jpg", P + "olive-cords.jpg", "done"),
  ("nt", "Nautica Performance Tee, light grey", "T-shirts", "light grey", "Nautica", IMG + "worn-grey-tee.jpg", P + "grey-tee.jpg", "done"),
  ("nb", "New Balance 530 White/Silver/Navy", "Shoes", "white, silver and navy", "New Balance", None, P + "nb530.jpg", "done"),
  ("pk", "Pink crew neck t-shirt", "T-shirts", "dusty pink", "", IMG + "worn-pink-tee.jpg", P + "pink-tee.jpg", "done"),
  ("ut", "Navy crew neck t-shirt", "T-shirts", "navy", "UNIQLO", IMG + "worn-navy-tee.jpg", None, ""),
  ("ln", "Navy linen trousers", "Trousers", "navy", "", IMG + "worn-navy-linen.jpg", None, ""),
  ("sc", "Stone chinos", "Trousers", "stone", "", None, P + "stone-chinos.jpg", "done"),
]
LOOKS = {"looks": [{"title": "Navy over olive", "ids": ["hm", "nt", "uq", "nb"], "why": "A navy layer over grey and olive keeps three quiet colours together; the white sneaker lightens it."},
                   {"title": "Soft pink, easy", "ids": ["pk", "sc", "nb"], "why": "Dusty pink against stone is warm and calm, with nothing competing."},
                   {"title": "All navy", "ids": ["ut", "ln", "nb"], "why": "Tonal navy, linen and cotton, the sneaker as the only contrast."}], "model": "gemma-4-26b-a4b-it"}
def ai(route):
    r = route.request
    if "/outfits" in r.url: return route.fulfill(status=200, headers=H, body=json.dumps(LOOKS))
    if "/inbox" in r.url: return route.fulfill(status=200, headers=H, body='{"updates":[]}')
    if "/backup" in r.url: return route.fulfill(status=200, headers=H, body='{"ok":true,"bytes":10,"items":1}')
    return route.fulfill(status=200, headers=H, body=json.dumps({"ok": True, "version": "1.7.0"}))
def b64(p): return "data:image/jpeg;base64," + base64.b64encode(open(p, "rb").read()).decode()
async def main():
    only = sys.argv[1:]  # e.g. hub closet piece looks start moods
    async with async_playwright() as p:
        b = await p.chromium.launch(); ctx = await b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True); page = await ctx.new_page()
        errs = []; page.on("pageerror", lambda e: errs.append(str(e)))
        await use_fonts(page); await page.route("http://drape-ai.test/**", ai)
        await page.goto("http://localhost:8000/"); await page.wait_for_timeout(200)
        closet = []
        for (id_, name, type_, colour, brand, own, shop, cl) in PIECES:
            n = (1 if own else 0) + (1 if shop else 0)
            it = {"id": id_, "name": name, "type": type_, "colour": colour, "brand": brand, "photos": n, "claude": cl}
            if shop: it["web"] = it["pack"] = [n - 1]; it["webSrc"] = ["https://example.com/" + id_ + ".jpg"]
            if id_ == "hm": it.update({"model": "Regular Fit Textured shirt · product 1256616 · navy", "info": "H's Regular Fit Textured shirt, read from your care tag: a shirt in a textured weave that you wear open as an overshirt. 90% cotton, 10% polyester.", "details": ["Turn-down collar, classic button front", "Yoke at the back", "Long sleeves, buttoned cuffs"], "links": [{"title": "H&M", "url": "https://www2.hm.com"}]})
            closet.append(it)
        await page.evaluate("""(c) => { localStorage.clear(); localStorage.setItem('clothes:ai', JSON.stringify({url:'http://drape-ai.test', code:'x', on:true, health:{version:'1.7.0'}}));
          localStorage.setItem('clothes:prefs', JSON.stringify({budget:'any', size:'S', shoe:'40', shipIL:true, sizeSet:true, me:{height:'short', build:'slim', fit:'slim', skin:'fair'}}));
          localStorage.setItem('clothes:query', JSON.stringify({type:'Polos', styles:['Tailored','Quiet luxury'], text:'', mode:'style'}));
          localStorage.setItem('clothes:closet', JSON.stringify(c)); }""", closet)
        await page.reload(); await page.wait_for_timeout(300)
        for (id_, name, type_, colour, brand, own, shop, cl) in PIECES:
            k = 0
            for f in [own, shop]:
                if f:
                    await page.evaluate("async ([id, k, u]) => { const b = await (await fetch(u)).blob(); await IDB.put(cKey({id}, k), b); }", [id_, k, b64(f)]); k += 1
        await page.reload(); await page.wait_for_timeout(1500)
        shots = {}
        async def shot(name, full=False):
            path = OUT + f"v18-{name}.png"; await page.screenshot(path=path, full_page=full); shots[name] = path
        await shot("hub", True)
        await page.click('.idx [data-act="closet"]'); await page.wait_for_timeout(900); await shot("closet", True)
        await page.click('[data-act="closet-ways"]'); await page.wait_for_timeout(300); await shot("ways"); await page.click('[data-act="closet-ways-close"]')
        await page.click('[data-act="closet-open"][data-v="hm"]'); await page.wait_for_timeout(700); await shot("piece")
        await page.evaluate("document.querySelector('.sheet').scrollTop = 900"); await page.wait_for_timeout(200); await shot("piece2")
        await page.click('[data-act="closet-close"]'); await page.wait_for_timeout(200)
        await page.click('[data-act="closet-back"]'); await page.wait_for_timeout(300)
        await page.click('.idx [data-act="outfits"]'); await page.wait_for_function("S.looks && S.looks.state === 'done'", timeout=8000); await page.wait_for_timeout(900); await shot("looks"); await shot("looks-full", True)
        await page.click('[data-act="hub"]'); await page.wait_for_timeout(300)
        await page.click('.idx [data-act="discover"]'); await page.wait_for_timeout(400); await shot("start")
        await page.click('[data-act="moods"]'); await page.wait_for_timeout(300); await shot("moods")
        print(json.dumps({"errs": errs, "looks": await page.evaluate("S.looks && S.looks.list.map((l) => l.title)")}))
        await b.close()
asyncio.run(main())
