# 1.43, the design pass: what must stay true of the layout, on a narrow, a small and a usual phone.
import asyncio, json, os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); IMG = HERE + "/img/prod/"; OUT = HERE + "/out/"; os.makedirs(OUT, exist_ok=True)
from playwright.async_api import async_playwright
from fonts import use_fonts
H = {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"}
C = [("tee", "Grey tee", "T-shirts", "", "grey-tee"), ("shirt", "Navy shirt", "Shirts", "", "navy-shirt"), ("pink", "Pink tee", "T-shirts", "UNIQLO", "pink-tee"), ("cords", "Olive cords", "Trousers", "", "olive-cords"), ("nb", "White sneakers", "Shoes", "New Balance", "nb530")]
OVER = "([a, b]) => { const r = (q) => [...document.querySelectorAll(q)].map((e) => e.getBoundingClientRect()).filter((x) => x.width); return r(a).some((x) => r(b).some((y) => x.left < y.right - 1 && y.left < x.right - 1 && x.top < y.bottom - 1 && y.top < x.bottom - 1)); }"
def ai(route):
    u = route.request.url
    return route.fulfill(status=200, headers=H, body='{"updates":[]}' if "/inbox" in u else '{"ok":true,"bytes":10,"items":1}' if "/backup" in u else '{"ok":true,"version":"1.7.0"}')
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch()
        async def phone(w, h):
            ctx = await b.new_context(viewport={"width": w, "height": h}, is_mobile=True, has_touch=True); page = await ctx.new_page(); errs = []; page.on("pageerror", lambda e: errs.append(str(e)))
            await use_fonts(page); await page.route("http://drape-ai.test/**", ai)
            await page.route("https://cdn.shopify.com/**", lambda r: r.fulfill(status=200, headers={"Content-Type": "image/jpeg"}, body=open(IMG + "navy-shirt.jpg", "rb").read()))
            await page.goto("http://localhost:8000/")
            await page.evaluate("""(c) => { localStorage.clear(); const s = (k, v) => localStorage.setItem('clothes:' + k, JSON.stringify(v)); s('studio-auto', 'off'); s('ai', {url:'http://drape-ai.test', code:'x', on:true, health:{version:'1.7.0'}});
              s('query', {type:'Shirts', styles:['Tailored'], text:'', mode:'style'}); s('cloud', {at:Date.now(), items:1, bytes:10});
              s('closet', c.map(([id, name, type, brand]) => ({id, name, type, brand, colour:'', photos:1, pack:[0], web:[0], webSrc:['x'], claude:'done'}))); }""", C)
            await page.route("**/img-t/*", lambda r: r.fulfill(status=200, headers={"Content-Type": "image/jpeg"}, body=open(IMG + r.request.url.split("/")[-1] + ".jpg", "rb").read())); await page.reload()
            await page.evaluate("(c) => Promise.all(c.map(async ([id, , , , f]) => IDB.put(cKey({id}, 0), await (await fetch('/img-t/' + f)).blob())))", C)
            await page.reload(); await page.wait_for_timeout(900)
            over = lambda x, y: page.evaluate(OVER, [x, y]); shot = lambda n: page.screenshot(path=OUT + f"v143-{w}-{n}.png")
            # 1. nothing wider than the phone, on any screen; the icons at the top are on the text's margin
            for s in ["hub", "closet", "outfits", "inspo", "packing", "missing", "start", "saved", "profile"]:
                await page.evaluate("(s) => { S.screen = s; window.scrollTo(0, 0); render(); }", s); await page.wait_for_timeout(200); await shot(s)
                assert await page.evaluate("document.documentElement.scrollWidth <= innerWidth"), (w, s, "wider than the phone")
                if s == "profile": assert await page.evaluate("[...document.querySelectorAll('#about .chips')].every((g) => new Set([...g.children].map((c) => c.offsetTop)).size === 1 && [...g.children].every((c) => c.scrollWidth <= c.clientWidth))"), (w, "About you: one line a row, no text cut")
            # 2. the chosen tab's line is inside the row that scrolls
            await page.evaluate("S.screen = 'closet'; render()"); await page.wait_for_timeout(300)
            assert await page.evaluate("(() => { const t = document.querySelector('.c-tab[aria-pressed=\"true\"]'), n = t.parentNode; return t.getBoundingClientRect().bottom <= n.getBoundingClientRect().top + n.clientHeight + .5 && parseFloat(getComputedStyle(t).borderBottomWidth) >= 1; })()")
            # 3. the brand's line: in a row where a piece has one, in both (names level); else in none. One piece is "1 piece"
            rows = await page.evaluate("(() => { const c = [...document.querySelectorAll('.cl-cols .sv-card')]; return c.map((x) => [x.dataset.v, !!x.querySelector('.sv-b'), Math.round(x.querySelector('.sv-t').getBoundingClientRect().top)]); })()"); print(w, rows)
            brand = {c[0]: c[3] for c in C}
            for k in range(0, len(rows), 2):
                r = rows[k:k + 2]; assert all(x[1] == any(brand[y[0]] for y in r) for x in r) and len({x[2] for x in r}) == 1, r
            assert "(1 piece," in await page.evaluate("cloudLine()")
            # 4. a sheet comes up once: opening it, not at a redraw
            await page.evaluate("S.citem = 'tee'; render()"); assert await page.locator(".scrim.in").count() == 1
            await page.evaluate("render()"); assert await page.locator(".scrim.in").count() == 0
            await page.evaluate("S.citem = null; S.cways = true; render()"); assert await page.locator(".scrim.in").count() == 1; await page.evaluate("S.cways = false; render()")
            # 5. a message is beside the round button and over nothing to press in the photo view
            await page.evaluate("S.citem = 'tee'; render(); ACTIONS['cphoto-open'](document.querySelector('[data-act=\"cphoto-open\"]')); toast('Added to your closet'); render()"); await page.wait_for_timeout(300); await shot("lightbox")
            assert await page.locator(".lb-acts button").count() and not await over(".toast", ".lb-acts button") and not await over(".toast", "#askFab")
            await page.evaluate("S.lightbox = null; S.citem = null; toast('x '.repeat(70)); render()"); assert not await over(".toast", "#askFab"), "a long message wraps"
            # 6. the swipe card: name (up to two lines) and buttons in sight, none under the round button
            await page.evaluate("S.toast = null; S.screen = 'start'; render(); window.scrollTo(0, 0)"); await page.click('[data-act="go"]'); await page.wait_for_selector("#card", timeout=15000); await page.wait_for_timeout(600); await shot("card")
            assert not await over(".acts button", "#askFab") and not await over(".card-info .idea-title", "#askFab")
            if h > 600: assert await page.evaluate("document.getElementById('idea-t').offsetHeight > 62 || document.querySelector('.acts').getBoundingClientRect().bottom <= innerHeight + 1")
            await page.evaluate("toast('Saved'); render()"); assert not await over(".toast", ".acts button")
            assert not errs, errs; await ctx.close()
        await asyncio.gather(phone(320, 568), phone(360, 640), phone(390, 844)); print("OK"); await b.close()
asyncio.run(main())
