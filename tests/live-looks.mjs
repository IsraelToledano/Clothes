// Layered looks from the real AI stylist (1.39), on a made-up closet: a mild day, where a shirt may go open over a T-shirt, and a
// hot one, where the stylist should judge (1.18.3): hardly ever, and only in thin cloth, with a reason. 1.42: and a mild day where half the pieces have no nice photo: the looks should lean to the others. Run by .github/workflows/live-test.yml with only=looks: seven short text calls, no photos.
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
const b = await chromium.launch(), page = await b.newPage();
await page.goto("http://localhost:8123/");
const rows = await page.evaluate(async ([url, code, version]) => {
  localStorage.setItem("clothes:studio-auto", '"off"'); Object.assign(AI, { url, code, on: true, health: { version } });
  hasPic = () => true;
  const P = (id, name, type, colour, fabric, formality, pattern = "solid") => ({ id, name, type, colour, fabric, formality, pattern, photos: 1, studio: 0, studioV: 3, claude: "done" }), PLAIN = ["s2", "t2", "k1", "b2", "h2"];
  CLOSET.push(P("s1", "Light blue oxford shirt", "Shirts", "light blue", "cotton oxford", 3), P("s2", "Olive overdyed button-down shirt", "Shirts", "olive", "cotton twill", 2), P("s4", "White linen shirt", "Shirts", "white", "thin linen", 2), P("s3", "Blue striped shirt", "Shirts", "blue", "cotton", 3, "striped"),
    P("t1", "White T-shirt", "T-shirts", "white", "cotton", 1), P("t2", "Grey T-shirt", "T-shirts", "grey", "cotton", 1), P("p1", "Navy polo", "Polos", "navy", "cotton pique", 2), P("k1", "Navy merino crew neck", "Knitwear", "navy", "merino", 3),
    P("b1", "Stone chinos", "Trousers", "stone", "cotton twill", 3), P("b2", "Dark jeans", "Jeans", "indigo", "denim", 2), P("h1", "White sneakers", "Shoes", "white", "leather", 2), P("h2", "Brown suede loafers", "Shoes", "brown", "suede", 3));
  const out = [], name = (id) => CLOSET.find((x) => x.id === id).name;
  for (const [day, weather] of [["half with plain photos", "high 20°C (feels like 20°C), low 14°C, clear, 0% chance of rain, wind up to 10 km/h"], ["mild", "high 20°C (feels like 20°C), low 14°C, clear, 0% chance of rain, wind up to 10 km/h"], ...["hot", "hot 2", "hot 3", "hot 4"].map((d) => [d, "high 32°C (feels like 33°C), low 24°C, clear, 0% chance of rain, wind up to 10 km/h"]), ["hot, cool evening", "high 29°C (feels like 29°C), low 15°C, clear, 0% chance of rain, wind up to 20 km/h"]]) {
    const row = { day }; for (const x of CLOSET) x.studioRedo = day[3] === "f" && PLAIN.includes(x.id);
    try {
      const t0 = Date.now(), call = aiCall; let raw; aiCall = async (...a) => (raw = await call(...a));
      const r = await composeAI("Any day", { weather, count: 4 }); aiCall = call;
      const layered = (ids) => ids.some((x) => /^s/.test(x)) && ids.some((x) => /^t/.test(x));
      Object.assign(row, { ms: Date.now() - t0, cameUsed: raw.looks.map((l) => l.ids.filter((x) => PLAIN.includes(x)).length + " of " + l.ids.length), model: r.model, came: raw.looks.length, kept: r.looks.length, plainUsed: r.looks.map((l) => l.ids.filter((x) => PLAIN.includes(x)).length + " of " + l.ids.length), saysSo: r.looks.filter((l) => /second choice|photo/i.test(l.why)).length, layered: r.looks.filter((l) => layered(l.ids)).length, looks: r.looks.map((l) => ({ title: l.title, pieces: l.ids.map(name), why: l.why })), dropped: raw.looks.filter((l) => !lookOk(lookOrder(l.ids).map((x) => x.id)) || oddUnder(l.ids)).map((l) => l.ids) });
    } catch (e) { row.err = e.message; }
    out.push(row);
  }
  return out;
}, [WORKER, tok, server]).catch((e) => [{ err: e.message }]);
await b.close(); srv.close();
const md = "# Drape layered looks, live: " + new Date().toISOString() + "\nServer: " + server + " (expected " + want + ")\n" + rows.map((r) => JSON.stringify(r)).join("\n") + "\n";
fs.writeFileSync(path.join(OUT, "summary.md"), md); console.log(md);
