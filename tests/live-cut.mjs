// The cut-outs alone against the real server (Cloudflare Images): none of the AI allowance is used.
// Run by .github/workflows/live-test.yml with only=cutout (it can run when the day's free AI is used up).
import fs from "node:fs";
import http from "node:http";
import path from "node:path";
import { chromium } from "playwright";
const WORKER = process.env.WORKER || "https://clothes.srul7022.workers.dev", OUT = path.resolve("results");
fs.mkdirSync(OUT, { recursive: true });
const tok = (await (await fetch(process.env.ACTIONS_ID_TOKEN_REQUEST_URL + "&audience=drape-live-test", { headers: { Authorization: "Bearer " + process.env.ACTIONS_ID_TOKEN_REQUEST_TOKEN } })).json()).value;
const server = (await (await fetch(WORKER + "/")).json()).version, rows = [];
const srv = http.createServer((q, s) => { const f = q.url === "/" ? "index.html" : q.url.slice(1).split("?")[0]; fs.existsSync(f) && fs.statSync(f).isFile() ? s.writeHead(200, { "Content-Type": f.endsWith("html") ? "text/html" : "application/octet-stream" }).end(fs.readFileSync(f)) : s.writeHead(404).end(); }).listen(8123);
const b = await chromium.launch(), page = await b.newPage();
await page.goto("http://localhost:8123/");
await page.evaluate(([url, code, version]) => { Object.assign(AI, { url, code, on: true, health: { version } }); }, [WORKER, tok, server]);
for (const [file, n] of [["jeans", 0], ["shoes", 0], ["knitwear", 0], ["shirts", 3]]) {
  const list = JSON.parse(fs.readFileSync("catalog/" + file + ".json", "utf8")), txt = JSON.stringify(list);
  const urls = [...new Set(txt.match(/https:\/\/cdn\.shopify\.com[^"\\]+?\.(?:jpg|png|webp)[^"\\]*/g) || [])], u = urls[n];
  if (!u) { rows.push({ file, err: "no photo in the catalog file" }); continue; }
  const buf = Buffer.from(await (await fetch(u + (u.includes("?") ? "&" : "?") + "width=900")).arrayBuffer());
  fs.writeFileSync(path.join(OUT, "cut-" + file + "-from.jpg"), buf);
  const r = await page.evaluate(async (src) => { try {
    const p = await (await fetch(src)).blob(), t = Date.now(), c = await cutFetch(p), ms = Date.now() - t, tidy = await cutTidy(c), shop = await tightPhoto(p), size = async (x) => { if (!x) return null; const m = await createImageBitmap(x); return m.width + "x" + m.height; };
    const im = await createImageBitmap(c), cv = document.createElement("canvas"); cv.width = im.width; cv.height = im.height; const g = cv.getContext("2d"); g.drawImage(im, 0, 0);
    const d = g.getImageData(0, 0, im.width, im.height).data; let clear = 0; for (let i = 3; i < d.length; i += 4) if (d[i] < 20) clear++;
    return { ms, type: c.type, size: im.width + "x" + im.height, clear: +(clear / (d.length / 4)).toFixed(2), whole: !!tidy, from: await size(p), framed: await size(shop), cutFramed: tidy ? await size(await tightPhoto(tidy)) : null, url: tidy ? await new Promise((ok) => { const f = new FileReader(); f.onload = () => ok(f.result); f.readAsDataURL(tidy); }) : "" };
  } catch (e) { return { err: e.message }; } }, "data:image/jpeg;base64," + buf.toString("base64"));
  if (r.url) fs.writeFileSync(path.join(OUT, "cut-" + file + ".jpg"), Buffer.from(r.url.split(",")[1], "base64"));
  delete r.url; rows.push({ file, ...r });
}
// 1.35.3: a drawn tee's colour put right without a light line around it, also a grey one in the shade of its own shadow (that one needs the cut-out)
for (const [name, cloth, hex] of [["navy", "#283046", "#5a6478"], ["grey", "#96989b", "#bec4c4"]]) {
  const r = await page.evaluate(async ([cloth, hex]) => { const c = document.createElement("canvas"); c.width = 864; c.height = 1152; const g = c.getContext("2d", {willReadFrequently:true}); g.fillStyle = "#cbccca"; g.fillRect(0, 0, 864, 1152); g.shadowColor = "rgba(60,62,64,.75)"; g.shadowBlur = 60; g.shadowOffsetY = 14; g.fillStyle = cloth;
      g.beginPath(); [[300, 140], [560, 140], [700, 220], [820, 460], [720, 510], [680, 430], [680, 1000], [180, 1000], [180, 430], [140, 510], [40, 460], [160, 220]].forEach(([x, y]) => g.lineTo(x, y)); g.closePath(); g.fill();
      const b = await new Promise((r) => c.toBlob(r, "image/jpeg", .95)), o = await studioColour(b, { solid: true, hex }), was = await photoCanvas(b, 1200), now = await photoCanvas(o, 1200), px = (q, x, y) => [...q.g.getImageData(x, y, 1, 1).data].slice(0, 3); let halo = 0;
      for (let k = 6; k < 60; k += 2) for (const [x, y] of [[430, 1000 + k], [180 - k, 800], [680 + k, 800], [430, 140 - k]]) halo = Math.max(halo, px(now, x, y)[1] - px(was, x, y)[1]);
      return { halo, cloth: labHex(toLab(...px(now, 430, 600))), off: +labFar(toLab(...px(now, 430, 600)), hexLab(hex)).toFixed(3), edge: px(now, 676, 800), same: o === b, url: await new Promise((r) => { const f = new FileReader(); f.onload = () => r(f.result); f.readAsDataURL(o); }) }; }, [cloth, hex]).catch((e) => ({ err: e.message }));
  if (r.url) fs.writeFileSync(path.join(OUT, "cut-tee-" + name + ".jpg"), Buffer.from(r.url.split(",")[1], "base64"));
  delete r.url; rows.push({ tee: name, ...r });
}
await b.close(); srv.close();
const md = "# Drape cut-outs, live: " + new Date().toISOString() + "\nServer: " + server + "\n" + rows.map((r) => JSON.stringify(r)).join("\n") + "\n";
fs.writeFileSync(path.join(OUT, "summary.md"), md); console.log(md);
