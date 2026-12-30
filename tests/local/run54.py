# 1.37: a look always has its essentials: shoes (even when the AI stylist leaves them out, or the weather rules out every
# pair), something warm on a cool day, and editing today's look can't drop the shoes.
import asyncio, os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from playwright.async_api import async_playwright
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); page = await (await b.new_context(viewport={"width": 390, "height": 844})).new_page(); errs = []; page.on("pageerror", lambda e: errs.append(str(e)))
        await page.goto("http://localhost:8000/")
        P = lambda id, type, **k: {"id": id, "name": id, "type": type, "colour": "white", "photos": 1, "studio": 0, "studioV": 3, "cutTry": "1:0", "quick": 1, "claude": "done", **k}
        closet = [P("tee", "T-shirts"), P("jeans", "Jeans"), P("suede", "Shoes", fabric="suede"), P("jacket", "Jackets")]
        await page.evaluate("(c) => { localStorage.clear(); localStorage.setItem('clothes:studio-auto', '\"off\"'); localStorage.setItem('clothes:closet', JSON.stringify(c)); }", closet)
        for it in closet: await page.evaluate("async (id) => { const c = document.createElement('canvas'); c.width = 600; c.height = 800; const g = c.getContext('2d'); g.fillStyle = '#eee'; g.fillRect(0, 0, 600, 800); g.fillStyle = '#654'; g.fillRect(150, 200, 300, 400); await IDB.put(cKey({id}, 0), await new Promise((r) => c.toBlob(r, 'image/jpeg'))); }", it["id"])
        await page.reload(); await page.wait_for_timeout(600)
        day = lambda t, rain=0: {"max": t, "min": t - 4, "fmax": t, "fmin": t - 4, "rain": rain, "code": 0, "wind": 0}
        full = lambda ids, d=None: page.evaluate("([i, d]) => completeLook(i, lookPieces().filter((x) => wxOk(x, d)), d)", [ids, d])
        assert "suede" in await full(["tee", "jeans"])
        assert "suede" in await full(["tee", "jeans"], day(20, 80)), "the only pair, even in rain"
        assert "jacket" in await full(["tee", "jeans"], day(13)) and "jacket" not in await full(["tee", "jeans"], day(30))
        # an AI look without shoes, and one stored for today before this version
        ids = await page.evaluate("async () => { aiCall = async () => ({looks:[{ids:['tee','jeans'], title:'x'}]}); return (await composeAI('Any day', {today:true})).looks[0].ids; }")
        assert "suede" in ids, ids
        ids = await page.evaluate("() => { TODAY = {d:dayKey(), looks:[{ids:['tee','jeans'], title:'x'}], k:0}; return todayLook().ids; }")
        assert "suede" in ids, ids
        await page.evaluate("S.screen = 'hub'; todayEditOpen(); todayEditPick('suede')")
        assert await page.is_disabled('[data-act="te-save"]') and "A look needs shoes too." in await page.inner_text(".td-edit")
        assert not errs, errs; print("OK"); await b.close()
asyncio.run(main())
