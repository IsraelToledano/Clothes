# 1.25 Add now, read later: with today's free AI used up (the server answers 429 "allowance is used up"), Done adds
# the piece at once with its photos, no form; the closet card and its page say it waits; the next piece isn't even
# sent to the AI; once the allowance is back, the waiting pieces are read by themselves and filled in. Another kind
# of failure also adds the piece, to be tried again soon. A stuck review can be added now, read later.
# 1.25.1: the server's long note (Cloudflare's upgrade text, summer time) is never shown, just "used up: back at HH:MM";
# a review left from 1.24 with that error shows the plain line with "Add it now, read it later" right under it.
import asyncio, json
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); IMG = HERE + "/img/"; OUT = HERE + "/out/"; os.makedirs(OUT, exist_ok=True)
from playwright.async_api import async_playwright
from fonts import use_fonts
H = {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"}
MODE = {"m": "out"}; CALLS = []
RAW = "Today's free AI allowance is used up. It resets at 00:00 UTC (03:00 in Israel in summer time). (Cloudflare: 4006: you have used up your daily free allocation of 10,000 neurons, please upgrade to Cloudflare's Workers Paid plan if you would like to continue usage.)"
def ai(route):
    r = route.request
    if "/closet" in r.url:
        CALLS.append(MODE["m"])
        if MODE["m"] == "out": return route.fulfill(status=429, headers=H, body=json.dumps({"error": "Today's free AI allowance is used up. It resets at 00:00 UTC (03:00 in Israel in summer time)."}))
        if MODE["m"] == "down": return route.fulfill(status=502, headers=H, body=json.dumps({"error": "The AI server had a problem"}))
        return route.fulfill(status=200, headers=H, body=json.dumps({"items": [{"name": "Navy oxford shirt", "type": "Shirts", "kind": "oxford shirt", "colour": "navy", "brand": "Uniqlo", "size": "M"}], "best": 1, "labels": [2], "model": "gemma"}))
    if "/inbox" in r.url: return route.fulfill(status=200, headers=H, body='{"updates":[]}')
    if "/outfits" in r.url: return route.fulfill(status=429, headers=H, body=json.dumps({"error": RAW}))
    if "/backup" in r.url: return route.fulfill(status=200, headers=H, body='{"ok":true}')
    return route.fulfill(status=200, headers=H, body=json.dumps({"ok": True, "version": "1.11.1"}))
async def add(page, files):
    await page.evaluate("S.cadd = {mode:'piece', state:'collect', shots:[], items:[blankPiece()], at:Date.now()}; render()")
    async with page.expect_file_chooser() as fc: await page.click('[data-act="cadd-add"]')
    await (await fc.value).set_files(files); await page.wait_for_function(f"S.cadd && S.cadd.shots.length === {len(files)} && !S.cadd.busy", timeout=8000)
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); ctx = await b.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
        page = await ctx.new_page(); errs = []; page.on("pageerror", lambda e: errs.append(str(e)))
        await use_fonts(page); await page.route("http://drape-ai.test/**", ai)
        await page.goto("http://localhost:8000/"); await page.wait_for_timeout(200)
        await page.evaluate("""() => { localStorage.clear(); localStorage.setItem('clothes:ai', JSON.stringify({url:'http://drape-ai.test', code:'x', on:true, health:{version:'1.11.1'}})); localStorage.setItem('clothes:studio-auto', '"off"'); localStorage.setItem('clothes:closet', '[]'); }""")
        await page.reload(); await page.wait_for_timeout(500); await page.click('.idx [data-act="closet"]'); await page.wait_for_timeout(200)
        # 1. the AI is out: Done adds it straight away, no form
        await add(page, [IMG + "prod/navy-shirt.jpg", IMG + "shirt.jpg", IMG + "label.jpg"])
        await page.click('[data-act="cadd-read"]'); await page.wait_for_function("!S.cadd && CLOSET.length === 1", timeout=8000); await page.wait_for_timeout(300)
        it = await page.evaluate("CLOSET[0]"); out = await page.evaluate("[aiOut(), new Date(AI_OUT).toISOString()]"); toast = await page.evaluate("S.toast && S.toast.text")
        print("1. added while out:", {k: it.get(k) for k in ("name", "photos", "readWait", "quick")}, "| out until", out, "|", toast)
        assert it["photos"] == 3 and it["readWait"] > 0 and it["quick"] == 0 and out[0] and await page.evaluate("AI_OUT - Date.now()") <= 3600e3 and toast.startswith("Added: it's read when the free AI is back")
        card = await page.inner_text(".sv-grid li:first-child"); print("   card:", card.replace("\n", " | ")); assert "A new piece" in card and "to be read" in card.lower()
        await page.screenshot(path=OUT + "w1-waiting.png")
        await page.click('.sv-grid [data-act="closet-open"]'); await page.wait_for_timeout(300)
        assert "Waiting to be read" in await page.inner_text(".pc-worn"); await page.click('[data-act="closet-close"]')
        # 2. the next piece isn't sent at all while it's out; the sheet says what Done does
        n = len(CALLS); await add(page, [IMG + "shirt.jpg"])
        assert "Today's free AI is used up" in await page.inner_text(".sheet")
        await page.click('[data-act="cadd-read"]'); await page.wait_for_function("!S.cadd && CLOSET.length === 2", timeout=8000)
        print("2. second piece, AI calls:", len(CALLS) - n); assert len(CALLS) == n
        # 3. after a reload it's still out; then the allowance is back: both are read by themselves
        await page.reload(); await page.wait_for_timeout(5000); assert len(CALLS) == n and await page.evaluate("aiOut()")
        sw = await page.evaluate("""() => { const it = Object.assign({}, CLOSET[0], {photos:1, claude:'done'}); localStorage.setItem('clothes:studio-auto', '"on"');
          const r = [studioWanted(Object.assign({}, it, {studioErr:"Today's free AI is used up: it's back at 02:03", studioAt:Date.now()})), studioWanted(Object.assign({}, it, {studioErr:'The AI server had a problem', studioAt:Date.now()}))];
          return studioQueue().then(() => { localStorage.setItem('clothes:studio-auto', '"off"'); return r.concat([STUDIO_RUN === null]); }); }""")
        print("   studio photos while out:", sw, "AI calls:", len(CALLS) - n); assert sw == [True, False, True] and len(CALLS) == n
        MODE["m"] = "ok"; await page.evaluate("AI_OUT = Date.now() - 1; save('ai-out', AI_OUT); quickQueue()")
        await page.wait_for_function("CLOSET.every((x) => x.quick > 0)", timeout=10000); await page.wait_for_timeout(300)
        L = await page.evaluate("CLOSET.map((x) => [x.name, x.brand, x.size, x.readWait, x.labels])"); print("3. read once back:", L)
        assert all(x[0] == "Navy oxford shirt" and x[1] == "Uniqlo" and not x[3] for x in L) and L[1][4] == [1]
        # 4. another kind of failure: added too, tried again in about half an hour
        MODE["m"] = "down"; await page.click('.idx [data-act="closet"]') if await page.locator('.idx [data-act="closet"]').count() else None
        await add(page, [IMG + "loafer.jpg"]); await page.click('[data-act="cadd-read"]'); await page.wait_for_function("!S.cadd && CLOSET.length === 3", timeout=8000)
        q = await page.evaluate("[CLOSET[0].quick, quickWanted(CLOSET[0]), quickWanted(Object.assign({}, CLOSET[0], {quick:CLOSET[0].quick + 3600e3}))]"); print("4. other failure:", q, await page.evaluate("S.toast && S.toast.text"))
        assert q[0] < 0 and q[1] is False and q[2] is True and not await page.evaluate("aiOut()")
        # 5. a review stuck with an error can be added now, read later
        await add(page, [IMG + "shirt.jpg"]); await page.evaluate("Object.assign(S.cadd, {state:'review', items:[Object.assign(blankPiece(), {src:S.cadd.shots[0], on:true})], extra:[], err:'Something went wrong'}); render()")
        await page.click('[data-act="cadd-later"]'); await page.wait_for_function("!S.cadd && CLOSET.length === 4", timeout=8000); print("5. stuck review added:", await page.evaluate("CLOSET[0].readWait > 0"))
        # 6. any AI call that hits the used-up answer: one plain line, nothing about Cloudflare or paid plans
        await page.evaluate("AI_OUT = 0; save('ai-out', 0)")
        msg = await page.evaluate("aiCall('/outfits', {}).then(() => '', (e) => e.message)"); print("6. used-up message:", msg)
        assert msg.startswith("Today's free AI is used up: Drape tries again at") and "Cloudflare" not in msg and await page.evaluate("aiOut()")
        # 7. a review left from 1.24 with Cloudflare's words, restored after the update
        await page.evaluate("AI_OUT = 0; save('ai-out', 0)")
        await add(page, [IMG + "prod/navy-shirt.jpg", IMG + "label.jpg"])
        await page.evaluate("Object.assign(S.cadd, {state:'review', items:[Object.assign(blankPiece(), {src:S.cadd.shots[0], on:true})], extra:S.cadd.shots.slice(1), labelsAt:[], err:\"Couldn't read the photos (\" + " + json.dumps(RAW) + " + \"). Fill in what you know, or try again.\"}); caddKeep()")
        await page.reload(); await page.wait_for_function("S.cadd && S.cadd.state === 'review'", timeout=5000); await page.wait_for_timeout(300)
        sheet = await page.inner_text(".sheet"); print("7. restored review:", sheet.split("\n")[1][:120])
        assert "Cloudflare" not in sheet and "Drape reads it by itself when the free AI is back" in sheet and await page.evaluate("aiOut()") and "Read the photos again" not in sheet
        y = await page.evaluate("[document.querySelector('.sheet [data-act=\"cadd-later\"]').getBoundingClientRect().top, document.querySelector('.sheet input').getBoundingClientRect().top]")
        assert y[0] < y[1], y   # the button is above the form, under the line
        await page.screenshot(path=OUT + "w2-restored.png")
        n = await page.evaluate("CLOSET.length"); await page.click('.sheet [data-act="cadd-later"]'); await page.wait_for_function(f"!S.cadd && CLOSET.length === {n + 1}", timeout=8000)
        assert await page.evaluate("CLOSET[0].quick === 0 && CLOSET[0].photos === 2"); print("   added now, read later")
        assert not errs, errs; print("OK"); await b.close()
asyncio.run(main())
