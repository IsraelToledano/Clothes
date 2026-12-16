# Claude's update can set the size (and the type and formality), like any field you can type in yourself.
import asyncio, json
import os, sys; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); IMG = HERE + "/img/"; OUT = HERE + "/out/"; os.makedirs(OUT, exist_ok=True)
from playwright.async_api import async_playwright
H = {"Content-Type": "application/json", "Access-Control-Allow-Origin": "*"}
inbox = {"k": [
  {"key": "1", "body": {"kind": "drape-closet-update", "person": "Me", "items": [{"id": "t1", "tried": True, "set": {"brand": "Nautica"}, "info": "first"}]}},
  {"key": "2", "body": {"kind": "drape-closet-update", "person": "Me", "items": [
    {"id": "t1", "set": {"name": "Nautica Performance Tee, light grey", "model": "Performance Tee", "fabric": "95% cotton, 5% spandex", "fit": "regular", "size": "S", "type": "Nope", "formality": 9}, "info": "second"},
    {"id": "p1", "set": {"size": "S (waist 68-76 cm)", "type": "Trousers", "formality": 2}},
    {"id": "s1", "set": {"size": 40.5}}]}}]}
def ai(route):
    r = route.request
    if "/inbox" in r.url and r.method == "GET": return route.fulfill(status=200, headers=H, body=json.dumps({"updates": inbox["k"]}))
    if "/inbox" in r.url and r.method == "DELETE": inbox["k"] = []; return route.fulfill(status=200, headers=H, body='{"ok":true}')
    if "/backup" in r.url: return route.fulfill(status=200, headers=H, body='{"ok":true,"bytes":10,"items":1}')
    return route.fulfill(status=200, headers=H, body=json.dumps({"ok": True, "version": "1.6.1"}))
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); page = await b.new_page(viewport={"width": 390, "height": 844}); errs = []; page.on("pageerror", lambda e: errs.append(str(e)))
        await page.route("**/fonts.googleapis.com/**", lambda r: r.abort()); await page.route("http://drape-ai.test/**", ai)
        await page.goto("http://localhost:8000/"); await page.wait_for_timeout(200)
        await page.evaluate("""() => { localStorage.clear(); localStorage.setItem('clothes:ai', JSON.stringify({url:'http://drape-ai.test', code:'x', on:true, health:{version:'1.6.1'}}));
          localStorage.setItem('clothes:closet', JSON.stringify([{id:'t1', name:'Light grey crew neck t-shirt', type:'T-shirts', size:'', formality:3, photos:0},
            {id:'p1', name:'UNIQLO Corduroy Easy Ankle Pants, Olive', type:'Trousers', size:'', formality:3, photos:0}, {id:'s1', name:'NB 530', type:'Shoes', size:'40', photos:0}])); }""")
        await page.reload()
        await page.wait_for_function("CLOSET[0].model && CLOSET[1].claude === 'done'", timeout=8000); await page.wait_for_timeout(400)
        c = await page.evaluate("CLOSET.map((x) => ({id:x.id, name:x.name, size:x.size, type:x.type, formality:x.formality, model:x.model, info:x.info, claude:x.claude}))")
        for x in c: print(" ", x)
        t, pz, sh = c
        assert t["size"] == "S" and t["model"] == "Performance Tee" and t["type"] == "T-shirts" and t["formality"] == 3 and t["info"] == "second"
        assert pz["size"] == "S (waist 68-76 cm)" and pz["formality"] == 2 and sh["size"] == "40.5"
        # the piece's page shows the size
        await page.click('.hub-tile[data-act="closet"]'); await page.wait_for_timeout(300)
        await page.evaluate("S.citem = 't1'; render()") if await page.evaluate("'citem' in S") else None
        src = open(HERE + '/../../index.html').read(); assert '"size\":\"…\"' in src or '"size":"…"' in src; print('task format has size')
        assert not errs, errs; print("OK"); await b.close()
asyncio.run(main())
