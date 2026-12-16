# Claude's update in the inbox: the app applies it by itself when it opens, and takes it out of the inbox.
import asyncio, json
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); IMG = HERE + "/img/"; OUT = HERE + "/out/"; os.makedirs(OUT, exist_ok=True)
from playwright.async_api import async_playwright
JPG = open(IMG + "loafer.jpg", "rb").read(); H = {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"}
inbox = {"k": [{"key": "1795722621300", "body": {"kind": "drape-closet-update", "person": "Me", "items": [{"id": "cmwx91tb00", "set": {"name": "New Balance 530 White/Silver/Navy", "brand": "New Balance", "model": "530 · MR530SG"}, "info": "Most likely the 530 White/Silver/Navy.", "links": [{"title": "Laced", "url": "https://www.laced.com/products/new-balance-530-white-silver-navy"}], "photos": ["https://images.laced.com/a.jpg", "https://images.laced.com/b.jpg"]}]}}]}
calls = []
def ai(route):
    r = route.request; calls.append((r.method, r.url.split("drape-ai.test")[1], r.headers.get("x-drape-code")))
    if "/inbox" in r.url and r.method == "GET": return route.fulfill(status=200, headers=H, body=json.dumps({"updates": inbox["k"]}))
    if "/inbox" in r.url and r.method == "DELETE": inbox["k"] = []; return route.fulfill(status=200, headers=H, body='{"ok":true}')
    if "/img" in r.url: return route.fulfill(status=200, headers={"Content-Type": "image/jpeg", "Access-Control-Allow-Origin": "*"}, body=JPG)
    if "/backup" in r.url: return route.fulfill(status=200, headers=H, body='{"ok":true,"bytes":10,"items":1}')
    return route.fulfill(status=200, headers=H, body=json.dumps({"ok": True, "version": "1.6.0"}))
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); page = await b.new_page(viewport={"width": 390, "height": 844}); errs = []; page.on("pageerror", lambda e: errs.append(str(e)))
        await page.route("**/fonts.googleapis.com/**", lambda r: r.abort()); await page.route("http://drape-ai.test/**", ai)
        await page.route("https://images.laced.com/**", lambda r: r.fulfill(status=200, headers={"Content-Type": "image/jpeg"}, body=JPG))
        await page.goto("http://localhost:8000/"); await page.wait_for_timeout(200)
        await page.evaluate("""() => { localStorage.clear(); localStorage.setItem('clothes:ai', JSON.stringify({url:'http://drape-ai.test', code:'x', on:true, health:{version:'1.6.0'}}));
          localStorage.setItem('clothes:closet', JSON.stringify([{id:'cmwx91tb00', name:'New Balance white and grey athletic sneakers', type:'Shoes', brand:'New Balance', size:'40.5', photos:0}])); }""")
        await page.reload()
        await page.wait_for_function("CLOSET[0].model", timeout=8000); await page.wait_for_timeout(600)
        it = await page.evaluate("CLOSET[0]"); print("applied by itself:", it["name"], "|", it["model"], "| size", it["size"], "| photos", it["photos"], "| claude", it["claude"])
        assert it["model"] == "530 · MR530SG" and it["size"] == "40.5" and it["photos"] == 2 and it["claude"] == "done"
        dels = [c for c in calls if c[0] == "DELETE"]; print("taken out of the inbox:", dels[0][1]); assert len(dels) == 1 and "person=Me" in dels[0][1] and dels[0][2] == "x"
        await page.click('.hub-tile[data-act="closet"]'); await page.wait_for_timeout(500)
        note = await page.inner_text(".screen"); assert "Claude's update came in: New Balance 530 White/Silver/Navy" in note
        n_get = len([c for c in calls if c[0] == "GET" and "/inbox" in c[1]]); print("inbox looked at", n_get, "times")
        await page.screenshot(path=OUT + "e1-inbox.png")
        snap = await page.evaluate("askSnapshot()"); print([l for l in snap.split("\n") if "INBOX" in l][0][:200])
        assert not errs, errs; print("OK"); await b.close()
asyncio.run(main())
