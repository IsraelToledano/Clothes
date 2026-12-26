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
await page.evaluate(([url, code]) => { Object.assign(AI, { url, code, on: true }); }, [WORKER, tok]);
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
await b.close(); srv.close();
const md = "# Drape cut-outs, live: " + new Date().toISOString() + "\nServer: " + server + "\n" + rows.map((r) => JSON.stringify(r)).join("\n") + "\n";
fs.writeFileSync(path.join(OUT, "summary.md"), md); console.log(md);
