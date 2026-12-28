// The studio photo's colour against the real server: a store's own photo of a tee stands in for the owner's photo of it
// (cropped to the chest, darker, under a warm lamp), it's read, drawn once and brought to its colour, and what comes out is
// measured against both; the drawing goes through the night run (1.34). Run by .github/workflows/live-test.yml with only=colour: one drawing and a few short looks.
import fs from "node:fs";
import http from "node:http";
import path from "node:path";
import { chromium } from "playwright";
const WORKER = process.env.WORKER || "https://clothes.srul7022.workers.dev", OUT = path.resolve("results");
fs.mkdirSync(OUT, { recursive: true });
const tok = (await (await fetch(process.env.ACTIONS_ID_TOKEN_REQUEST_URL + "&audience=drape-live-test", { headers: { Authorization: "Bearer " + process.env.ACTIONS_ID_TOKEN_REQUEST_TOKEN } })).json()).value;
const want = /SERVER_VERSION = "([^"]+)"/.exec(fs.readFileSync("worker/worker.js", "utf8"))[1];
let server = ""; for (let k = 0; k < 30 && server !== want; k++) { server = (await (await fetch(WORKER + "/")).json()).version; if (server !== want) await new Promise((ok) => setTimeout(ok, 10000)); }
const srv = http.createServer((q, s) => { const f = q.url === "/" ? "index.html" : q.url.slice(1).split("?")[0]; fs.existsSync(f) && fs.statSync(f).isFile() ? s.writeHead(200, { "Content-Type": f.endsWith("html") ? "text/html" : "application/octet-stream" }).end(fs.readFileSync(f)) : s.writeHead(404).end(); }).listen(8123);
const b = await chromium.launch(), page = await b.newPage(), rows = [];
await page.goto("http://localhost:8123/");
await page.evaluate(([url, code, version]) => { localStorage.setItem("clothes:studio-auto", '"off"'); Object.assign(AI, { url, code, on: true, health: { version } }); }, [WORKER, tok, server]);
const base = JSON.parse(fs.readFileSync("catalog/stores.json", "utf8")).stores.find((s) => s.d === "colorfulstandard.com").ip;
const tees = JSON.parse(fs.readFileSync("catalog/t-shirts.json", "utf8")).filter((p) => /colorfulstandard/.test(p.id) && /^Classic Organic Tee - /.test(p.t) && !/pack/i.test(p.t));
const pick = [/Oyster Grey/, /Navy|Petrol/, /Olive|Khaki|Desert/].map((r) => tees.find((p) => r.test(p.t))).filter(Boolean);
for (const [k, p] of pick.entries()) {
  const src = "data:image/jpeg;base64," + Buffer.from(await (await fetch(base + p.im[0] + "&width=1200")).arrayBuffer()).toString("base64");
  const r = await page.evaluate(async ({ src, k, name, draw }) => {
    const read = (x) => new Promise((ok) => { const f = new FileReader(); f.onload = () => ok(f.result); f.readAsDataURL(x); });
    const mid = async (x) => { const q = await photoCanvas(x, 600), d = q.g.getImageData(q.w * .4, q.h * .5, q.w * .2, q.h * .2).data, l = [[], [], []]; for (let i = 0; i < d.length; i += 4) toLab(d[i], d[i + 1], d[i + 2]).forEach((v, z) => l[z].push(v)); return labHex(l.map((v) => midOf(v))); };
    const far = (a, c) => +labFar(hexLab(a), hexLab(c)).toFixed(3), out = { name };
    try {
      const shop = await (await fetch(src)).blob(), q = await photoCanvas(shop, 1200), c = document.createElement("canvas"); c.width = 720; c.height = 900;
      const g = c.getContext("2d"); g.filter = "brightness(.8)"; g.drawImage(q.c, q.w * .2, q.h * .15, q.w * .6, q.w * .75, 0, 0, 720, 900); g.filter = "none"; g.globalAlpha = .06; g.fillStyle = "#ff9a3c"; g.fillRect(0, 0, 720, 900);
      const mine = await new Promise((ok) => c.toBlob(ok, "image/jpeg", .9)), it = { id: "livecol" + k, name: "Crew neck t-shirt", type: "T-shirts", kind: "t-shirt", colour: "", photos: 1, claude: "done" };
      CLOSET.push(it); await IDB.put(cKey(it, 0), mine);
      out.look = await pieceLook(it); out.shop = await mid(shop); out.photo = await mid(mine);
      out.lookFromShop = far(out.look.hex, out.shop); out.lookFromPhoto = far(out.look.hex, out.photo);
      out.urls = { mine: await read(mine) };
      if (draw) {
        // through the night run (1.34): left with the server, drawn and checked there, taken in here
        const t = Date.now(), wait = (ms) => new Promise((ok) => setTimeout(ok, ms)); let done = null, raw = null;
        await nightSync(); out.left = { ...NIGHT };
        for (let i = 0; i < 8; i++) { out.run = await nightCall("/night/run", { method: "POST" }); if (out.run.did !== "nothing") break; await wait(10000); }   // KV's list can lag a minute
        out.ms = Date.now() - t; if (out.run.did !== "made") return out;
        const r = await nightCall("/night/photo?id=" + it.id); raw = await studioJpeg(await dataBlob("data:" + r.type + ";base64," + r.image));
        for (let i = 0; i < 8; i++) { await nightSync(); if (Number.isInteger((CLOSET.find((x) => x.id === it.id) || {}).studio)) break; await wait(10000); }
        const cur = CLOSET.find((x) => x.id === it.id); out.taken = { studio: cur.studio, cover: coverN(cur), err: cur.studioErr || "", night: NIGHT.err }; done = await IDB.get(cKey(cur, cur.studio));
        out.drawn = await mid(raw); out.made = await mid(done); out.drawnOff = far(out.drawn, out.look.hex); out.madeOff = far(out.made, out.look.hex);
        Object.assign(out.urls, { raw: await read(raw), made: await read(done) });
      }
    } catch (e) { out.err = e.message; }
    return out;
  }, { src, k, name: p.t, draw: k === 0 });
  for (const [n, u] of Object.entries(r.urls || {})) fs.writeFileSync(path.join(OUT, `colour-${k}-${n}.jpg`), Buffer.from(u.split(",")[1], "base64"));
  fs.writeFileSync(path.join(OUT, `colour-${k}-shop.jpg`), Buffer.from(src.split(",")[1], "base64"));
  delete r.urls; rows.push(r);
}
await b.close(); srv.close();
const md = "# Drape studio colour, live: " + new Date().toISOString() + "\nServer: " + server + " (expected " + want + ")\n" + rows.map((r) => JSON.stringify(r)).join("\n") + "\n";
fs.writeFileSync(path.join(OUT, "summary.md"), md); console.log(md);
