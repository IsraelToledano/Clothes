# 1.33: a studio photo's colour and cloth come from the owner's photo: read before drawing (once), measured on the phone,
# sent with the drawing and a close-up, and the drawn cloth brought to that colour (logo, folds and background kept);
# "redo_studio":"keep" puts the old one's colour right and keeps it until the new one is there; an older server draws as before.
import asyncio, json, base64, io, re
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); OUT = HERE + "/out/"; os.makedirs(OUT, exist_ok=True)
from PIL import Image, ImageDraw
from playwright.async_api import async_playwright
H = {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"}
def jpg(im): f = io.BytesIO(); im.save(f, "JPEG", quality=95); return f.getvalue()
b64 = lambda x: "data:image/jpeg;base64," + base64.b64encode(x).decode()
CLOTH, LOGO = (150, 158, 160), (25, 32, 80)
own = Image.new("RGB", (900, 1200), (90, 70, 50)); d = ImageDraw.Draw(own); d.rectangle((100, 150, 800, 1150), fill=CLOTH); d.rectangle((560, 350, 640, 430), fill=LOGO)
def drawn(c):   # what the model draws: too white and warm, with a fold and the logo
    m = Image.new("RGB", (864, 1152), (246, 245, 243)); g = ImageDraw.Draw(m); g.rectangle((180, 200, 690, 950), fill=c); g.rectangle((400, 300, 420, 900), fill=tuple(int(v * .85) for v in c)); g.rectangle((560, 350, 620, 410), fill=LOGO); return jpg(m)
LOOKS, STUDIO, CHECKS, CUTS = [], [], [], []; MODE = {"solid": True, "ok": True, "gone": False}
async def ai(route):
    r = route.request
    if "/cutout" in r.url:
        CUTS.append(1); m = Image.new("RGBA", (675, 900), (0, 0, 0, 0)); ImageDraw.Draw(m).polygon([(x * 675 / 864, y * 900 / 1152) for x, y in [(300, 140), (560, 140), (700, 220), (820, 460), (720, 510), (680, 430), (680, 1000), (180, 1000), (180, 430), (140, 510), (40, 460), (160, 220)]], fill=(150, 152, 155, 255)); f = io.BytesIO(); m.save(f, "PNG")
        return await route.fulfill(status=200, headers={**H, "Content-Type": "image/png"}, body=f.getvalue())
    if "/piece-look" in r.url:
        LOOKS.append(json.loads(r.post_data)); return await route.fulfill(status=200, headers=H, body=json.dumps({"photo": 0, "box": [500, 200, 800, 550], "hex": "#a4acae", "colour": "light cool grey with a faint green tint", "fabric": "thin smooth cotton jersey, matte", "solid": MODE["solid"]}))
    if "/studio-check" in r.url: CHECKS.append(json.loads(r.post_data)); return await route.fulfill(status=200, headers=H, body=json.dumps({"ok": MODE["ok"], "problems": [] if MODE["ok"] else ["a different shade"]}))
    if "/studio" in r.url:
        STUDIO.append(r.post_data_buffer or b""); return await route.fulfill(status=200, headers=H, body=json.dumps({"image": base64.b64encode(drawn((232, 228, 220))).decode(), "type": "image/jpeg"}))
    if "/inbox" in r.url: return await route.fulfill(status=200, headers=H, body='{"updates":[]}')
    return await route.fulfill(status=200, headers=H, body='{"ok":true,"version":"1.15.0"}')
AT = """async ([id, n]) => { const it = CLOSET.find((x) => x.id === id), m = await createImageBitmap(await IDB.get(cKey(it, n ?? it.studio))), c = new OffscreenCanvas(m.width, m.height), g = c.getContext('2d'); g.drawImage(m, 0, 0); const at = (x, y) => [...g.getImageData(m.width * x, m.height * y, 1, 1).data].slice(0, 3); return {cloth:at(.65, .7), fold:at(.474, .6), logo:at(.68, .33), bg:at(.05, .5)}; }"""
near = lambda a, b, k=9: max(abs(x - y) for x, y in zip(a, b)) <= k
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); page = await b.new_page(viewport={"width": 390, "height": 844}); errs = []; page.on("pageerror", lambda e: errs.append(str(e)))
        await page.route("http://drape-ai.test/**", ai); await page.goto("http://localhost:8000/")
        P = lambda id, **k: {"id": id, "name": id + " tee", "type": "T-shirts", "colour": "light grey", "photos": 1, "claude": "done", "cutTry": "1:0", **k}
        closet = [P("a"), P("b", studioBad=2, studioAt=9e12, studioErr="The studio photo didn't look right (clearly a different colour), so it wasn't kept"), P("c", photos=2, studio=1, studioV=3), P("d", photos=2, studio=1, studioV=3)]
        await page.evaluate("""(c) => { localStorage.clear(); localStorage.setItem('clothes:ai', JSON.stringify({url:'http://drape-ai.test', code:'x', on:true, health:{version:'1.15.0'}})); localStorage.setItem('clothes:studio-auto', '"off"'); localStorage.setItem('clothes:closet', JSON.stringify(c)); }""", closet)
        await page.reload(); await page.wait_for_timeout(300)
        for it in closet:
            await page.evaluate("async ([id, u]) => IDB.put(cKey({id}, 0), await (await fetch(u)).blob())", [it["id"], b64(jpg(own))])
            if it.get("studio"): await page.evaluate("async ([id, u]) => IDB.put(cKey({id}, 1), await (await fetch(u)).blob())", [it["id"], b64(drawn((232, 228, 220)))])
        # 1. drawn by themselves: read first, the shade, the cloth and its close-up sent, the colour put right; one refused for its colour before gets another go
        await page.evaluate("localStorage.setItem('clothes:studio-auto', '\"on\"'); studioQueue()"); await page.wait_for_function("!STUDIO_Q", timeout=30000)
        c = {x["id"]: x for x in await page.evaluate("CLOSET")}; look = c["a"]["look"]; print("1.", look, len(LOOKS), len(STUDIO)); assert len(LOOKS) == 2 and len(STUDIO) == 2
        t = STUDIO[0]; assert b"light cool grey with a faint green tint" in t and look["hex"].encode() in t and b"thin smooth cotton jersey" in t and t.count(b'name="swatch_file"') == 1 and t.count(b'name="photo_files"') == 1
        rgb = lambda h: tuple(int(h[i:i + 2], 16) for i in (1, 3, 5)); assert near(rgb(look["seen"]), CLOTH, 4) and near(rgb(look["hex"]), CLOTH, 14)
        px = await page.evaluate(AT, ["a", None]); print("  ", px); assert near(px["cloth"], rgb(look["hex"])) and near(px["logo"], LOGO, 14) and near(px["bg"], (246, 245, 243), 4) and px["fold"][0] < px["cloth"][0] - 10
        assert c["b"]["studio"] == 1 and c["b"]["lookTry"] and "faint green tint" in CHECKS[0]["look"]
        px = await page.evaluate(AT, ["c", None]); assert near(px["cloth"], (232, 228, 220), 4), "a photo nobody asked about isn't touched"
        # 2. "keep": an older version waits; here the old one's colour is right at once and it stays when the new one is refused
        MODE["ok"] = False; n = len(STUDIO)
        await page.evaluate("""async () => { CWAIT = [{at:Date.now(), x:{match:{words:['zz-needs-1.33'], of:'c'}, redo_studio:'keep', set:{}}}]; await claudeWaitRetry(); await studioQueue(); }""")
        x = await page.evaluate("CLOSET.find((x) => x.id === 'c')"); px = await page.evaluate(AT, ["c", None]); print("2.", {k: x.get(k) for k in ("studio", "studioRedo", "studioBad", "photos")}, px, len(STUDIO) - n)
        assert x["studio"] == 1 and x["photos"] == 2 and x["studioRedo"] and near(px["cloth"], rgb(x["look"]["hex"])) and len(STUDIO) - n == 2
        MODE["ok"] = True; await page.evaluate("closetUpdate('c', {studioAt:0, studioErr:'', studioBad:0}); studioQueue()"); await page.wait_for_function("!STUDIO_Q", timeout=30000)
        x = await page.evaluate("CLOSET.find((x) => x.id === 'c')"); assert not x["studioRedo"] and x["studio"] == 1 and x["photos"] == 2 and not await page.evaluate("studioWanted(CLOSET.find((x) => x.id === 'c'))")
        # 2b. Claude's own reading of the colour: at once, with the free AI used up and nothing asked; a later version's update waits
        k, n = len(LOOKS), len(STUDIO)
        r = await page.evaluate("""async () => { AI_OUT = Date.now() + 9e5; CWAIT = [{at:Date.now(), x:{match:{words:['zz-needs-1.33.1'], of:'d'}, look:{hex:'#b4b9bb', colour:'light cool grey', fabric:'cotton jersey', box:[500, 200, 800, 550]}, redo_studio:'keep', set:{}}}, {at:Date.now(), x:{match:{words:['zz'], app:'99.0.0', of:'a'}, set:{name:'later'}}}];
            await claudeWaitRetry(); await new Promise((ok) => setTimeout(ok, 500)); const w = CWAIT.length; CWAIT = []; const u = studioWanted(CLOSET.find((x) => x.id === 'd')); return {w, u}; }""")
        x = await page.evaluate("CLOSET.find((x) => x.id === 'd')"); px = await page.evaluate(AT, ["d", None]); print("2b.", r, px, x["look"])
        assert r == {"w": 1, "u": True} and near(px["cloth"], (180, 185, 187)) and near(px["logo"], LOGO, 14) and x["studioRedo"] and len(LOOKS) == k and len(STUDIO) == n
        await page.evaluate("AI_OUT = 0; closetUpdate('d', {studioRedo:false})")
        # 3. a checked shirt keeps its drawn colours; the report shows Claude the drawing
        same = await page.evaluate("async (u) => { const b = await (await fetch(u)).blob(); return (await studioColour(b, {solid:false, hex:'#aabbcc'})) === b; }", b64(drawn((200, 40, 40)))); assert same
        await page.evaluate("closetUpdate('c', {claude:'asked'})"); t = await page.evaluate("claudeTask()"); assert '"studio_photo":"data:image' in t and '"look":{"colour"' in t
        # 3b. (1.35.3) the shadow around a drawn piece isn't lightened with it (it was a light line all around); a grey piece in the
        # shade of its own shadow is told apart with the cut-out, asked only then
        TEE = """async ([cloth, hex]) => { const c = document.createElement("canvas"); c.width = 864; c.height = 1152; const g = c.getContext("2d", {willReadFrequently:true}); g.fillStyle = "#cbccca"; g.fillRect(0, 0, 864, 1152); g.shadowColor = "rgba(60,62,64,.75)"; g.shadowBlur = 60; g.shadowOffsetY = 14; g.fillStyle = cloth;
      g.beginPath(); [[300, 140], [560, 140], [700, 220], [820, 460], [720, 510], [680, 430], [680, 1000], [180, 1000], [180, 430], [140, 510], [40, 460], [160, 220]].forEach(([x, y]) => g.lineTo(x, y)); g.closePath(); g.fill();
      const b = await new Promise((r) => c.toBlob(r, "image/jpeg", .95)), o = await studioColour(b, { solid: true, hex }), was = await photoCanvas(b, 1200), now = await photoCanvas(o, 1200), px = (q, x, y) => [...q.g.getImageData(x, y, 1, 1).data].slice(0, 3); let halo = 0;
      for (let k = 6; k < 60; k += 2) for (const [x, y] of [[430, 1000 + k], [180 - k, 800], [680 + k, 800], [430, 140 - k]]) halo = Math.max(halo, px(now, x, y)[1] - px(was, x, y)[1]);
      return { halo, cloth: labHex(toLab(...px(now, 430, 600))), off: +labFar(toLab(...px(now, 430, 600)), hexLab(hex)).toFixed(3), edge: px(now, 676, 800), same: o === b, url: await new Promise((r) => { const f = new FileReader(); f.onload = () => r(f.result); f.readAsDataURL(o); }) }; }"""
        for cloth, hx, cuts in (("#283046", "#5a6478", 0), ("#ececea", "#e4e0d6", 0), ("#b8a594", "#c6b4a4", 0), ("#96989b", "#bec4c4", 1)):
            CUTS.clear(); r = await page.evaluate(TEE, [cloth, hx]); open(OUT + "tee-" + cloth[1:] + ".jpg", "wb").write(base64.b64decode(r.pop("url").split(",")[1])); print("3b.", cloth, r, len(CUTS)); assert r["halo"] <= 8 and r["off"] < .02 and not r["same"] and len(CUTS) == cuts
        # 4. an older server: drawn as before, nothing asked
        k = len(LOOKS); await page.evaluate("AI.health.version = '1.14.1'; closetUpdate('d', {look:null}); pieceLook(CLOSET.find((x) => x.id === 'd'))"); assert len(LOOKS) == k
        assert not errs, errs; print("OK"); await b.close()
asyncio.run(main())
