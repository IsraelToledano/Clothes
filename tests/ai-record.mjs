// The live test asks the real AI only what it hasn't passed before (the test shares the owner's free daily allowance).
// Every answer that came back right is kept (live-results/ai) with a fingerprint of the code behind it: the server's
// code for that call, and the app's functions that make it. While that code is the same, the next runs give the app the
// kept answer; when it changes, that call goes to the real AI again. Only drawn and AI-made test pictures are in there.
//   AI=changed (the default)   AI=all: everything again   AI=none: nothing real; what isn't kept answers "used up"
import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";

const ENTRY = { "/keywords": "keywords", "/food": "foodRead", "/closet": "closetRead", "/outfits": "outfits", "/studio": "studio", "/studio-check": "studioCheck", "/piece-look": "pieceLook", "/stylist": "stylist", "/tryon": "tryon", "/portrait": "portrait" };
const bare = (s) => s.replace(/^\s*\/\/.*$/gm, "").replace(/\s+/g, " ");
// The top-level pieces of a script: name → its text.
export function parts(src) {
  const out = Object.create(null), re = /^(?:export )?(?:async )?(?:function|const|let|class|default) +([\w$]+|{)/gm, at = [...src.matchAll(re)];
  at.forEach((m, k) => { out[m[1]] = src.slice(m.index, k + 1 < at.length ? at[k + 1].index : src.length); });
  return out;
}
export function fingerprint(p, worker, app) {
  const seen = new Set(), todo = [ENTRY[p]], text = [];
  while (todo.length) {
    const n = todo.pop(); if (seen.has(n) || !worker[n] || n === "SERVER_VERSION") continue;
    seen.add(n); const t = bare(worker[n]); text.push(n + ":" + t);
    // what it calls or names; a function only where it's called, as its name may also be a word in a prompt
    for (const w of new Set(t.match(/[A-Za-z_$][\w$]*/g))) if (worker[w] && !seen.has(w) && (!/^(async )?function/.test(worker[w]) || new RegExp("\\b" + w.replace(/\$/g, "\\$") + "(?:\\(|[,)])").test(t))) todo.push(w);
  }
  const mine = Object.entries(app).filter(([, t]) => t.includes('"' + p + '"')).map(([n, t]) => n + ":" + bare(t));
  return crypto.createHash("sha256").update(text.sort().join("\n") + "\n--\n" + mine.sort().join("\n")).digest("hex").slice(0, 16);
}
const ids = (x, out = []) => { if (Array.isArray(x)) x.forEach((y) => ids(y, out)); else if (x && typeof x === "object") for (const [k, v] of Object.entries(x)) { if (k === "id" && typeof v === "string") out.push(v); else ids(v, out); } return out; };

export function recorder({ base, dir, mode = "changed", workerSrc, appSrc }) {
  const W = parts(workerSrc); W.portrait = (workerSrc.match(/^.*Full-length photo of a man.*$/m) || [""])[0];   // the test's own picture of a man, asked for in the request handler
  const A = parts(appSrc), sigs = {}, n = {}, stat = { real: {}, kept: {}, none: {} }, pending = new Map(), keys = [];
  for (const p of Object.keys(ENTRY)) { if (!W[ENTRY[p]]) throw new Error("ai-record: no " + ENTRY[p] + " in the worker"); sigs[p] = fingerprint(p, W, A); }
  fs.mkdirSync(dir, { recursive: true });
  const count = (o, p) => { o[p] = (o[p] || 0) + 1; };
  // What to do with a call: {key, kept} or {key} (real) or {key, none}; null when it isn't an AI call.
  function ask(url, method, body) {
    if (!url.startsWith(base)) return null;
    const p = new URL(url).pathname; if (!ENTRY[p] || method === "OPTIONS") return null;
    let j = null; try { j = JSON.parse(body || ""); } catch (e) {}
    const kind = p.slice(1) + (j && typeof j.mode === "string" ? "-" + j.mode.replace(/\W/g, "") : "") + (j && j.cut === true ? "-cut" : ""); n[kind] = (n[kind] || 0) + 1;
    const key = kind + "-" + n[kind], f = path.join(dir, key + ".json"), mine = ids(j); keys.push(key);
    if (mode !== "all" && fs.existsSync(f)) {
      const r = JSON.parse(fs.readFileSync(f, "utf8"));
      if (r.sig === sigs[p]) {
        let b = Buffer.from(r.body, "base64");
        if (/json/.test(r.type) && r.ids.length) { let t = b.toString("utf8"); r.ids.forEach((id, k) => { if (mine[k]) t = t.split(JSON.stringify(id)).join(JSON.stringify(mine[k])); }); b = Buffer.from(t); }
        count(stat.kept, p); return { key, p, kept: { status: 200, type: r.type, body: b } };
      }
    }
    if (mode === "none") { count(stat.none, p); return { key, p, none: true }; }
    count(stat.real, p); return { key, p, ids: mine };
  }
  const keep = (a, status, type, buf) => { if (status === 200) fs.writeFileSync(path.join(dir, a.key + ".json"), JSON.stringify({ sig: sigs[a.p], at: new Date().toISOString(), ids: a.ids || [], type, body: Buffer.from(buf).toString("base64") })); };
  const OUT = { error: "Today's free AI allowance is used up. (The live test ran without the AI.)" };
  const cors = { "Access-Control-Allow-Origin": "*", "Access-Control-Expose-Headers": "*" };
  const f0 = globalThis.fetch;
  return {
    sigs, stat,
    async fetch(url, o = {}) {
      const a = ask(String(url), o.method || "GET", typeof o.body === "string" ? o.body : "");
      if (a && a.kept) return new Response(a.kept.body, { status: 200, headers: { "Content-Type": a.kept.type } });
      if (a && a.none) return new Response(JSON.stringify(OUT), { status: 429, headers: { "Content-Type": "application/json" } });
      const r = await f0(url, o); if (a) keep(a, r.status, r.headers.get("content-type") || "", await r.clone().arrayBuffer());
      return r;
    },
    async attach(ctx) {
      await ctx.route(base + "/**", async (route) => {
        const q = route.request(), a = ask(q.url(), q.method(), q.postData());
        if (a && a.kept) return route.fulfill({ status: 200, headers: { ...cors, "Content-Type": a.kept.type }, body: a.kept.body });
        if (a && a.none) return route.fulfill({ status: 429, headers: { ...cors, "Content-Type": "application/json" }, body: JSON.stringify(OUT) });
        if (a) pending.set(q, a);
        return route.continue();
      });
      ctx.on("response", async (r) => { const a = pending.get(r.request()); if (!a) return; pending.delete(r.request()); try { keep(a, r.status(), r.headers()["content-type"] || "", await r.body()); } catch (e) {} });
    },
    // An answer that came back but wasn't right isn't kept: asked again the next time.
    drop(kind) { for (const f of fs.readdirSync(dir)) if (f.startsWith(kind + "-") && /^\d+\.json$/.test(f.slice(kind.length + 1))) fs.unlinkSync(path.join(dir, f)); },
    line() { const s = (o) => Object.entries(o).map(([p, k]) => p + " " + k).join(", ") || "none"; return `asked for real: ${s(stat.real)}   kept from an earlier run (same code): ${s(stat.kept)}${Object.keys(stat.none).length ? "   not run: " + s(stat.none) : ""}`; },
  };
}
