# The image model's safety filter stops a try-on once (error 3030): the app tries once more by itself.
import asyncio, json, base64
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); IMG = HERE + "/img/"; OUT = HERE + "/out/"; os.makedirs(OUT, exist_ok=True)
from playwright.async_api import async_playwright
H = {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"}; n = {"tryon": 0}
JPG = open(IMG + "loafer.jpg", "rb").read()
def ai(route):
    r = route.request
    if "/tryon" in r.url:
        n["tryon"] += 1
        if n["tryon"] in (1, 3, 4): return route.fulfill(status=502, headers=H, body=json.dumps({"error": "AI error: 3030: Your output has been flagged. Please choose another prompt / input image combination"}))
        return route.fulfill(status=200, headers=H, body=json.dumps({"image": base64.b64encode(JPG).decode(), "type": "image/jpeg"}))
    return route.fulfill(status=200, headers=H, body=json.dumps({"ok": True, "version": "1.5.0"}))
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); page = await b.new_page(); errs = []; page.on("pageerror", lambda e: errs.append(str(e)))
        await page.route("**/fonts.googleapis.com/**", lambda r: r.abort()); await page.route("http://drape-ai.test/**", ai)
        await page.goto("http://localhost:8000/"); await page.wait_for_timeout(200)
        await page.evaluate("() => { localStorage.clear(); localStorage.setItem('clothes:ai', JSON.stringify({url:'http://drape-ai.test', code:'x', on:true, health:{version:'1.5.0'}})); }")
        await page.reload(); await page.wait_for_timeout(300)
        ph = await page.evaluate("fetch('/icon-192.png').then(r => r.blob()).then(b => shrinkPhoto(b))")
        item = {"id": "t1", "title": "Navy blazer", "type": "Blazers", "images": ["https://cdn.shopify.com/a.jpg"]}
        r1 = await page.evaluate("([i, ph]) => tryonFetch(i, ph).then(b => 'ok ' + b.size).catch(e => 'err ' + e.message)", [item, ph])
        print("flagged once, then drawn:", r1, "| calls", n["tryon"]); assert r1.startswith("ok") and n["tryon"] == 2
        r2 = await page.evaluate("([i, ph]) => tryonFetch(i, ph).then(b => 'ok ' + b.size).catch(e => 'err ' + e.message)", [item, ph])
        print("flagged twice:", r2, "| calls", n["tryon"]); assert r2 == "err the image AI's safety filter stopped this one" and n["tryon"] == 4
        assert not errs, errs; print("OK"); await b.close()
asyncio.run(main())
