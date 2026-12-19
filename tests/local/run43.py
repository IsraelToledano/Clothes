# 1.28 Clothes only, never a model: a shop photo not known to show the piece alone (from before 1.20, or sent without
# "packshots") is never shown: not as the main photo, not on the piece's page, not in "More photos from the web";
# the piece waits for its studio photo instead. A packshot is shown. "Find it online" shows the store's own search
# results without a photo (only the catalog's checked photos are shown).
import asyncio, json, base64
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); IMG = HERE + "/img/"; OUT = HERE + "/out/"; os.makedirs(OUT, exist_ok=True)
from playwright.async_api import async_playwright
from fonts import use_fonts
H = {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"}
def ai(route):
    r = route.request
    if "/find" in r.url:
        return route.fulfill(status=200, headers=H, body=json.dumps({"products": [{"title": "Store sneaker", "store": "Some Store", "url": "https://example.com/p/1", "image": "https://example.com/model.jpg", "price": 90, "currency": "USD"}]}))
    if "/inbox" in r.url: return route.fulfill(status=200, headers=H, body='{"updates":[]}')
    if "/backup" in r.url: return route.fulfill(status=200, headers=H, body='{"ok":true,"bytes":10,"items":1}')
    return route.fulfill(status=200, headers=H, body=json.dumps({"ok": True, "version": "1.12.0"}))
def b64(p): return "data:image/jpeg;base64," + base64.b64encode(open(p, "rb").read()).decode()
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); ctx = await b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2); page = await ctx.new_page()
        errs = []; page.on("pageerror", lambda e: errs.append(str(e)))
        await use_fonts(page); await page.route("http://drape-ai.test/**", ai)
        await page.goto("http://localhost:8000/"); await page.wait_for_timeout(200)
        old = "https://example.com/old-on-a-model.jpg"; alone = "https://example.com/packshot.jpg"
        closet = [
          # photo 0 his own, 1-2 old shop photos (may show a model), not kept: one more address
          {"id": "nb", "name": "New Balance 530", "brand": "New Balance", "type": "Shoes", "colour": "white", "photos": 3, "web": [1, 2], "webSrc": [old, old + "?2"], "webPhotos": [old, old + "?2", old + "?3"], "claude": "done"},
          # photo 0 his own, 1 a packshot, 2 an old shop photo
          {"id": "pk", "name": "Court Borough", "brand": "Nike", "type": "Shoes", "colour": "white", "photos": 3, "web": [1, 2], "webSrc": [alone, old], "pack": [1], "webPhotos": [alone, old, alone + "?more"], "webAlone": [alone, alone + "?more"], "claude": "done"}]
        await page.evaluate("""(c) => { localStorage.clear(); localStorage.setItem('clothes:ai', JSON.stringify({url:'http://drape-ai.test', code:'x', on:true, health:{version:'1.12.0'}})); localStorage.setItem('clothes:studio-auto', '"off"'); localStorage.setItem('clothes:closet', JSON.stringify(c)); }""", closet)
        await page.reload(); await page.wait_for_timeout(300)
        for id_ in ["nb", "pk"]:
            for k in range(3): await page.evaluate("async ([id, k, u]) => { const b = await (await fetch(u)).blob(); await IDB.put(cKey({id}, k), b); }", [id_, k, b64(IMG + ("worn-navy-linen.jpg" if k == 0 else "prod/navy-linen.jpg"))])
        await page.reload(); await page.wait_for_timeout(500)
        # 1. the main photo: never the old shop photo; the packshot is
        c = await page.evaluate("CLOSET.map((x) => [x.id, coverN(x), coverKind(x)])"); print("1.", c)
        assert c == [["nb", -1, "none"], ["pk", 1, "pack"]]
        # 2. a piece whose only shop photos may show a model gets a studio photo
        assert await page.evaluate("studioWanted(CLOSET[0])") and not await page.evaluate("studioWanted(CLOSET[1])")
        # 3. the piece's page: his own photo only, no old shop photos, no "more photos from the web"
        await page.evaluate("S.screen = 'closet'; S.citem = 'nb'; render()"); await page.wait_for_timeout(500)
        n = await page.locator(".ci-pics .web-ph").count(); web = await page.locator(".pc-web img").count(); print("3. nb photos", n, "web", web)
        assert n == 1 and web == 0
        await page.screenshot(path=OUT + "run43-nb.png")
        # 4. the packshot piece: the packshot and his photo, the other packshot address offered, the old one not
        await page.evaluate("S.citem = 'pk'; render()"); await page.wait_for_timeout(500)
        n = await page.locator(".ci-pics .web-ph").count(); srcs = await page.locator(".pc-web img").evaluate_all("(l) => l.map((x) => x.getAttribute('src'))"); print("4. pk photos", n, "web", srcs)
        assert n == 2 and srcs == [alone + "?more"]
        # 5. Find it online: the store's own results come without a photo
        await page.evaluate("closetFind(CLOSET.find((x) => x.id === 'pk'))"); await page.wait_for_function("S.cfound && S.cfound.state !== 'busy' || (S.cfound && S.cfound.web.length)", timeout=15000); await page.wait_for_timeout(400)
        rows = await page.locator(".cm-list .cm").count(); imgs = await page.evaluate("[...document.querySelectorAll('.cm-list .cm img')].map((x) => x.getAttribute('src')).filter((s) => s.includes('example.com'))")
        print("5. results", rows, "store photos shown", imgs); assert rows >= 1 and imgs == []
        await page.screenshot(path=OUT + "run43-find.png", full_page=True)
        # 6. making a packshot from the web the main photo keeps it a packshot
        await page.evaluate("closetUpdate('pk', {cover:1})"); assert await page.evaluate("coverKind(CLOSET[1])") == "pack"
        assert not errs, errs
        print("OK"); await b.close()
asyncio.run(main())
