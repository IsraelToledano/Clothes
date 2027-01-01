// What the real worker asks the stylist for /outfits (the made-up AI only writes it down). stdin: the request's body. For run59.py.
// `replies` in the body: what the made-up AI answers, call by call.
import fs from "node:fs";
const worker = (await import("../../worker/worker.js")).default, asked = [], body = JSON.parse(fs.readFileSync(0)), replies = body.replies || [];
const env = { ACCESS_CODE: "x", AI: { async run(m, i) { asked.push(i.messages.map((x) => x.content)); const x = replies.shift(); if (!x) throw new Error("only listening"); return { response: JSON.stringify(x) }; } } };
const r = await worker.fetch(new Request("http://localhost/outfits", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ code: "x", ...body }) }), env, {});
console.log(JSON.stringify({ status: r.status, asked: asked[0] || null, all: asked, body: await r.text() }));
