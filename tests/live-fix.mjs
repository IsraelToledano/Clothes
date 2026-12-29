// What you say about a studio photo, against the real server (1.36): a store's photo of a shoe stands in for the owner's own
// photo of it, and the same photo with a brown block heel drawn under it for a studio photo that added one. Told in Hebrew that
// there's no heel, the photo is corrected: the heel gone, the rest where it was. Run by live-test.yml with only=fix: one
// drawing (two when the first isn't good) and a few short looks.
import fs from "node:fs";
import http from "node:http";
import path from "node:path";
import { chromium } from "playwright";
const WORKER = process.env.WORKER || "https://clothes.srul7022.workers.dev", OUT = path.resolve("results");
fs.mkdirSync(OUT, { recursive: true });
const tok = (await (await fetch(process.env.ACTIONS_ID_TOKEN_REQUEST_URL + "&audience=drape-live-test", { headers: { Authorization: "Bearer " + process.env.ACTIONS_ID_TOKEN_REQUEST_TOKEN } })).json()).value;
const want = /SERVER_VERSION = "([^"]+)"/.exec(fs.readFileSync("worker/worker.js", "utf8"))[1];
let server = ""; for (let k = 0; k < 30 && server !== want; k++) { server = (await (await fetch(WORKER + "/")).json()).version; if (server !== want) await new Promise((ok) => setTimeout(ok, 10000)); }
const site = /APP_VERSION = "([^"]+)"/.exec(await (await fetch((process.env.SITE || "https://israeltoledano.github.io/Clothes/") + "?t=" + Date.now())).text())[1];
const srv = http.createServer((q, s) => { const f = q.url === "/" ? "index.html" : q.url.slice(1).split("?")[0]; fs.existsSync(f) && fs.statSync(f).isFile() ? s.writeHead(200, { "Content-Type": f.endsWith("html") ? "text/html" : "application/octet-stream" }).end(fs.readFileSync(f)) : s.writeHead(404).end(); }).listen(8123);
const b = await chromium.launch(), page = await b.newPage({ viewport: { width: 390, height: 844 } });
await page.goto("http://localhost:8123/");
await page.evaluate(([url, code, version]) => { localStorage.setItem("clothes:studio-auto", '"off"'); Object.assign(AI, { url, code, on: true, health: { version } }); }, [WORKER, tok, server]);
// a plain shoe with no logo: the image model refused a pair of Nikes (seen live), and that's its filter, not this
const shoe = JSON.parse(fs.readFileSync("catalog/shoes.json", "utf8")).find((p) => /quoddy/.test(p.id) && /Chukka: Saddleback Saddle/.test(p.t) && /-1-side/.test(p.im[0])) || JSON.parse(fs.readFileSync("catalog/shoes.json", "utf8")).find((p) => /quoddy/.test(p.id) && /-1-side/.test(p.im[0]));
const ip = JSON.parse(fs.readFileSync("catalog/stores.json", "utf8")).stores.find((s) => /quoddy/.test(s.d)).ip;
const src = "data:image/jpeg;base64," + Buffer.from(await (await fetch(ip + shoe.im[0] + "&width=1200")).arrayBuffer()).toString("base64"), said = [];
page.on("response", async (q) => { if (/\/studio$/.test(q.url()) && q.status() !== 200) said.push(q.status() + " " + (await q.text().catch(() => "")).slice(0, 200)); });
const r = await page.evaluate(async (src) => {
  const out = {}, urls = {}, read = (x) => new Promise((ok) => { const f = new FileReader(); f.onload = () => ok(f.result); f.readAsDataURL(x); });
  try {
    const shop = await (await fetch(src)).blob(), box = await tightPhoto(shop), im = await createImageBitmap(box || shop), c = document.createElement("canvas"); c.width = 864; c.height = 1152;
    const g = c.getContext("2d"), W = 640, H = Math.round(W * im.height / im.width), X = 112, Y = 560 - (H >> 1), jpg = () => new Promise((ok) => c.toBlob(ok, "image/jpeg", .93));
    g.fillStyle = "#f3f2ef"; g.fillRect(0, 0, 864, 1152); g.globalCompositeOperation = "multiply"; g.drawImage(im, X, Y, W, H); g.globalCompositeOperation = "source-over"; const mine = await jpg();
    // the heel goes under the end where the shoe is taller
    const d = g.getImageData(X, Y, W, H).data, tall = (x) => { for (let y = 0; y < H; y++) if (d[(y * W + x) * 4 + 2] < 150) return H - y; return 0; }, right = tall(Math.round(W * .8)) > tall(Math.round(W * .2)), HX = right ? X + W - 184 : X; out.heelOn = right ? "right" : "left";
    const l = g.createLinearGradient(0, Y + H - 26, 0, Y + H + 78); l.addColorStop(0, "#6b4226"); l.addColorStop(1, "#4a2c18"); g.fillStyle = l; g.beginPath(); [[HX + 14, Y + H - 26], [HX + 170, Y + H - 26], [HX + 158, Y + H + 78], [HX + 26, Y + H + 78]].forEach(([x, y]) => g.lineTo(x, y)); g.fill(); const heel = await jpg();
    const it = { id: "livefix", name: "Leather moccasin boots", type: "Shoes", kind: "chukka boots", colour: "brown", photos: 2, studio: 1, studioV: 3, claude: "done", quick: 1 };
    CLOSET.push(it); save("closet", CLOSET); await IDB.put(cKey(it, 0), mine); await IDB.put(cKey(it, 1), heel); await closetImgs([it]);
    Object.assign(urls, { mine: await read(mine), before: await read(heel) });
    S.screen = "closet"; S.citem = it.id; render(); ACTIONS["closet-studio"](); document.getElementById("fix-t").value = "הציור הוסיף עקב גבוה שלא קיים בנעל, הסוליה שטוחה";
    nightMark = () => {}; nightSync = async () => {};   // nothing of the test's is left for the night
    const f0 = studioCheck; let last = null; studioCheck = async (a, x, n) => { last = x; const v = await f0(a, x, n); (out.checks = out.checks || []).push(v); return v; };
    const t = Date.now(); await ACTIONS["studio-fix"](); out.ms = Date.now() - t;
    const cur = CLOSET.find((x) => x.id === it.id), done = cur.prev ? await IDB.get(cKey(cur, cur.studio)) : last;
    out.kept = !!cur.prev; out.told = cur.told; out.err = cur.studioErr || ""; if (!done) return { ...out, urls };
    urls.after = await read(done);
    // the heel's place: brown before; now background. The shoe: how far each spot moved in colour, on average, against what it was.
    const q = async (x) => { const p = await photoCanvas(x, 1152), k = p.w / 864; return (x, y) => [...p.g.getImageData(Math.round(x * k), Math.round(y * k), 1, 1).data].slice(0, 3); }, A = await q(heel), B = await q(done);
    const px = (f) => [60, 90, 120].map((d) => f(HX + d, Y + H + 45)); out.heelBefore = px(A)[1]; out.heelAfter = px(B)[1]; out.heelGone = px(B).every((v) => Math.min(...v) > 150);
    let s = 0, n = 0; for (let y = 0; y < H - 36; y += 12) for (let x = 0; x < W; x += 12) { const a = A(X + x, Y + y), e = B(X + x, Y + y); s += Math.abs(a[0] - e[0]) + Math.abs(a[1] - e[1]) + Math.abs(a[2] - e[2]); n += 3; } out.restMoved = Math.round(s / n);
    const bg = []; for (let x = 20; x < 860; x += 8) for (const y of [60, 200, 1000]) bg.push(B(x, y)[1]); out.background = [Math.min(...bg), Math.max(...bg)]; await closetImgs([cur]); out.trimmed = !!S.tight[cKey(cur, cur.studio)];
  } catch (e) { out.err = e.message; }
  return { ...out, urls };
}, src);
for (const [n, x] of Object.entries(r.urls || {})) fs.writeFileSync(path.join(OUT, `fix-${n}.jpg`), Buffer.from(x.split(",")[1], "base64")); delete r.urls;
await b.close(); srv.close();
const md = "# Drape, a studio photo corrected, live: " + new Date().toISOString() + "\nApp: " + site + "   Server: " + server + " (expected " + want + ")\n" + JSON.stringify({ shoe: shoe.t, ...r, said }) + "\n";
fs.writeFileSync(path.join(OUT, "summary.md"), md); console.log(md);
