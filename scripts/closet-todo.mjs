// What's still to fill in the owner's closet, for Claude, without a report from the phone (claude-inbox workflow, `list_key`).
// Reads the closet's latest cloud backup and the updates still waiting for the app, keeps only the pieces with something to
// do and their photos, and writes it encrypted: only the chat that made the key pair can open it. Prints counts, never contents.
//   node scripts/closet-todo.mjs            (in the workflow: API, TOKEN, PERSON, LIST_KEY = the public key, base64 PEM)
//   node scripts/closet-todo.mjs keys DIR   (in the chat: a new key pair)
//   node scripts/closet-todo.mjs open FILE DIR   (in the chat: DIR/key.pem opens FILE into DIR/todo.json and DIR/*.jpg)
import zlib from "zlib";
import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";

const LOOK_MORE = 4, DAY = 864e5;
export function todo(backup, inbox, now = Date.now()) {
  const items = Array.isArray(backup.items) ? backup.items : [], photos = backup.photos || {}, sent = new Set();
  for (const u of inbox || []) for (const x of (u.body && u.body.items) || []) { const id = x.id || (x.match && x.match.id); if (id) sent.add(id); }
  const ph = (it, n) => photos[it.id + "|" + n] || "";
  const out = [];
  for (const it of items) {
    if (it.sameAs) continue;
    const ok = (n) => Number.isInteger(n) && n >= 0 && n < (it.photos || 0), pack = (it.pack || []).filter(ok), studio = ok(it.studio);
    const why = [];
    if (it.claude !== "done") why.push("lookup");                                                 // the exact model, shop photos
    if (!pack.length && !studio && !(it.coverMine && ok(it.cover))) why.push(it.cut ? "cut-out only" : "no photo");
    if (studio && now - (it.studioAt || 0) < 3 * DAY) why.push("new studio photo: look at it");
    if (!why.length) continue;
    const { photos: n, webPhotos, webSrc, ...f } = it, row = { ...f, why, updateWaiting: sent.has(it.id), pictures: [] };
    const not = new Set([...(it.web || []), studio ? it.studio : -1]);
    if (why.includes("lookup") && !row.updateWaiting) for (let k = 0; k < (n || 0) && row.pictures.length < LOOK_MORE; k++) if (!not.has(k) && ph(it, k)) row.pictures.push({ kind: (it.labels || []).includes(k) ? "label" : "own", data: ph(it, k) });
    if (studio && why.length && ph(it, it.studio)) row.pictures.push({ kind: "studio", data: ph(it, it.studio) });
    out.push(row);
  }
  return { backupAt: backup.at, app: backup.appVersion, pieces: out, rest: items.filter((x) => !out.some((y) => y.id === x.id)).map((x) => ({ id: x.id, name: x.name, type: x.type, colour: x.colour, brand: x.brand })), waiting: (inbox || []).map((u) => ({ key: u.key, at: u.at, pieces: (u.body.items || []).length })) };
}
export function seal(text, pem) {
  const k = crypto.randomBytes(32), iv = crypto.randomBytes(12), c = crypto.createCipheriv("aes-256-gcm", k, iv), body = Buffer.concat([c.update(text, "utf8"), c.final()]);
  const key = crypto.publicEncrypt({ key: pem, oaepHash: "sha256" }, k), len = Buffer.alloc(2); len.writeUInt16BE(key.length);
  return Buffer.concat([len, key, iv, c.getAuthTag(), body]);
}
export function open(buf, pem) {
  const n = buf.readUInt16BE(0), k = crypto.privateDecrypt({ key: pem, oaepHash: "sha256" }, buf.subarray(2, 2 + n)), at = 2 + n;
  const d = crypto.createDecipheriv("aes-256-gcm", k, buf.subarray(at, at + 12)); d.setAuthTag(buf.subarray(at + 12, at + 28));
  return Buffer.concat([d.update(buf.subarray(at + 28)), d.final()]).toString("utf8");
}

const [cmd, a, b] = process.argv.slice(2);
if (process.argv[1] && path.basename(process.argv[1]) === "closet-todo.mjs") {
  if (cmd === "keys") {
    const { publicKey, privateKey } = crypto.generateKeyPairSync("rsa", { modulusLength: 3072, publicKeyEncoding: { type: "spki", format: "pem" }, privateKeyEncoding: { type: "pkcs8", format: "pem" } });
    fs.mkdirSync(a, { recursive: true, mode: 0o700 }); fs.writeFileSync(path.join(a, "key.pem"), privateKey, { mode: 0o600 });
    console.log(Buffer.from(publicKey).toString("base64"));
  } else if (cmd === "open") {
    const d = JSON.parse(open(fs.readFileSync(a), fs.readFileSync(path.join(b, "key.pem"), "utf8")));
    for (const p of d.pieces) p.pictures = p.pictures.map((x, k) => { const f = `${String(p.id).replace(/[^\w-]/g, "")}_${k}_${x.kind}.jpg`; fs.writeFileSync(path.join(b, f), Buffer.from(x.data.split(",")[1], "base64")); return f; });
    fs.writeFileSync(path.join(b, "todo.json"), JSON.stringify(d, null, 1));
    console.log("backup of", d.backupAt, "app", d.app, "| waiting updates", d.waiting.length);
    for (const p of d.pieces) console.log(p.id, "|", p.name, "|", p.brand || "-", "|", p.why.join(", "), p.updateWaiting ? "| an update for it is waiting" : "", "|", p.pictures.length, "photos", p.studioErr ? "| " + p.studioErr : "");
  } else {
    const { API, TOKEN, PERSON, LIST_KEY } = process.env, H = { "X-Drape-Code": TOKEN }, q = "?person=" + encodeURIComponent(PERSON || "Me");
    const r = await fetch(API + "/backup" + q, { headers: H });
    if (!r.ok) { console.log("The backup didn't come: " + r.status); process.exit(1); }
    let raw = Buffer.from(await r.arrayBuffer()); if (raw[0] === 0x1f && raw[1] === 0x8b) raw = zlib.gunzipSync(raw);   // packed since 1.31.2
    const backup = JSON.parse(raw.toString("utf8")), box = await (await fetch(API + "/inbox" + q, { headers: H })).json();
    const t = todo(backup, box.updates);
    fs.writeFileSync("closet-todo.bin", seal(JSON.stringify(t), Buffer.from(LIST_KEY, "base64").toString()));
    console.log(t.pieces.length + " pieces with something to do, " + t.pieces.filter((p) => p.why.includes("lookup") && !p.updateWaiting).length + " to look up");
  }
}
