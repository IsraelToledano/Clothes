# Home: three ways in; each comes back to Home; the search screen is its own.
import asyncio, json
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); IMG = HERE + "/img/"; OUT = HERE + "/out/"; os.makedirs(OUT, exist_ok=True)
from playwright.async_api import async_playwright
H = {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"}
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); ctx = await b.new_context(viewport={"width": 375, "height": 762}, device_scale_factor=2, is_mobile=True, has_touch=True); page = await ctx.new_page()
        errs = []; page.on("pageerror", lambda e: errs.append(str(e)))
        await page.route("**/fonts.googleapis.com/**", lambda r: r.abort())
        await page.route("http://drape-ai.test/**", lambda r: r.fulfill(status=200, headers=H, body=json.dumps({"ok": True, "version": "1.6.1", "updates": []})))
        await page.route("https://cdn.shopify.com/**", lambda r: r.fulfill(status=200, headers={"Content-Type": "image/jpeg"}, body=open(IMG + "loafer.jpg", "rb").read()))
        await page.goto("http://localhost:8000/"); await page.wait_for_timeout(200)
        await page.evaluate("""() => { localStorage.clear(); localStorage.setItem('clothes:ai', JSON.stringify({url:'http://drape-ai.test', code:'x', on:true, health:{version:'1.6.1'}}));
          localStorage.setItem('clothes:query', JSON.stringify({type:'Polos', styles:['Tailored','Quiet luxury'], text:'', mode:'style'}));
          localStorage.setItem('clothes:prefs', JSON.stringify({budget:'any', size:'S', shoe:'40', shipIL:true, sizeSet:true, me:{height:'short', build:'slim', fit:'slim', skin:'fair'}}));
          localStorage.setItem('clothes:saved', JSON.stringify([1,2,3].map(k => ({id:'p-x-' + k, title:'Saved ' + k, store:'Drake\\'s', brand:'Drake\\'s', price:100, currency:'USD', url:'https://x.com', image:'https://cdn.shopify.com/s/files/' + k + '.jpg', images:['https://cdn.shopify.com/s/files/' + k + '.jpg'], type:'Shirts', kind:'Oxford', tags:[], sizes:[], savedAt:k}))));
          localStorage.setItem('clothes:closet', JSON.stringify([{id:'c1', name:'New Balance 530 White/Silver/Navy', type:'Shoes', photos:0, claude:'done'}])); }""")
        await page.reload(); await page.wait_for_timeout(600)
        assert await page.evaluate("S.screen") == "hub"
        tiles = await page.locator(".hub-tile").all_inner_texts(); print("1. Home:", [t.replace("\n", " | ") for t in tiles])
        assert len(tiles) == 3 and "My closet" in tiles[0] and "1 piece: 1 shoes" in tiles[0] and "Looks" in tiles[1] and "Find something new" in tiles[2] and "Last time: Polos & rugbys, tailored, quiet luxury" in tiles[2]
        row = await page.inner_text(".hub-row"); print("   saved row:", row.replace("\n", " | ")); assert "Saved" in row and "3" in row
        hdr = await page.locator("header .icon-btn").count(); print("   header buttons:", hdr)
        await page.screenshot(path=OUT + "h1-home.png")
        # each way in, and back
        for act, screen, back in [("closet", "closet", '[data-act="closet-back"]'), ("outfits", "outfits", '[data-act="hub"]'), ("discover", "start", '[data-act="hub"]'), ("saved", "saved", '[data-act="saved-back"]')]:
            await page.click(f'.hub [data-act="{act}"]'); await page.wait_for_timeout(300)
            assert await page.evaluate("S.screen") == screen, act
            if act == "discover":
                assert await page.locator(".who").count() == 0 and (await page.inner_text("header .meta")).lower() == "find something new"
                await page.screenshot(path=OUT + "h2-find.png")
            await page.click(back); await page.wait_for_timeout(300)
            assert await page.evaluate("S.screen") == "hub", act + " back"
        print("2. closet, looks, find, saved: each opens and comes back Home")
        # a search: from Home to cards; the cards' back goes to the search's screen, then Home; Home offers to carry on
        await page.click('.hub-tile[data-act="discover"]'); await page.click('[data-act="go"]'); await page.wait_for_selector("#card", timeout=10000); await page.wait_for_timeout(300)
        await page.keyboard.press("ArrowLeft"); await page.wait_for_timeout(300)
        await page.click('[data-act="home"]'); await page.wait_for_timeout(200); assert await page.evaluate("S.screen") == "start"
        await page.click('[data-act="hub"]'); await page.wait_for_timeout(200)
        t = await page.inner_text('.hub-tile[data-act="discover"]'); print("3. after a search:", t.replace("\n", " | ")); assert "Carry on: Polos & rugbys" in t
        await page.click('.hub-tile[data-act="discover"]'); await page.wait_for_timeout(300); assert await page.evaluate("S.screen") == "explore"
        await page.click('[data-act="home"]'); await page.click('[data-act="hub"]'); await page.wait_for_timeout(200)
        # the person's pill and About you are on Home
        assert await page.locator('.who [data-act="people"]').count() == 1 and "For you: Under 170 cm, Slim, size S, fair skin" in await page.inner_text(".hub-about")
        await page.click('.hub-about [data-act="about"]'); await page.wait_for_timeout(300); assert await page.evaluate("S.screen") == "profile"
        await page.click('[data-act="profile-back"]'); await page.wait_for_timeout(200); assert await page.evaluate("S.screen") == "hub"
        print("4. person and About you on Home; profile comes back Home")
        assert not errs, errs; print("OK"); await b.close()
asyncio.run(main())
