// The real worker (worker/worker.js) on localhost with a made-up AI and an in-memory KV, for run50.py.
//   node worker_server.mjs <port> <a drawn photo.jpg>   POST /__set {"ok":…,"mode":…} changes what the made-up AI does; GET /__log what it was asked
import fs from "node:fs";
import http from "node:http";
const worker = (await import("../../worker/worker.js")).default, [, , port, photo] = process.argv;
const IMG = fs.readFileSync(photo).toString("base64"), kv = new Map(), S = { ok: true, mode: "" }, LOG = [];
const D0 = Date; globalThis.Date = class extends D0 { constructor(...a) { a.length ? super(...a) : super(D0.now() + (S.days || 0) * 864e5); } static now() { return D0.now() + (S.days || 0) * 864e5; } };   // {"days":1}: the next night
const env = {
  ACCESS_CODE: "x",
  NIGHT_MAX: 5,
  get IMAGE_SHARE() { return S.share || 1e9; },   // run55 sets a small one
  DRAPE: {
    async get(k, o) { const v = kv.get(k); if (!v) return null; const t = typeof o === "string" ? o : (o || {}).type; const b = v.b; return t === "arrayBuffer" ? b.buffer.slice(b.byteOffset, b.byteOffset + b.length) : t === "stream" ? new Response(b).body : b.toString(); },
    async put(k, v, o) { kv.set(k, { b: Buffer.from(typeof v === "string" ? v : new Uint8Array(v)), m: (o || {}).metadata }); },
    async delete(k) { kv.delete(k); },
    async list({ prefix }) { return { keys: [...kv].filter(([k]) => k.startsWith(prefix)).map(([name, v]) => ({ name, metadata: v.m })) }; },
  },
  AI: { async run(model, input) {
    if (S.mode === "out") throw new Error("4006: you have used up your daily free allocation of 10,000 neurons");
    if (/flux/.test(model)) {
      const fd = await new Response(input.multipart.body, { headers: { "Content-Type": input.multipart.contentType } }).formData();
      LOG.push({ draw: fd.get("prompt"), images: [...fd.keys()].filter((k) => /^input_image/.test(k)).length });
      if (S.mode === "flagged" && /WHYS/.test(fd.get("prompt"))) throw new Error("3030: Your output has been flagged");
      if (S.mode === "refuse") throw new Error("3030: Your output has been flagged");
      return { image: IMG };
    }
    if (Array.isArray(input.messages[0].content)) { LOG.push({ framing: input.messages[0].content.length }); const e = S.whole ? "empty" : "touches"; return { response: JSON.stringify({ top: "empty", bottom: e, left: "empty", right: "empty", whole: !!S.whole }) }; }
    const sys = input.messages[0].content, text = input.messages[1].content[0].text;
    if (/textile colour expert/.test(sys)) { LOG.push({ look: text }); return { response: JSON.stringify({ photo: 0, box: [500, 200, 800, 550], hex: "#a4acae", colour: "light cool grey", fabric: "smooth cotton jersey, matte", solid: true }) }; }
    if (/how it differs from the real piece/.test(sys)) { LOG.push({ fix: text }); return { response: JSON.stringify({ fix: "Remove the raised heel. The sole is flat.", known: /earlier: \(nothing\)/.test(text) ? "" : "It has a flat sole." }) }; }
    LOG.push({ check: text });
    if (S.cut) return { response: JSON.stringify({ count: 1, cut_off: true, ok: false, problems: ["the piece is cut off by the edge of the frame"] }) };
    return { response: JSON.stringify({ count: 1, cut_off: false, ok: S.ok, problems: S.ok ? [] : ["a sleeve is missing"] }) };
  } },
};
http.createServer(async (q, s) => {
  const chunks = []; for await (const c of q) chunks.push(c); const body = Buffer.concat(chunks);
  if (q.url === "/__set") { Object.assign(S, JSON.parse(body)); return s.end("ok"); }
  if (q.url === "/__log") return s.end(JSON.stringify({ log: LOG, keys: [...kv].filter(([k]) => /^n/.test(k)).map(([k, v]) => [k.replace(/:[0-9a-f]{16}/, ""), v.m]) }));
  const r = await worker.fetch(new Request("http://localhost" + q.url, { method: q.method, headers: q.headers, body: body.length ? body : undefined }), env, {});
  const h = Object.fromEntries(r.headers); s.writeHead(r.status, h); s.end(Buffer.from(await r.arrayBuffer()));
}).listen(+port, "127.0.0.1", () => console.log("up"));
