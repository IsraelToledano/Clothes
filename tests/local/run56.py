# 1.39: layers in a look. Edit has a row for each layer and takes one piece from each: a shirt goes open over a T-shirt instead
# of taking its place. Suggested looks (the AI's and the app's own) can do it too, not on a hot day, never over a polo.
import asyncio, base64, os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); IMG = HERE + "/img/prod/"; OUT = HERE + "/out/"; os.makedirs(OUT, exist_ok=True)
from playwright.async_api import async_playwright
from fonts import use_fonts
def b64(p): return "data:image/jpeg;base64," + base64.b64encode(open(p, "rb").read()).decode()
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); page = await (await b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2)).new_page(); errs = []; page.on("pageerror", lambda e: errs.append(str(e)))
        await use_fonts(page); await page.goto("http://localhost:8000/")
        P = lambda id, name, type, colour, ph, **k: ({"id": id, "name": name, "type": type, "colour": colour, "photos": 1, "studio": 0, "studioV": 3, "cutTry": "1:0", "quick": 1, "claude": "done", **k}, ph)
        C = [P("shirt", "Navy oxford shirt", "Shirts", "navy", "navy-shirt.jpg"), P("shirt2", "Blue linen shirt", "Shirts", "blue", "navy-linen.jpg"), P("tee", "Grey tee", "T-shirts", "grey", "grey-tee.jpg"),
             P("polo", "Navy polo", "Polos", "navy", "navy-tee.jpg"), P("knit", "Navy crew neck", "Knitwear", "navy", "navy-tee.jpg"), P("blazer", "Navy blazer", "Blazers", "navy", "navy-shirt.jpg"),
             P("coat", "Olive coat", "Coats", "olive", "olive-cords.jpg"), P("chinos", "Stone chinos", "Trousers", "stone", "stone-chinos.jpg"), P("shoes", "White sneakers", "Shoes", "white", "nb530.jpg")]
        await page.evaluate("(c) => { localStorage.clear(); localStorage.setItem('clothes:studio-auto', '\"off\"'); localStorage.setItem('clothes:closet', JSON.stringify(c)); }", [c for c, _ in C])
        for c, ph in C: await page.evaluate("async ([id, u]) => IDB.put(cKey({id}, 0), await (await fetch(u)).blob())", [c["id"], b64(IMG + ph)])
        await page.reload(); await page.wait_for_timeout(600)
        # 1. Edit: the shirt goes over the tee; another shirt takes the shirt's place only
        await page.evaluate("TODAY = {d:dayKey(), looks:[{ids:['tee','chinos','shoes'], title:'x', why:''}], k:0}; save('today', TODAY); S.screen = 'hub'; render()"); await page.wait_for_timeout(400)
        await page.click('[data-act="td-edit"]'); pick = lambda id: page.click(f'.te-pc[data-v="{id}"]'); ids = lambda: page.evaluate("S.tdEdit.ids.slice().sort()")
        await pick("shirt2"); assert await ids() == ["chinos", "shirt2", "shoes", "tee"]
        await pick("shirt"); assert await ids() == ["chinos", "shirt", "shoes", "tee"]
        await pick("polo"); assert await ids() == ["chinos", "polo", "shirt", "shoes"], "a polo and a tee are the same layer"
        await pick("tee"); await page.evaluate("document.querySelector('.td-edit').scrollTop = 0"); await page.wait_for_timeout(300); await page.screenshot(path=OUT + "l-edit.png")
        await page.click('[data-act="te-save"]'); await page.wait_for_timeout(400)
        l = await page.evaluate("todayLook()"); print("1.", l); assert l["ids"] == ["shirt", "tee", "chinos", "shoes"] and "open over the grey tee" in await page.inner_text(".td-why")
        await page.screenshot(path=OUT + "l-home.png"); await page.reload(); await page.wait_for_timeout(600); assert await page.evaluate("todayLook().ids") == ["shirt", "tee", "chinos", "shoes"]
        # everything at once: still one look, laid out from the outside in
        await page.click('[data-act="td-edit"]')
        for x in ("knit", "blazer", "coat"): await pick(x)
        await page.screenshot(path=OUT + "l-all.png"); await page.click('[data-act="te-save"]'); await page.wait_for_timeout(300)
        assert await page.evaluate("todayLook().ids") == ["coat", "blazer", "knit", "shirt", "tee", "chinos", "shoes"]; await page.screenshot(path=OUT + "l-all-home.png")
        # 2. what goes together
        ok = lambda *i: page.evaluate("(i) => lookOk(i)", list(i))
        assert await ok("shirt", "tee", "chinos") and await ok("knit", "shirt", "tee", "chinos") and not await ok("shirt", "shirt2", "chinos") and not await ok("tee", "polo", "chinos") and not await ok("shirt", "tee")
        # 3. the AI's layered look is kept; a polo under a shirt isn't
        r = await page.evaluate("async () => { aiCall = async () => ({looks:[{ids:['shirt','tee','chinos','shoes'], title:'a'}, {ids:['shirt','polo','chinos','shoes'], title:'b'}]}); return (await composeAI('Any day', {today:true})).looks.map((l) => l.title); }"); assert r == ["a"], r
        # 4. the app's own: some layered over the tee, said in words; none on a hot day, none over a polo, no dress shirt
        R = await page.evaluate("""() => { const all = (o) => Array.from({length:60}, () => composeLooks('Weekend', 4, o)).flat(), both = (a, b) => (l) => l.ids.includes(a) && l.ids.includes(b), sh = (l) => l.ids.includes('tee') && (l.ids.includes('shirt') || l.ids.includes('shirt2'));
          const n = all({}), hot = all({layer:'none'}), cool = all({layer:'need', pieces:lookPieces().filter((x) => !['blazer', 'knit'].includes(x.id)).map((x) => x.id === 'coat' ? Object.assign({}, x, {type:'Jackets'}) : x)}), on = n.filter(sh);
          const dress = openOver({type:'Shirts', name:'White dress shirt'}, {type:'T-shirts'}), two = openOver({type:'Shirts', name:'x', pattern:'striped'}, {type:'T-shirts', pattern:'striped'});
          return {on:on.length, why:on[0] && on[0].why, hot:hot.filter(sh).length, cool:cool.filter(sh).length, polo:n.filter((l) => l.ids.includes('polo') && (l.ids.includes('shirt') || l.ids.includes('shirt2'))).length, bad:n.concat(hot, cool).filter((l) => !lookOk(l.ids)).length, dress, two}; }"""); print("4.", R)
        assert R["on"] > 5 and "open over the grey tee" in R["why"] and R["hot"] == 0 and R["polo"] == 0 and R["bad"] == 0 and R["cool"] > 0 and not R["dress"] and not R["two"]
        assert not errs, errs; print("OK"); await b.close()
asyncio.run(main())
