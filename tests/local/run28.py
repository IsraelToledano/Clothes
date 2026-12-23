# Claude's task carries each piece's other photos (labels) big enough to read; a budget keeps the report small.
import asyncio, json, base64
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); IMG = HERE + "/img/"; OUT = HERE + "/out/"; os.makedirs(OUT, exist_ok=True)
from playwright.async_api import async_playwright
H = {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"}
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); page = await (await b.new_context(viewport={"width": 375, "height": 762})).new_page()
        errs = []; page.on("pageerror", lambda e: errs.append(str(e)))
        await page.route("**/fonts.googleapis.com/**", lambda r: r.abort())
        await page.route("http://drape-ai.test/**", lambda r: r.fulfill(status=200, headers=H, body=json.dumps({"ok": True, "version": "1.6.1"})))
        await page.goto("http://localhost:8000/"); await page.wait_for_timeout(200)
        await page.evaluate("""() => { localStorage.clear(); localStorage.setItem('clothes:ai', JSON.stringify({url:'http://drape-ai.test', code:'x', on:true, health:{version:'1.6.1'}}));
          localStorage.setItem('clothes:closet', JSON.stringify([{id:'a1', name:'Navy textured overshirt', type:'Overshirts', brand:'H&M', photos:3},{id:'a2', name:'Pink tee', type:'T-shirts', photos:1},{id:'a3', name:'Done one', type:'Shoes', photos:2, claude:'done'}])); }""")
        await page.reload(); await page.wait_for_timeout(500)
        # photos: 0 = a big mirror photo, 1 = a label with small text, 2 = another
        await page.evaluate("""async () => {
          const mk = async (w, h, txt, bg) => { const c = document.createElement('canvas'); c.width = w; c.height = h; const g = c.getContext('2d'); g.fillStyle = bg; g.fillRect(0, 0, w, h);
            for (let y = 0; y < h; y += 7) for (let x = 0; x < w; x += 7){ g.fillStyle = 'rgb(' + (x * 7 % 255) + ',' + (y * 3 % 255) + ',' + ((x + y) % 255) + ')'; g.fillRect(x, y, 6, 6); }
            g.fillStyle = '#fff'; g.fillRect(w * .2, h * .3, w * .6, h * .3); g.fillStyle = '#000'; g.font = Math.round(h / 40) + 'px sans-serif'; g.fillText(txt, w * .25, h * .45);
            return await new Promise((r) => c.toBlob(r, 'image/jpeg', 0.9)); };
          const it = CLOSET[0], t = CLOSET[1], d = CLOSET[2];
          await IDB.put(cKey(it, 0), await mk(1536, 2048, 'mirror', '#334'));
          await IDB.put(cKey(it, 1), await mk(1536, 2048, 'H&M  Art.No. 0990934010  EUR S  US S  CAN P', '#eee'));
          await IDB.put(cKey(it, 2), await mk(2048, 1536, 'care label 100% cotton', '#ddd'));
          await IDB.put(cKey(t, 0), await mk(1536, 2048, 'tee', '#c99'));
          await IDB.put(cKey(d, 0), await mk(800, 800, 'shoe', '#999')); await IDB.put(cKey(d, 1), await mk(800, 800, 'shoe2', '#999'));
        }""")
        t = await page.evaluate("claudeTask()")
        L = json.loads(t.split("PIECES: ")[1])
        dims = await page.evaluate("""async (L) => { const sz = async (u) => { const i = new Image(); i.src = u; await i.decode(); return i.naturalWidth + 'x' + i.naturalHeight; };
          const out = []; for (const x of L) out.push({id:x.id, photo:x.photo ? await sz(x.photo) : '', more:await Promise.all(x.more_photos.map(sz)), kb:Math.round((x.photo.length + x.more_photos.join('').length) / 1024)}); return out; }""", L)
        print("1. pieces:", dims); print("   task text:", t.split("CLAUDE TASK")[1][:240].replace("\n", " "))
        assert [d["id"] for d in dims] == ["a1", "a2"] and dims[0]["photo"] == "288x384" and dims[0]["more"] == ["576x768", "768x576"] and dims[1]["more"] == []
        assert '"photo" is the piece, "more_photos" its other photos' in t
        # the label is readable: save the decoded label photo to look at
        open(OUT + "h3-label.jpg", "wb").write(base64.b64decode(L[0]["more_photos"][0].split(",", 1)[1]))
        # the budget: ten pieces with three noisy photos each; the extras stop at about 1.5 MB, every piece keeps its first photo
        await page.evaluate("""async () => {
          const noise = async (seed) => { const c = document.createElement('canvas'); c.width = 1536; c.height = 2048; const g = c.getContext('2d'); const im = g.createImageData(1536, 2048);
            let x = seed * 9301 + 49297; for (let i = 0; i < im.data.length; i++){ x = (x * 9301 + 49297) % 233280; im.data[i] = i % 4 === 3 ? 255 : x % 256; } g.putImageData(im, 0, 0);
            return await new Promise((r) => c.toBlob(r, 'image/jpeg', 0.9)); };
          for (let k = 0; k < 9; k++){ const it = {id:'n' + k, name:'Noise ' + k, type:'Shirts', photos:3}; CLOSET.push(it); for (let n = 0; n < 3; n++) await IDB.put(cKey(it, n), await noise(k * 3 + n)); }
        }""")
        t2 = await page.evaluate("claudeTask()"); L2 = json.loads(t2.split("PIECES: ")[1])
        extra = sum(len(u) for x in L2 for u in x["more_photos"]); print("2. all the pieces: extras", [len(x["more_photos"]) for x in L2], "extra KB", extra // 1024, "| all first photos", all(x["photo"] for x in L2), "| report KB", len(t2) // 1024)
        assert len(L2) == 11 and extra <= 2500000 and all(x["photo"] for x in L2) and sum(len(x["more_photos"]) for x in L2) < 19
        assert not errs, errs; print("OK"); await b.close()
asyncio.run(main())
