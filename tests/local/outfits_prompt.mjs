// What the real worker asks the stylist for /outfits (the made-up AI only writes it down). stdin: the request's body. For run59.py.
import fs from "node:fs";
const worker = (await import("../../worker/worker.js")).default, asked = [];
const env = { ACCESS_CODE: "x", AI: { async run(m, i) { asked.push(i.messages.map((x) => x.content)); throw new Error("only listening"); } } };
const r = await worker.fetch(new Request("http://localhost/outfits", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ code: "x", ...JSON.parse(fs.readFileSync(0)) }) }), env, {});
console.log(JSON.stringify({ status: r.status, asked: asked[0] || null, body: asked.length ? "" : await r.text() }));
