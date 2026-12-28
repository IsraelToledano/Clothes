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
        for (let i = 0; i < 8; i++) { out.run = await nightCall("/night/run?show=1", { method: "POST" }); if (out.run.did !== "nothing") break; await wait(10000); }   // KV's list can lag a minute
        out.ms = Date.now() - t; if (out.run.image) { out.urls.refused = "data:" + out.run.type + ";base64," + out.run.image; delete out.run.image; const rj = await studioJpeg(await dataBlob(out.urls.refused)), fx = await studioColour(rj, out.look); out.refused = { runsOff: await runsOff(rj), drawnOff: far(await mid(rj), out.look.hex), madeOff: far(await mid(fx), out.look.hex) }; out.urls.refusedfixed = await read(fx); } if (out.run.did !== "made") return out;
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
// 1.35: a label among the photos added to a piece is found by itself, also when it's the only one; a photo of the tee isn't one.
rows.push(await page.evaluate(async () => {
  try {
    const c = document.createElement("canvas"); c.width = 700; c.height = 900; const g = c.getContext("2d"); g.fillStyle = "#8d8a84"; g.fillRect(0, 0, 700, 900); g.fillStyle = "#f4f1ea"; g.fillRect(90, 120, 520, 620); g.fillStyle = "#111"; g.textAlign = "center";
    g.font = "bold 64px serif"; g.fillText("HACKETT", 350, 240); g.font = "34px serif"; g.fillText("LONDON", 350, 290); g.font = "40px sans-serif"; g.fillText("SIZE M", 350, 410); g.fillText("100% COTTON", 350, 500); g.fillText("MADE IN PORTUGAL", 350, 590); g.font = "28px sans-serif"; g.fillText("MACHINE WASH 30\u00b0", 350, 680);
    const label = new File([await new Promise((r) => c.toBlob(r, "image/jpeg", .9))], "label.jpg", { type: "image/jpeg" }), tee = new File([await IDB.get(cKey(CLOSET.find((x) => x.id === "livecol0"), 0))], "tee.jpg", { type: "image/jpeg" });
    const say = (it) => ({ photos: it.photos, labels: it.labels, waiting: (it.newPh || []).length, brand: it.brand, size: it.size, fabric: it.fabric }), out = {};
    for (const [n, files] of [["tee", [tee]], ["label", [label]], ["both", [tee, label]]]) { const it = { id: "livelab" + n, name: "Tee", type: "T-shirts", photos: 0, labels: [], brand: "", claude: "done" }; CLOSET.push(it); await closetAddPhotos(it, files); out[n] = say(CLOSET.find((x) => x.id === it.id)); }
    return out;
  } catch (e) { return { labels: e.message }; }
}));
await b.close(); srv.close();
const md = "# Drape studio colour, live: " + new Date().toISOString() + "\nServer: " + server + " (expected " + want + ")\n" + rows.map((r) => JSON.stringify(r)).join("\n") + "\n";
fs.writeFileSync(path.join(OUT, "summary.md"), md); console.log(md);
