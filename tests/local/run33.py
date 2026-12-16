# 1.18 look, the other screens: the cards, a card's details, Saved, About you, people, adding a piece (+ another photo), the lightbox.
import asyncio, json, base64
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); IMG = HERE + "/img/"; OUT = HERE + "/out/"; os.makedirs(OUT, exist_ok=True)
from playwright.async_api import async_playwright
from fonts import use_fonts
H = {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"}
def ai(route):
    r = route.request
    if "/closet" in r.url: return route.fulfill(status=200, headers=H, body=json.dumps({"items": [{"name": "Navy linen trousers", "type": "Trousers", "kind": "trousers", "colour": "navy", "fabric": "linen", "brand": ""}], "model": "t", "ms": 5}))
    if "/inbox" in r.url: return route.fulfill(status=200, headers=H, body='{"updates":[]}')
    if "/backup" in r.url: return route.fulfill(status=200, headers=H, body='{"ok":true,"bytes":10,"items":1}')
    return route.fulfill(status=200, headers=H, body=json.dumps({"ok": True, "version": "1.7.0"}))
MK = """async (u) => { const b = await (await fetch(u)).blob(); return new File([b], 'p.jpg', {type:'image/jpeg'}); }"""
def b64(p): return "data:image/jpeg;base64," + base64.b64encode(open(p, "rb").read()).decode()
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); ctx = await b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True); page = await ctx.new_page()
        errs = []; page.on("pageerror", lambda e: errs.append(str(e)))
        await use_fonts(page); await page.route("http://drape-ai.test/**", ai)
        await page.route("https://cdn.shopify.com/**", lambda r: r.fulfill(status=200, headers={"Content-Type": "image/jpeg"}, body=open(IMG + "prod/navy-shirt.jpg", "rb").read()))
        await page.goto("http://localhost:8000/"); await page.wait_for_timeout(200)
        await page.evaluate("""() => { localStorage.clear(); localStorage.setItem('clothes:ai', JSON.stringify({url:'http://drape-ai.test', code:'x', on:true, health:{version:'1.7.0'}}));
          localStorage.setItem('clothes:prefs', JSON.stringify({budget:'any', size:'S', shoe:'40', shipIL:true, sizeSet:true, me:{height:'short', build:'slim', fit:'slim', skin:'fair'}}));
          localStorage.setItem('clothes:query', JSON.stringify({type:'Shirts', styles:['Tailored'], text:'', mode:'style'})); }""")
        await page.reload(); await page.wait_for_timeout(500)
        async def shot(n, full=False): await page.screenshot(path=OUT + f"v18-{n}.png", full_page=full)
        await page.click('.hub-tile[data-act="discover"]'); await page.click('[data-act="go"]'); await page.wait_for_selector("#card", timeout=15000); await page.wait_for_timeout(1500); await shot("cards")
        await page.keyboard.press("ArrowRight"); await page.wait_for_timeout(1200)
        await page.evaluate("ACTIONS.details ? 0 : 0")
        btn = page.locator('.idea-body.row, [data-act="details"]').first
        if await btn.count(): await btn.click(); await page.wait_for_timeout(1200); await shot("detail"); await page.keyboard.press("Escape"); await page.evaluate("S.detail = null; render()")
        await page.evaluate("ACTIONS['save-toggle'] ? 0 : 0")
        await page.evaluate("S.screen = 'saved'; render()"); await page.wait_for_timeout(500); await shot("saved")
        await page.evaluate("S.screen = 'profile'; render()"); await page.wait_for_timeout(300); await shot("profile", True)
        await page.evaluate("S.screen = 'closet'; S.people = true; render()"); await page.wait_for_timeout(300); await shot("people"); await page.evaluate("S.people = false; render()")
        # adding a piece, then another photo of it
        await page.evaluate(f"(async () => {{ const f = await ({MK})('{b64(IMG + 'worn-navy-linen.jpg')}'); await closetFromPhotos([f], 'piece'); }})()"); await page.wait_for_timeout(600)
        await page.evaluate(f"(async () => {{ const f = await ({MK})('{b64(IMG + 'prod/navy-linen.jpg')}'); CLOSET_IN.dataset.mode = 'extra'; const dt = new DataTransfer(); dt.items.add(f); CLOSET_IN.files = dt.files; CLOSET_IN.dispatchEvent(new Event('change')); }})()"); await page.wait_for_timeout(800)
        extra = await page.evaluate("(S.cadd.extra || []).length"); print("extra photos in the review:", extra)
        await shot("add-review")
        await page.click('[data-act="closet-save"]'); await page.wait_for_timeout(700)
        it = await page.evaluate("CLOSET[0]"); print("saved:", it["name"], it["photos"])
        await page.click(f'[data-act="closet-open"][data-v="{it["id"]}"]'); await page.wait_for_timeout(700); await shot("piece-new")
        await page.click(".pc-gal .web-ph >> nth=1"); await page.wait_for_timeout(400); await shot("lightbox")
        await page.click('[data-act="cphoto-main"]'); await page.wait_for_timeout(500)
        print("cover now:", await page.evaluate(f"coverN(CLOSET.find((x) => x.id === '{it['id']}'))"))
        await page.click('[data-act="closet-close"]'); await page.wait_for_timeout(500); await shot("closet-after")
        print(json.dumps({"errs": errs})); await b.close()
asyncio.run(main())
