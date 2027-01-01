# 1.42: looks lean to pieces with a nice photo (the app's own, the AI's, Packing), without leaving out what the day needs.
import asyncio, json, os, subprocess, sys; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from playwright.async_api import async_playwright
def prompt(body):
    o = subprocess.run(["node", HERE + "/outfits_prompt.mjs"], input=json.dumps(body), capture_output=True, text=True, timeout=60); assert o.returncode == 0, o.stderr; return json.loads(o.stdout.strip().split("\n")[-1])
async def main():
    async with async_playwright() as p:
        b = await p.chromium.launch(); page = await b.new_page(); errs = []; page.on("pageerror", lambda e: errs.append(str(e)))
        await page.goto("http://localhost:8000/")
        # pairs of the same piece, one with a clean photo (n...), one marked for a new one (p...)
        P = lambda id, type, colour, f=2, **k: {"id": id, "name": id, "type": type, "colour": colour, "formality": f, "photos": 1, "studio": 0, "studioV": 3, "claude": "done", "studioRedo": id[0] == "p", **k}
        C = [P(x + n, t, c) for x in "pn" for n, t, c in [("tee", "T-shirts", "white"), ("tee2", "T-shirts", "grey"), ("shirt", "Shirts", "navy"), ("chinos", "Trousers", "stone"), ("jeans", "Jeans", "navy"), ("shoes", "Shoes", "white")]] + [P("pcoat", "Coats", "navy")]
        await page.evaluate("(c) => { localStorage.clear(); localStorage.setItem('clothes:studio-auto', '\"off\"'); localStorage.setItem('clothes:closet', JSON.stringify(c)); }", C); await page.reload(); await page.wait_for_timeout(400)
        # (a piece is in two of three looks at most, so the coat is too)
        # 1. the app's own looks: mostly the nice ones, the others not shut out; the only coat is worn when it's cold; "looks with this piece" keeps the piece
        r = await page.evaluate("""() => { const run = (o) => Array.from({length:60}, () => composeLooks('Any day', 3, o)).flat(), share = (l) => { const a = l.flatMap((x) => x.ids); return a.filter((i) => i[0] === 'p').length / a.length; };
          const any = run({layer:'none'}), cold = run({layer:'coat'}); S.lkWith = 'ptee'; const w = run({layer:'none'}); S.lkWith = null;
          return {any:share(any), first:share(Array.from({length:60}, () => composeLooks('Any day', 3, {layer:'none'})[0])), coat:cold.filter((l) => l.ids.includes('pcoat')).length / cold.length, withIt:w.length && w.every((l) => l.ids.includes('ptee'))}; }"""); print("1.", r)
        assert 0 < r["any"] < .4 and r["first"] < .2 and r["coat"] > .6 and r["withIt"]
        # 2. shoes added to a look that came without: the nicer pair
        assert await page.evaluate("completeLook(['ntee', 'nchinos'], null, null)") == ["ntee", "nchinos", "nshoes"]
        # 3. the AI: the nice ones listed first, the others flagged; the look that looks best shown first
        r = await page.evaluate("""async () => { let sent; aiCall = async (u, b) => { sent = b; return {looks:[{ids:['ptee', 'pjeans', 'pshoes'], title:'plain'}, {ids:['ntee', 'nchinos', 'pshoes'], title:'mixed'}, {ids:['nshirt', 'njeans', 'nshoes'], title:'nice'}].slice(-(b.count - 3))}; };
          const l = await composeAI('Any day', {}); return {order:l.looks.map((x) => x.title), sent}; }"""); S = r["sent"]; f = [x["photo"] for x in S["pieces"]]; print("3.", r["order"], f)
        assert S["count"] == 6 and r["order"] == ["nice", "mixed", "plain"] and f == [""] * 6 + ["plain"] * 7
        r = await page.evaluate("""async () => { const keep = CLOSET, L = [['ptee', 'pjeans', 'pshoes'], ['ptee2', 'pjeans', 'pshoes'], ['ntee', 'nchinos', 'nshoes'], ['ntee2', 'njeans', 'nshoes'], ['nshirt', 'njeans', 'nshoes']]; let n; aiCall = async (u, b) => { n = b.count; return {looks:L.map((ids) => ({ids}))}; };
          const t = (await composeAI('Any day', {today:true, count:3})).looks.map((l) => l.ids.filter((i) => i[0] === 'p').length), a = n; CLOSET = keep.filter((x) => x.id[0] === 'n'); await composeAI('Any day', {count:3}); CLOSET = keep; return [t, a, n]; }"""); print("   ", r)
        assert r == [[0, 0, 0], 5, 3], "two more asked for, the plainest dropped; no more than needed when all are nice"
        # 4. what the server asks the stylist: the mark and its rule; neither when all are alike, nor on the piece every look must have
        q = prompt(S); assert q["status"] != 401 and q["asked"], q; sys_, user = q["asked"]; L = user.split("\n"); mark = lambda i: next(x for x in L if x.startswith(i + ": ")).endswith("second choice")
        assert 'Pieces marked "second choice"' in sys_ and mark("ptee") and mark("pcoat") and not mark("ntee")
        s2, u2 = prompt({**S, "must": "ptee"})["asked"]; assert "ptee: ptee | T-shirts" in u2 and not [x for x in u2.split("\n") if x.startswith("ptee: ")][0].endswith("second choice") and "pjeans" in u2
        s3, u3 = prompt({**S, "pieces": [{**x, "photo": "plain"} for x in S["pieces"]]})["asked"]; assert "second choice" not in s3 + u3
        s4, u4 = prompt({**S, "pieces": [{k: v for k, v in x.items() if k != "photo"} for x in S["pieces"]]})["asked"]; assert "second choice" not in s4 + u4, "an older app"
        # 1.18.4: a hot day: how the evening is, and no push for a layered look; on a mild one the push stays
        W = lambda hi, lo: prompt({**S, "weather": f"high {hi}°C (feels like {hi}°C), low {lo}°C, clear"})["asked"][0]; push = "dress one of the looks this way"
        assert "no cool evening" in W(32, 24) and push not in W(32, 24) and "cools down to 15°C" in W(29, 15) and push in W(20, 14) and "no cool evening" not in W(20, 14) and "cools down" not in W(20, 14) and push in sys_
        # 1.18.5: a hot day: looks with two on top are weighed once more; what isn't sensible goes, one to spare fills in; no answer, or a mild day: nothing goes
        L = {"looks": [{"title": str(k), "why": "x", "ids": i} for k, i in enumerate([["ntee", "nchinos"], ["nshirt", "ntee", "njeans"], ["nshirt", "ntee2", "njeans"], ["ntee2", "njeans"]])]}; V = {"outfits": [{"n": 1, "sensible": False}, {"n": 2, "sensible": True}]}
        def go(hi, *rep): q = prompt({**S, "count": 3, "weather": f"high {hi}°C, low 24°C", "replies": [L, *rep]}); return [x["title"] for x in json.loads(q["body"])["looks"]], q["all"]
        t, q = go(32, V); print("   hot:", t); assert t == ["0", "2", "3"] and "Put together 4 looks" in q[0][0] and len(q) == 2 and q[1][1] == "1. nshirt + ntee\n2. nshirt + ntee2"
        assert go(32)[0] == ["0", "1", "2"]; t, q = go(20, V); assert t == ["0", "1", "2"] and len(q) == 1 and "Put together 3 looks" in q[0][0]
        # 5. Packing: of two alike, the nicer one
        r = await page.evaluate("""() => { const d = (k) => ({date:'2027-05-0' + k, code:0, max:25, min:18, fmax:25, fmin:18, rain:0, wind:5}), t = tripPack({days:[1, 2].map(d), for:['City']}); return t.ids || t.pick.map((x) => x.id || x); }"""); print("5.", r)
        assert r and not [i for i in r if i[0] == "p"]
        assert not errs, errs; print("OK"); await b.close()
asyncio.run(main())
