# A closet from 1.12 (never backed up, never changed since) goes up by itself after the app opens.
import asyncio, json
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); IMG = HERE + "/img/"; OUT = HERE + "/out/"; os.makedirs(OUT, exist_ok=True)
from playwright.async_api import async_playwright
H = {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"}; puts = []
def ai(route):
    r = route.request
    if "/backup" in r.url and r.method == "PUT": puts.append(r.url); return route.fulfill(status=200, headers=H, body=json.dumps({"ok": True, "bytes": len(r.post_data_buffer), "items": 1}))
    return route.fulfill(status=200, headers=H, body=json.dumps({"ok": True, "version": "1.5.0"}))
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); page = await b.new_page(); errs = []; page.on("pageerror", lambda e: errs.append(str(e)))
        await page.route("**/fonts.googleapis.com/**", lambda r: r.abort()); await page.route("http://drape-ai.test/**", ai)
        await page.goto("http://localhost:8000/"); await page.wait_for_timeout(200)
        await page.evaluate("""() => { localStorage.clear(); localStorage.setItem('clothes:ai', JSON.stringify({url:'http://drape-ai.test', code:'x', on:true, health:{version:'1.5.0'}}));
          localStorage.setItem('clothes:closet', JSON.stringify([{id:'cmwx91tb00', name:'New Balance white and grey athletic sneakers', type:'Shoes', brand:'New Balance', photos:0}])); }""")
        await page.reload(); await page.wait_for_timeout(10500)
        st = await page.evaluate("[CLOUD.at > 0, CLOUD.dirty, cloudLine()]"); print("after opening:", st, "| PUTs:", len(puts)); assert st[0] and not st[1] and len(puts) == 1
        assert not errs, errs; print("OK"); await b.close()
asyncio.run(main())
