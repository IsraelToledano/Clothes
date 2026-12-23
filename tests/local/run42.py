# 1.27 Studio photos: a real shop photo first (a studio photo only once Claude found none), every one checked before it's
# kept (a bad one is drawn once more, then left out and not tried again), the ones made before 1.27 checked once (a bad one
# taken out), at most 4 a day by themselves, the button on the piece's page still makes one, and Ask Claude again.
import asyncio, json, base64
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); IMG = HERE + "/img/"; OUT = HERE + "/out/"; os.makedirs(OUT, exist_ok=True)
from playwright.async_api import async_playwright
from fonts import use_fonts
H = {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"}
STUDIO = {"n": 0}; CHECK = {"ok": [True]}; CHECKS = []
STUDIO_IMG = base64.b64encode(open(IMG + "prod/navy-linen.jpg", "rb").read()).decode()
def ai(route):
    r = route.request
    if "/studio-check" in r.url:
        b = json.loads(r.post_data or "{}"); CHECKS.append(b)
        ok = CHECK["ok"].pop(0) if len(CHECK["ok"]) > 1 else CHECK["ok"][0]
        return route.fulfill(status=200, headers=H, body=json.dumps({"ok": ok, "problems": [] if ok else ["three shoes", "cut off at the toe"], "model": "gemma-4-26b-a4b-it"}))
    if "/studio" in r.url:
        STUDIO["n"] += 1
        return route.fulfill(status=200, headers=H, body=json.dumps({"image": STUDIO_IMG, "type": "image/jpeg", "model": "flux-2-klein-9b", "ms": 900}))
    if "/inbox" in r.url: return route.fulfill(status=200, headers=H, body='{"updates":[]}')
    if "/backup" in r.url: return route.fulfill(status=200, headers=H, body='{"ok":true,"bytes":10,"items":1}')
    return route.fulfill(status=200, headers=H, body=json.dumps({"ok": True, "version": "1.14.0"}))
def b64(p): return "data:image/jpeg;base64," + base64.b64encode(open(p, "rb").read()).decode()
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); ctx = await b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2); page = await ctx.new_page()
        errs = []; page.on("pageerror", lambda e: errs.append(str(e)))
        await use_fonts(page); await page.route("http://drape-ai.test/**", ai)
        await page.goto("http://localhost:8000/"); await page.wait_for_timeout(200)
        closet = [{"id": "nw", "name": "New piece", "type": "Trousers", "colour": "navy", "photos": 1, "claude": ""},
                  {"id": "as", "name": "Asked again", "type": "Shirts", "colour": "navy", "photos": 1, "claude": "asked"},
                  {"id": "sh", "name": "Harris Tweed sneakers", "type": "Shoes", "colour": "brown", "photos": 1, "claude": "done"},
                  {"id": "tr", "name": "Navy linen trousers", "type": "Trousers", "colour": "navy", "photos": 1, "claude": "done"},
                  {"id": "od", "name": "Light wash jeans", "type": "Jeans", "colour": "light blue", "photos": 2, "studio": 1, "cover": 1, "claude": "done"},
                  {"id": "og", "name": "Beige crew neck", "type": "Knitwear", "colour": "beige", "photos": 2, "studio": 1, "cover": 1, "claude": "done"}]
        await page.evaluate("""(c) => { localStorage.clear(); localStorage.setItem('clothes:ai', JSON.stringify({url:'http://drape-ai.test', code:'x', on:true, health:{version:'1.14.0'}})); localStorage.setItem('clothes:studio-auto', '"off"'); localStorage.setItem('clothes:closet', JSON.stringify(c)); }""", closet)
        await page.reload(); await page.wait_for_timeout(300)
        for id_, n in [("nw", 1), ("as", 1), ("sh", 1), ("tr", 1), ("od", 2), ("og", 2)]:
            for k in range(n): await page.evaluate("async ([id, k, u]) => { const b = await (await fetch(u)).blob(); await IDB.put(cKey({id}, k), b); }", [id_, k, b64(IMG + ("worn-navy-linen.jpg" if k == 0 else "prod/navy-linen.jpg"))])
        await page.reload(); await page.wait_for_timeout(500)
        # 1. only pieces Claude has looked at (and found no shop photo of) get one by themselves
        w = await page.evaluate("CLOSET.filter(studioWanted).map((x) => x.id)"); print("1. wanted:", w); assert w == ["sh", "tr"]
        # 2. the queue: old photos checked first (od fails: taken out; og passes: kept), then new ones; sh fails twice, tr passes
        await page.evaluate("localStorage.setItem('clothes:studio-auto', '\"on\"')")
        CHECK["ok"] = [False, True, False, False, True, True]   # od (old), og (old), sh, sh again, tr, od (made again)
        await page.evaluate("studioQueue()"); await page.wait_for_function("!STUDIO_RUN", timeout=20000); await page.wait_for_timeout(400)
        c = await page.evaluate("Object.fromEntries(CLOSET.map((x) => [x.id, {photos:x.photos, studio:x.studio, v:x.studioV, bad:x.studioBad, err:x.studioErr}]))")
        for k in ["od", "og", "sh", "tr"]: print("2.", k, c[k])
        print("   made:", STUDIO["n"], "checks:", len(CHECKS), "today:", await page.evaluate("studioToday()"))
        assert c["od"]["studio"] == 1 and c["od"]["v"] == 3, "the bad old one taken out and a checked one made"
        assert c["og"]["studio"] == 1 and c["og"]["v"] == 3
        assert c["sh"].get("studio") is None and c["sh"]["bad"] == 1 and "three shoes" in c["sh"]["err"]
        assert c["tr"]["studio"] == 1 and c["tr"]["v"] == 3 and c["tr"]["photos"] == 2
        assert STUDIO["n"] == 4 and len(CHECKS) == 6 and await page.evaluate("studioToday()") == 4
        assert CHECKS[0]["made"].startswith("data:image/jpeg") and CHECKS[0]["photo"].startswith("data:image/jpeg") and len(CHECKS[0]["made"]) < 170000
        # 3. four drawings a day by themselves: none more today; the next day sh is drawn again and fails again
        await page.evaluate("closetUpdate('sh', {studioErr:'', studioAt:0})"); CHECK["ok"] = [False]; n0 = STUDIO["n"]
        await page.evaluate("studioQueue()"); await page.wait_for_timeout(1500); assert STUDIO["n"] == n0, "four drawn today"
        await page.evaluate("save('studio-day', {d:'2000-01-01', n:9})")
        await page.evaluate("studioQueue()"); await page.wait_for_function("!STUDIO_RUN", timeout=20000); await page.wait_for_timeout(300)
        x = await page.evaluate("CLOSET.find((x) => x.id === 'sh')"); print("3. again:", x.get("studioBad"), "today", await page.evaluate("studioToday()"))
        assert x["studioBad"] == 2 and not await page.evaluate("studioWanted(CLOSET.find((x) => x.id === 'sh'))") and await page.evaluate("studioToday()") == 2
        await page.evaluate("save('studio-day', {d:dayKey(), n:4})")
        await page.evaluate("closetUpdate('tr', {studio:null, photos:1, studioV:0})"); n0 = STUDIO["n"]
        await page.evaluate("studioQueue()"); await page.wait_for_timeout(1500); print("4. after 4 today: made", STUDIO["n"] - n0); assert STUDIO["n"] == n0
        # 5. the piece's page: what's happening, Ask Claude again, and the button still makes one (not counted)
        await page.evaluate("S.citem = 'sh'; render()"); await page.wait_for_timeout(200)
        t = await page.inner_text(".sheet"); print("5. page:", [l for l in t.split("\n") if "look right" in l or "Claude" in l])
        assert "didn't look right (three shoes, cut off at the toe)" in t and "Claude found no shop photo of it alone" in t
        await page.evaluate("document.querySelector('.pc-acts').scrollIntoView({block:'center'})"); await page.screenshot(path=OUT + "s1-piece.png")
        assert "Send to Claude again" in await page.inner_text(".pc-acts")
        await page.click('[data-act="closet-claude-send"]'); await page.wait_for_timeout(1500)
        assert await page.evaluate("CLOSET.find((x) => x.id === 'sh').claude") == "asked" and await page.evaluate("claudePending()[0].id") == "sh"
        await page.evaluate("askSetState('idle'); render()")
        CHECK["ok"] = [True]; await page.click('[data-act="closet-studio"]'); await page.wait_for_function("!S.studioNow", timeout=10000); await page.wait_for_timeout(300)
        x = await page.evaluate("CLOSET.find((y) => y.id === 'sh')"); print("   button:", x.get("studio"), x.get("studioBad"), "today", await page.evaluate("studioToday()"))
        assert x["studio"] == 1 and x["studioBad"] == 0 and await page.evaluate("studioToday()") == 4
        # 6. a new piece: Claude first
        await page.evaluate("S.citem = 'nw'; render()"); await page.wait_for_timeout(200)
        assert "Claude looks for the shop's own photo first" in await page.inner_text(".sheet")
        await page.screenshot(path=OUT + "s2-new.png")
        # 7. (1.27.1) a tap is never silent: the AI out for today says so on the page, without asking the server; a toast shows above the sheet
        await page.evaluate("AI_OUT = Date.now() + 3600e3; S.citem = 'sh'; render()"); n0 = STUDIO["n"]
        await page.click('[data-act="closet-studio"]'); await page.wait_for_timeout(200)
        t = await page.inner_text(".pc-studio"); print("7. out:", t); assert "free AI is used up" in t and STUDIO["n"] == n0
        await page.evaluate("AI_OUT = 0; toast('Studio photo made: it is the main photo now')"); await page.wait_for_timeout(100)
        z = await page.evaluate("[+getComputedStyle(document.querySelector('.toast')).zIndex, +getComputedStyle(document.querySelector('.scrim')).zIndex]"); print("   toast over the sheet:", z); assert z[0] > z[1]
        await page.screenshot(path=OUT + "s3-out.png")
        # 8. (1.27.2) the report says what used the day's AI: calls by kind and hour, and when it was used up
        await page.evaluate("fetch(workerBase() + '/studio-check', {method:'POST', body:'{}'})"); await page.wait_for_timeout(200)
        rep = await page.evaluate("askSnapshot()"); line = rep[rep.index("AI USE"):rep.index("CLOUD:")]; print("8.", line)
        assert "/studio-check" in line and "/studio " in line and "by hour" in line and "/inbox" not in line and "/backup" not in line
        assert not errs, errs; print("OK"); await b.close()
asyncio.run(main())
