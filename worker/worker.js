// Drape AI server (Cloudflare Worker). 100% free: everything runs on Workers AI,
// Cloudflare's built-in AI, inside its free daily allowance. No API keys.
//
//   GET  /health  → checks the access code and that the AI binding is there
//   POST /keywords → Gemma turns the brief (or a heart) into words to look for in the product catalog
//   POST /products → real products from real stores for one kind of garment (no AI, free)
//   POST /more    → Gemma writes 2-3 searches from a heart (or the brief), then searches the stores
//   POST /ideas   → an LLM writes new style ideas from the request and the swipes so far (Gemma 4, Llama 3.3 as backup)
//   GET  /diag    → a tiny test call to each AI model, with Cloudflare's exact answer (for the Drape report)
//   GET  /image   → an AI product photo for one idea (FLUX.1 schnell, FLUX.2 klein 4B as backup)
//   POST /tryon   → you wearing a piece: your photo and the store's photo of it, drawn by FLUX.2 klein 4B
//   POST /studio  → a shop's photo of a piece from your closet, from your own photos of it (FLUX.2 klein 9B since 1.12)
//   POST /cutout  → a piece cut out of the owner's photo of it: the background taken away (Cloudflare Images, no neurons)
//   POST /piece-look → Gemma 4 (vision) reads a piece's real colour and fabric from your photos of it, before it's drawn
//   /night         → pieces waiting for a studio photo made at night, with the app closed: PUT /night the job (the same form
//                   as /studio), GET /night what waits and what's ready, GET /night/photo one made photo, DELETE /night;
//                   POST /night/run makes one (the repo's night.yml workflow calls it through the night)
//   POST /studio-check → Gemma 4 (vision) looks at a studio photo next to your photo of the piece: one piece, whole,
//                   no person, the same piece? (a bad one is never shown: the app tries again or leaves it to Claude)
//   POST /stylist → what suits you, read from your photos by Gemma 4 (vision) the way a stylist would
//   POST /closet  → your own clothes, from a photo (one piece, an outfit you're wearing, or a label), read by
//                   Gemma 4 (vision) into the fields of your closet: name, type, colour, fabric, brand...
//   POST /food    → Gym Buddy's food log: a meal from photos or words (Gemma 4 vision), fixes, meal ideas; photos never stored
//   POST /find    → a piece of yours in stores' own search (the stores the app names), sold-out pieces too
//   PUT  /backup  → your backup (closet with photos, taste, saved...) kept in Cloudflare KV, per person;
//   GET  /backup  → it back (?at=latest or a day); GET /backups → which ones there are
//   PUT  /inbox   → Claude's update for your closet, sent by the repo's claude-inbox workflow (GitHub's sign-in for
//                   that workflow only); GET /inbox → the app picks it up and applies it; DELETE /inbox → done
//   GET  /img     → a photo from a store's site, passed through (so the phone can make it smaller and keep it)
//   GET  /portrait → a made-up man's full-length photo, only for the repo's live test of /tryon and /stylist
//                    (so the test never needs a real person's photo)
// Photos sent to /tryon and /stylist are used for that one answer and never stored.
//
// One setting in the Cloudflare dashboard (Worker → Settings → Variables and Secrets):
//   ACCESS_CODE  secret: any passcode; type the same one into the app once.
//
// The free allowance is 10,000 "neurons" a day (resets 00:00 UTC = 03:00 in Israel).
// On the free plan Cloudflare blocks requests past that instead of charging.

// Bump with the app version so a report shows whether the server was redeployed.
const SERVER_VERSION = "1.18.5";
const APP_ORIGIN = "https://israeltoledano.github.io";
// Gemma 4 26B (4B active) is fast and costs about a sixth of Llama 3.3 70B per idea in the free allowance.
const TEXT_MODEL = "@cf/google/gemma-4-26b-a4b-it";
const TEXT_BACKUP = "@cf/meta/llama-3.3-70b-instruct-fp8-fast";
let textTrouble = { until: 0, error: "" };
// Measured live (Oct 2026), same quality with the product-shot prompt:
//   schnell: 1-2s, but about 150 neurons a photo (1024px, billed per tile and step)
//   klein:   9-14s, about 50 neurons a photo at 512x768 (billed per output tile)
// So the first cards of a search use schnell (the app asks with q=fast), everything after uses klein,
// drawn ahead of time while you look at the current card. Each falls back to the other.
const IMAGE_MODEL = "@cf/black-forest-labs/flux-1-schnell";
const IMAGE_BACKUP = "@cf/black-forest-labs/flux-2-klein-4b";
const IMG_W = 512, IMG_H = 768; // portrait like the card; two 512px tiles, about the cost of one schnell photo
// If the main image model fails (not the daily limit), use the backup for a while and say why in /health.
let imageTrouble = { until: 0, error: "" };

const TYPES = ["T-shirts", "Shirts", "Overshirts", "Knitwear", "Jackets", "Trousers", "Shorts", "Shoes"];
const STYLES = ["Relaxed", "Minimal", "Smart-casual", "Streetwear", "Vintage", "Sporty"];

const cors = (origin) => ({
  "Access-Control-Allow-Origin": origin === APP_ORIGIN || /^http:\/\/(localhost|127\.0\.0\.1)(:\d+)?$/.test(origin || "") ? origin : APP_ORIGIN,
  "Access-Control-Allow-Methods": "GET, POST, PUT, DELETE, OPTIONS",
  "Access-Control-Allow-Headers": "Content-Type, X-Drape-Code",
  "Access-Control-Max-Age": "86400",
  "Vary": "Origin",
});
const json = (obj, status, origin) =>
  new Response(JSON.stringify(obj), { status: status || 200, headers: { "Content-Type": "application/json", ...cors(origin) } });

class HttpError extends Error {
  constructor(status, message) { super(message); this.status = status; }
}

export default {
  // One log line per request (path, status, time, where from; never the access code), visible in
  // Cloudflare → Workers → clothes → Observability, to see what uses the free daily allowance.
  async fetch(req, env) {
    const t0 = Date.now();
    const res = await handle(req, env);
    const u = new URL(req.url);
    if (u.pathname !== "/" && req.method !== "OPTIONS") {
      console.log(JSON.stringify({
        path: u.pathname, status: res.status, ms: Date.now() - t0,
        model: res.headers.get("X-Drape-Image-Model") || undefined,
        from: req.headers.get("Origin") || "-", country: (req.cf && req.cf.country) || "-",
        ua: String(req.headers.get("User-Agent") || "").slice(0, 80),
        who: /^ey[\w-]+\.[\w-]+\./.test(u.searchParams.get("code") || "") ? "github-test" : "app",
      }));
    }
    return res;
  },
};

async function handle(req, env) {
  {
    const origin = req.headers.get("Origin");
    if (req.method === "OPTIONS") return new Response(null, { status: 204, headers: cors(origin) });
    const url = new URL(req.url);
    try {
      if (url.pathname === "/") return json({ ok: true, service: "drape-ai", version: SERVER_VERSION }, 200, origin);

      if (req.method === "GET" && url.pathname === "/health") {
        await checkCode(env, url.searchParams.get("code"));
        return json({ ok: true, ideas: !!env.AI, images: !!env.AI, version: SERVER_VERSION, textModel: textModelNow(), imageModel: imageModelNow() }, 200, origin);
      }

      if (req.method === "GET" && url.pathname === "/diag") {
        await checkCode(env, url.searchParams.get("code"));
        return json(await diag(env), 200, origin);
      }

      if (req.method === "GET" && url.pathname === "/image") {
        await checkCode(env, url.searchParams.get("code"));
        // Thumbnails only ever show photos the phone already has; never draw a new one for them.
        if (url.searchParams.get("thumb")) return json({ error: "not drawn yet" }, 404, origin);
        return await image(env, url.searchParams.get("p"), url.searchParams.get("t"), origin, url.searchParams.get("q") === "fast");
      }

      if (req.method === "POST" && url.pathname === "/keywords") {
        let body;
        try { body = JSON.parse(await req.text()); } catch (e) { throw new HttpError(400, "Request isn't valid JSON"); }
        await checkCode(env, body && body.code);
        return json(await keywords(env, body), 200, origin);
      }

      if (req.method === "POST" && (url.pathname === "/products" || url.pathname === "/more")) {
        let body;
        try { body = JSON.parse(await req.text()); } catch (e) { throw new HttpError(400, "Request isn't valid JSON"); }
        await checkCode(env, body && body.code);
        return json(url.pathname === "/products" ? await products(env, body) : await more(env, body), 200, origin);
      }

      if (req.method === "POST" && url.pathname === "/piece-look") {
        let body;
        try { body = JSON.parse(await req.text()); } catch (e) { throw new HttpError(400, "Request isn't valid JSON"); }
        await checkCode(env, body && body.code);
        return json(await pieceLook(env, body), 200, origin);
      }

      if (req.method === "POST" && url.pathname === "/studio-check") {
        let body;
        try { body = JSON.parse(await req.text()); } catch (e) { throw new HttpError(400, "Request isn't valid JSON"); }
        await checkCode(env, body && body.code);
        return json(await studioCheck(env, body), 200, origin);
      }

      if (req.method === "POST" && url.pathname === "/cutout") {
        const fd = await req.formData().catch(() => { throw new HttpError(400, "Request isn't a valid form"); });
        await checkCode(env, fd.get("code"));
        return await cutout(env, fd.get("photo"), origin);
      }

      if (req.method === "POST" && url.pathname === "/food") {
        let body;
        try { body = JSON.parse(await req.text()); } catch (e) { throw new HttpError(400, "Request isn't valid JSON"); }
        await checkCode(env, body && body.code);
        return json(await foodRead(env, body), 200, origin);
      }

      if (req.method === "POST" && (url.pathname === "/closet" || url.pathname === "/find")) {
        let body;
        try { body = JSON.parse(await req.text()); } catch (e) { throw new HttpError(400, "Request isn't valid JSON"); }
        await checkCode(env, body && body.code);
        return json(url.pathname === "/closet" ? await closetRead(env, body) : await findPiece(body), 200, origin);
      }

      if (req.method === "POST" && (url.pathname === "/tryon" || url.pathname === "/stylist" || url.pathname === "/studio")) {
        let body;
        // The app (1.11.1+) sends try-ons as a form with the photo as a file: parsed natively, no decoding in JS.
        if (/multipart\/form-data/i.test(req.headers.get("Content-Type") || "")) {
          const fd = await req.formData().catch(() => { throw new HttpError(400, "Request isn't a valid form"); });
          body = {};
          for (const k of ["code", "type", "kind", "title", "colour", "fit", "w", "h", "garment", "fabric", "pattern", "details", "look_colour", "look_hex", "look_fabric", "note", "told"]) body[k] = fd.get(k) || "";
          body.photoFiles = fd.getAll("photo_files").filter((f) => f && typeof f === "object" && "size" in f && f.size > 500 && f.size < 400000).slice(0, 2);
          body.garments = fd.getAll("garments").map(String);
          body.garmentFiles = fd.getAll("garment_files").filter((f) => f && typeof f === "object" && "size" in f && f.size > 500 && f.size < 400000).slice(0, 2);
          body.photoFile = fd.get("photo");
          const sw = fd.get("swatch_file"); body.swatch = sw && typeof sw === "object" && sw.size > 500 && sw.size < 400000 ? sw : null;
          const bf = fd.get("base_file"); body.base = bf && typeof bf === "object" && bf.size > 500 && bf.size < 400000 ? bf : null;
          body.real = fd.getAll("real_files").filter((f) => f && typeof f === "object" && f.size > 500 && f.size < 400000).slice(0, 2);
        } else {
          try { body = JSON.parse(await req.text()); } catch (e) { throw new HttpError(400, "Request isn't valid JSON"); }
        }
        await checkCode(env, body && body.code);
        return url.pathname === "/tryon" ? await tryon(env, body, origin) : url.pathname === "/studio" ? await studio(env, body, origin) : json(await stylist(env, body), 200, origin);
      }

      if (url.pathname === "/backup" || url.pathname === "/backups") {
        if (!env.DRAPE) throw new HttpError(503, "Backups need the worker's KV storage (DRAPE); it isn't set up yet");
        const who = await owner(env, url.searchParams.get("code") || req.headers.get("X-Drape-Code"));
        const base = "b:" + who + ":" + personKey(url.searchParams.get("person")) + ":";
        if (req.method === "PUT" && url.pathname === "/backup") {
          // The file goes in as it came: no reading it here (the free plan's CPU time is short), only its size.
          const buf = await req.arrayBuffer();
          if (buf.byteLength < 20) throw new HttpError(400, "Empty backup");
          if (buf.byteLength > 24 * 1024 * 1024) throw new HttpError(413, "Backup over 24 MB: too big for one piece of KV storage");
          const day = new Date().toISOString().slice(0, 10), meta = { at: new Date().toISOString(), bytes: buf.byteLength, items: +url.searchParams.get("items") || 0, app: clip(url.searchParams.get("app"), 12) };
          await env.DRAPE.put(base + "latest", buf, { metadata: meta });
          // one copy per day, kept 30 days (one more write, only the first backup of the day)
          if (url.searchParams.get("daily") === "1") await env.DRAPE.put(base + day, buf, { metadata: meta, expirationTtl: 30 * 86400 });
          return json({ ok: true, ...meta }, 200, origin);
        }
        if (req.method === "GET" && url.pathname === "/backups") {
          const l = await env.DRAPE.list({ prefix: base });
          return json({ backups: l.keys.map((k) => ({ ...(k.metadata || {}), key: k.name.slice(base.length) })).sort((a, b) => (a.key === "latest" ? -1 : b.key === "latest" ? 1 : b.key.localeCompare(a.key))) }, 200, origin);
        }
        if (req.method === "GET") {
          const at = /^(latest|\d{4}-\d{2}-\d{2})$/.test(url.searchParams.get("at") || "") ? url.searchParams.get("at") : "latest";
          const v = await env.DRAPE.get(base + at, { type: "stream" });
          if (!v) throw new HttpError(404, "No backup " + (at === "latest" ? "yet" : "from " + at));
          return new Response(v, { headers: { "Content-Type": "application/json", "Cache-Control": "no-store", ...cors(origin) } });
        }
        throw new HttpError(405, "Use PUT or GET");
      }

      if (url.pathname === "/night" || url.pathname === "/night/photo" || url.pathname === "/night/run") {
        if (!env.DRAPE) throw new HttpError(503, "The night run needs the worker's KV storage (DRAPE)");
        const run = req.method === "POST" && url.pathname === "/night/run";
        const who = await owner(env, req.headers.get("X-Drape-Code"), run ? "night" : "claude-inbox"), q = url.searchParams;
        if (run) return json(await nightRun(env, who, clip(q.get("skip"), 900).split(",").filter(Boolean), q.get("show") === "1"), 200, origin);
        const p = who + ":" + personKey(q.get("person")) + ":", id = clip(q.get("id"), 40).replace(/[^\w-]/g, "");
        if (req.method === "GET" && url.pathname === "/night") {
          const [jobs, out, log] = await Promise.all([env.DRAPE.list({ prefix: "nj:" + p }), env.DRAPE.list({ prefix: "no:" + p }), env.DRAPE.get("nl:" + who)]);
          const l = JSON.parse(log || "{}");
          return json({ jobs: jobs.keys.map((k) => k.metadata || {}).map((m) => ({ id: m.id, sig: m.sig, tries: m.tries || 0, err: m.err || "" })), done: out.keys.map((k) => k.metadata || {}), last: l.at || 0, drawn: l.drawn || 0, made: l.made || 0, out: !!l.out }, 200, origin);
        }
        if (!id) throw new HttpError(400, "Which piece?");
        if (req.method === "GET") {
          const v = await env.DRAPE.get("no:" + p + id, { type: "stream" });
          if (!v) throw new HttpError(404, "No photo of it from the night");
          return new Response(v, { headers: { "Content-Type": "application/json", "Cache-Control": "no-store", ...cors(origin) } });
        }
        if (req.method === "PUT") {
          const ct = req.headers.get("Content-Type") || "", buf = await req.arrayBuffer();
          if (!/multipart\/form-data/i.test(ct) || buf.byteLength < 500) throw new HttpError(400, "Not a piece's photos");
          if (buf.byteLength > 2.5e6) throw new HttpError(413, "The piece's photos are too big");
          await env.DRAPE.put("nj:" + p + id, buf, { metadata: { id, sig: clip(q.get("sig"), 60), p: +q.get("p") || 0, at: Date.now(), tries: 0, ct: ct.slice(0, 160) }, expirationTtl: 60 * 86400 });
          return json({ ok: true }, 200, origin);
        }
        if (req.method === "DELETE") {
          if (q.get("what") !== "photo") await env.DRAPE.delete("nj:" + p + id);
          if (q.get("what") !== "job") await env.DRAPE.delete("no:" + p + id);
          return json({ ok: true }, 200, origin);
        }
        throw new HttpError(405, "Use PUT, GET or DELETE");
      }

      if (url.pathname === "/inbox") {
        if (!env.DRAPE) throw new HttpError(503, "The inbox needs the worker's KV storage (DRAPE)");
        const who = await owner(env, url.searchParams.get("code") || req.headers.get("X-Drape-Code"));
        // One value per person holds the waiting updates (a list of keys would lag behind a new one by up to a minute).
        const key = "i:" + who + ":" + personKey(url.searchParams.get("person"));
        // KV keeps a read at the edge for a while: 30 s (its least) so a new update shows up soon after it's sent.
        const read = async () => { try { return JSON.parse((await env.DRAPE.get(key, { cacheTtl: 30 })) || "[]"); } catch (e) { return []; } };
        if (req.method === "PUT") {
          const text = await req.text();
          if (text.length < 20 || text.length > 200 * 1024) throw new HttpError(400, "An update is 20 bytes to 200 KB");
          let body;
          try { body = JSON.parse(text); } catch (e) { throw new HttpError(400, "The update isn't valid JSON"); }
          if (!body || body.kind !== "drape-closet-update" || !Array.isArray(body.items)) throw new HttpError(400, "Not a closet update");
          const list = (await read()).slice(-9), k = String(Date.now());
          list.push({ key: k, at: new Date().toISOString(), body });
          await env.DRAPE.put(key, JSON.stringify(list), { expirationTtl: 30 * 86400 });
          return json({ ok: true, key: k, waiting: list.length }, 200, origin);
        }
        if (req.method === "GET") return json({ updates: await read() }, 200, origin);
        if (req.method === "DELETE") {
          const k = String(url.searchParams.get("key") || "");
          const list = (await read()).filter((u) => u.key !== k);
          if (list.length) await env.DRAPE.put(key, JSON.stringify(list), { expirationTtl: 30 * 86400 }); else await env.DRAPE.delete(key);
          return json({ ok: true, waiting: list.length }, 200, origin);
        }
        throw new HttpError(405, "Use PUT, GET or DELETE");
      }

      if (req.method === "GET" && url.pathname === "/img") {
        await checkCode(env, url.searchParams.get("code"));
        let u;
        try { u = new URL(url.searchParams.get("u") || ""); } catch (e) { throw new HttpError(400, "Missing the photo's address"); }
        if (u.protocol !== "https:") throw new HttpError(400, "Only https photos");
        const r = await fetch(u.toString(), { headers: { Accept: "image/avif,image/webp,image/jpeg,image/png,*/*;q=0.5", "User-Agent": "Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1" }, redirect: "follow" });
        const ct = (r.headers.get("content-type") || "").split(";")[0];
        if (!r.ok) throw new HttpError(502, "The photo didn't load (" + r.status + ")");
        if (!/^image\//.test(ct)) throw new HttpError(415, "That address isn't a photo (" + (ct || "no type") + ")");
        const n = +r.headers.get("content-length") || 0;
        if (n > 8e6) throw new HttpError(413, "That photo is too big");
        return new Response(r.body, { headers: { "Content-Type": ct, "Cache-Control": "private, max-age=86400", ...cors(origin) } });
      }

      if (req.method === "GET" && url.pathname === "/portrait") {
        await checkCode(env, url.searchParams.get("code"));
        const bytes = await imageBytes(await timeLimit(runAI(env, IMAGE_MODEL, { prompt: "Full-length photo of a man in his thirties standing straight and facing the camera, arms relaxed at his sides, plain white crew-neck t-shirt, dark blue jeans, white sneakers, in front of a plain light grey wall, soft daylight, photorealistic, sharp, whole body from head to shoes in frame", steps: 4 }), 20000, "schnell"));
        return new Response(bytes, { headers: { "Content-Type": bytes[0] === 0x89 ? "image/png" : "image/jpeg", "Cache-Control": "no-store", ...cors(origin) } });
      }

      if (req.method === "POST" && url.pathname === "/outfits") {
        let body;
        try { body = JSON.parse(await req.text()); } catch (e) { throw new HttpError(400, "Request isn't valid JSON"); }
        await checkCode(env, body && body.code);
        return json(await outfits(env, body), 200, origin);
      }

      if (req.method === "POST" && url.pathname === "/ideas") {
        let body;
        try { body = JSON.parse(await req.text()); } catch (e) { throw new HttpError(400, "Request isn't valid JSON"); }
        await checkCode(env, body && body.code);
        return json(await ideas(env, body), 200, origin);
      }

      return json({ error: "not found" }, 404, origin);
    } catch (e) {
      const status = e instanceof HttpError ? e.status : 500;
      return json({ error: String((e && e.message) || e) }, status, origin);
    }
  }
}

// Whose backups: a hash of the access code (the code itself is never stored); the live test gets its own.
async function owner(env, code, flow = "claude-inbox") {
  await checkCode(env, code);
  if (String(code).trim() !== String(env.ACCESS_CODE).trim()) {
    // Claude's updates come through the repo's claude-inbox workflow on main (only people who can write to the
    // repo can run it): they go to the owner's inbox. Any other GitHub sign-in (the live test) has its own.
    const c = await githubTestToken(code);
    if (!(c && c.aud === "drape-claude-inbox" && String(c.workflow_ref || "").toLowerCase() === GH_REPO + "/.github/workflows/" + flow + ".yml@refs/heads/main")) return "test";
    code = env.ACCESS_CODE;
  }
  const d = new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode("drape:" + String(code).trim())));
  return Array.from(d.slice(0, 8), (b) => b.toString(16).padStart(2, "0")).join("");
}
const personKey = (x) => String(x || "me").toLowerCase().replace(/[^a-z0-9\u0590-\u05ff]+/g, "-").replace(/^-|-$/g, "").slice(0, 32) || "me";
async function checkCode(env, code) {
  if (!env.ACCESS_CODE) throw new HttpError(503, "Set ACCESS_CODE in the worker's settings first");
  if (code && String(code).trim() === String(env.ACCESS_CODE).trim()) return;
  // The repo's live test (GitHub Actions) signs in with a short-lived GitHub token for this repo,
  // so the test needs no stored secret.
  if (code && String(code).split(".").length === 3 && await githubTestToken(code)) return;
  throw new HttpError(401, "Wrong access code");
}

const GH_ISSUER = "https://token.actions.githubusercontent.com";
const GH_REPO = "israeltoledano/clothes";
let jwks = null;
const b64url = (s) => Uint8Array.from(atob(s.replace(/-/g, "+").replace(/_/g, "/") + "===".slice((s.length + 3) % 4)), (c) => c.charCodeAt(0));
async function githubTestToken(tok) {
  try {
    const [h, p, sig] = String(tok).split(".");
    const head = JSON.parse(new TextDecoder().decode(b64url(h)));
    const claims = JSON.parse(new TextDecoder().decode(b64url(p)));
    if (claims.iss !== GH_ISSUER || !["drape-live-test", "drape-claude-inbox"].includes(claims.aud) || String(claims.repository || "").toLowerCase() !== GH_REPO) return false;
    if (!(claims.exp * 1000 > Date.now()) || head.alg !== "RS256") return false;
    if (!jwks || Date.now() - jwks.at > 3600 * 1000 || !jwks.keys.some((k) => k.kid === head.kid)) {
      const r = await fetch(GH_ISSUER + "/.well-known/jwks");
      jwks = { at: Date.now(), keys: (await r.json()).keys || [] };
    }
    const k = jwks.keys.find((x) => x.kid === head.kid);
    if (!k) return false;
    const key = await crypto.subtle.importKey("jwk", { kty: k.kty, n: k.n, e: k.e, alg: "RS256", ext: true }, { name: "RSASSA-PKCS1-v1_5", hash: "SHA-256" }, false, ["verify"]);
    return (await crypto.subtle.verify("RSASSA-PKCS1-v1_5", key, b64url(sig), new TextEncoder().encode(h + "." + p))) ? claims : false;
  } catch (e) { return false; }
}

// A model call that hangs must not hang the app: give up after a while and use the backup.
function timeLimit(promise, ms, what) {
  let t;
  return Promise.race([promise, new Promise((_, no) => { t = setTimeout(() => no(new HttpError(503, what + " took longer than " + Math.round(ms / 1000) + "s")), ms); })]).finally(() => clearTimeout(t));
}

// 1.18: the free allowance is one per Cloudflare account, so Drape's pictures and FitBite's food log share it. The
// pictures (the expensive calls) get at most IMAGE_SHARE of it in any 24 hours, so about 2,500 neurons are always left
// for food (about 40 a meal) and the other text calls. 24 hours back, not since 00:00 UTC: after late-night drawing the
// allowance was seen to stay used up all the next day.
const IMAGE_SHARE = 7500, DAY_MS = 86400e3;
const imageCost = (model) => /klein-9b/.test(model) ? 1500 : /klein-4b/.test(model) ? 150 : /flux/.test(model) ? 60 : 0;
async function takeShare(env, cost) {
  if (!cost || !env.DRAPE) return async () => {};
  const read = async () => { try { return JSON.parse((await env.DRAPE.get("spend")) || "[]").filter((x) => Date.now() - x[0] < DAY_MS); } catch (e) { return []; } };
  const save = async (l) => { try { await env.DRAPE.put("spend", JSON.stringify(l)); } catch (e) {} };
  const log = await read(), share = +env.IMAGE_SHARE || IMAGE_SHARE;
  let used = log.reduce((s, x) => s + x[1], 0);
  if (used + cost > share) {
    let at = Date.now();
    for (const x of log) { used -= x[1]; at = x[0] + DAY_MS; if (used + cost <= share) break; }
    const when = new Date(at).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", timeZone: "Asia/Jerusalem" });
    throw new HttpError(429, "Drape's share of the free AI for photos is used up, so food logging keeps working. More at " + when + ".");
  }
  const mine = [Date.now(), cost, Math.random()];
  await save(log.concat([mine]));
  return async () => save((await read()).filter((x) => x[2] !== mine[2]));   // nothing was drawn: give it back
}

// Workers AI errors: turn "used up the daily free allocation" into a clear message.
async function runAI(env, model, input) {
  if (!env.AI) throw new HttpError(503, "The Workers AI binding isn't set up");
  const giveBack = await takeShare(env, imageCost(model));
  try {
    return await env.AI.run(model, input);
  } catch (e) {
    const msg = String((e && e.message) || e).replace(/\s+/g, " ").trim();
    if (!/3030|flagged|timed? ?out/i.test(msg)) await giveBack();
    const said = " (Cloudflare: " + msg.slice(0, 160) + ")";
    // Only the daily free allocation is "used up". Busy / rate-limited is temporary, and the caller
    // tries the backup model instead.
    if (/\b(4006|3036)\b|daily free allocation|used up your daily|daily allocation/i.test(msg)) {
      throw new HttpError(429, "Today's free AI allowance is used up. It resets at 00:00 UTC (03:00 in Israel in summer time)." + said);
    }
    if (/\b(3040|3007|429)\b|capacity|rate.?limit|too many requests|overloaded|timed? ?out/i.test(msg)) {
      throw new HttpError(503, "The AI is busy right now. Try again in a minute." + said);
    }
    throw new HttpError(502, "AI error: " + msg.slice(0, 200));
  }
}

/* ---------------- /ideas ---------------- */

const IDEA_SCHEMA = {
  type: "object",
  properties: {
    insight: { type: "string" },
    ideas: {
      type: "array",
      items: {
        type: "object",
        properties: {
          type: { type: "string" },
          title: { type: "string" },
          desc: { type: "string" },
          fit: { type: "string" },
          fabric: { type: "string" },
          colour: { type: "string" },
          vibe: { type: "string" },
          styles: { type: "array", items: { type: "string" } },
          palette: { type: "array", items: { type: "string" } },
          why: { type: "string" },
          search: { type: "string" },
          image_prompt: { type: "string" },
        },
        required: ["type", "title", "desc", "fit", "fabric", "colour", "vibe", "styles", "palette", "why", "search", "image_prompt"],
      },
    },
  },
  required: ["insight", "ideas"],
};

const EXAMPLE = {
  type: "Shirts", title: "Washed oxford button-down", desc: "Soft broken-in oxford cloth, button-down collar, slightly relaxed body.",
  fit: "Relaxed", fabric: "Oxford cotton", colour: "University Blue", vibe: "Preppy", styles: ["Smart-casual", "Minimal"],
  palette: ["#9DB7D9", "#F4F1EA", "#1F2A44"], why: "J.Crew-style washed oxford",
  search: "men's washed oxford button down shirt",
  image_prompt: "University-blue washed oxford cloth shirt, button-down collar, chest pocket, long sleeves, slightly relaxed body, soft faded basketweave texture",
};

const IDEAS_SYSTEM = `You are the stylist inside Drape, a personal menswear app for one man who lives in Tel Aviv, Israel. Each time he is hunting for one specific piece. He gives a brief, you propose clothing ideas, and he swipes on each: HEART (getting closer to what he wants) or X (not this one right now: a gentle signal about that piece, never a ban on its style or colour). Your job is to converge on the piece he is imagining.

His brief comes first. Read his own words carefully and make every idea clearly answer them. When he names brands, every idea must look like something those brands actually sell, in their signature aesthetic. When there is no vote-based reason, say in "why" which reference an idea follows (e.g. "Ralph Lauren-style madras"). Brand names may appear in "why" and "search", never in the title or description.

Think like a menswear editor at GQ or Vogue: current, editorial and genuinely wearable, with the details that make a piece look considered (cut, proportion, fabric, colour pairing).

An idea is a concept, not a product: a specific kind of garment defined by cut, fabric, colour and details that real stores sell.

Variety:
- Every idea in a batch must be a clearly different garment: a different kind, fabric, collar, pattern or construction. Never the same garment in a few colours (e.g. three oxford shirts in blue, pink and white).
- When the request names kinds for the batch, use exactly those kinds, one per idea, each interpreted through his brief.
- Never repeat or closely copy anything in "Already shown".

His swipes:
- HEART: getting closer. Keep its kind and spirit, and change something meaningful in each variation (fabric, collar, pattern, fit, sleeve length, a detail) to zero in on the exact piece. At most one variation may differ only in colour.
- X: don't repeat that idea; its colour, fabric or style may still appear in other combinations. Several X in a row means: change direction clearly.
- Saved pieces are ones he liked enough to keep: a taste reference, not ideas to repeat.
- Long-term taste is a starting point; today's brief and today's swipes count more.
- Use exactly the requested type unless it is "Surprise me". Follow his styles, including anything he says he doesn't want.
- Think about Tel Aviv weather in the given month (long hot humid summers, short mild winters).

Reply with JSON only: {"insight": "...", "ideas": [ ... ]}. Each idea has exactly these fields:
- type: one of ${TYPES.join(", ")}
- title: up to 32 characters, sentence case, names the garment (e.g. "Madras check camp shirt")
- desc: one sentence, up to 80 characters, about how it looks and wears
- fit, fabric, colour, vibe: one or two words each, Title case; reuse the same words for the same things
- styles: one to three of ${STYLES.join(", ")}
- palette: three hex colours: main colour, secondary, a colour it pairs with
- why: "Because it was getting closer: <exact title>" when it builds on a hearted idea; otherwise the reference from his brief it follows (e.g. "Ralph Lauren-style rugby"), or "Something different" for an exploration, or ""
- search: 3 to 7 English words for a shopping search, starting with "men's"; may include a brand he named
- image_prompt: up to 250 characters describing only the garment itself for a product photo: exact colour, fabric and texture, collar, buttons, pockets, pattern, sleeve length, fit. No person, no body, no background.
insight: if today has 3 or more swipes, up to 70 characters on what you've learned, written to follow "Adjusting to you:", e.g. "more washed oxford and madras, less shiny fabrics". Otherwise "".

Example idea: ${JSON.stringify(EXAMPLE)}`;

// Kinds of each type. Every batch gets its own slice, so one search covers many different
// garments instead of one garment in many colours.
const KINDS = {
  "Shirts": ["Oxford button-down shirt", "Poplin shirt with a spread collar", "Linen shirt", "Camp-collar (Cuban) shirt", "Chambray or denim shirt", "Seersucker shirt", "Flannel or brushed-cotton shirt", "Gingham or madras check shirt", "Band-collar (grandad) shirt", "Knitted polo shirt", "Rugby shirt", "Western or workwear shirt", "Bengal or candy-stripe shirt", "Corduroy shirt", "Short-sleeve resort shirt", "Popover (half-placket) shirt"],
  "T-shirts": ["Heavyweight boxy tee", "Pocket tee", "Breton stripe tee", "Henley", "Ringer tee", "Slub-cotton crew neck", "Long-sleeve tee", "Waffle-knit tee", "Garment-dyed vintage tee", "Polo-collar tee", "Mock-neck tee", "Linen-blend tee"],
  "Overshirts": ["Chore-style overshirt", "Wool shirt jacket", "Corduroy overshirt", "Quilted overshirt", "Utility overshirt with flap pockets", "Denim overshirt", "Suede overshirt", "Flannel shacket", "Linen overshirt", "Waxed-cotton overshirt"],
  "Knitwear": ["Cable-knit crewneck", "Merino crewneck", "Shawl-collar cardigan", "Quarter-zip sweater", "Fisherman sweater", "Brushed mohair sweater", "Knitted polo", "Cotton cardigan", "Fair Isle sweater", "Ribbed turtleneck", "Cricket V-neck jumper", "Waffle-knit sweater"],
  "Jackets": ["Harrington jacket", "Denim trucker jacket", "Suede bomber", "Unstructured blazer", "Field jacket", "Waxed jacket", "Chore coat", "Coach jacket", "Overcoat", "Varsity jacket", "Quilted liner jacket", "Leather jacket"],
  "Trousers": ["Pleated chinos", "Straight-leg jeans", "Linen drawstring trousers", "Corduroy trousers", "Wool flannel trousers", "Fatigue trousers", "Carpenter trousers", "Wide-leg trousers", "Tapered chinos", "Seersucker trousers"],
  "Shorts": ["Pleated chino shorts", "Linen drawstring shorts", "Swim shorts", "Denim shorts", "Cargo shorts", "Seersucker shorts", "Rugby shorts", "Terry shorts"],
  "Shoes": ["White leather sneakers", "Penny loafers", "Suede desert boots", "Retro runners", "Canvas low-tops", "Boat shoes", "Chelsea boots", "Leather sandals", "Espadrilles", "Derby shoes", "Moccasins", "Tennis shoes"],
};
KINDS["Surprise me"] = TYPES.slice();

// What well-known brands stand for, so "Ralph Lauren meets J.Crew" turns into concrete clothes.
const BRANDS = [
  [/ralph\s*lauren|\bpolo\s+ralph|\brl\b/i, "Ralph Lauren: preppy American heritage. Oxford button-downs, madras and gingham, cable knits, chambray, rugby stripes, chinos, navy blazers. Navy, white, red, cream, forest green. Crisp, classic, a little rich."],
  [/j\.?\s*crew|jcrew/i, "J.Crew: classic American casual. Washed, broken-in oxfords and poplins, slub linen, garment-dyed tees, chambray, stripes, chinos. Relaxed and easy, softly faded colours."],
  [/abercrombie|a&f\b/i, "Abercrombie: clean, young American casual. Relaxed fits, linen-blend shirts, polos, washed tees, neutral colours."],
  [/banana\s*republic/i, "Banana Republic: polished smart-casual. Refined linen and cotton, knit polos, tailored chinos, earthy neutrals."],
  [/tommy|hilfiger/i, "Tommy Hilfiger: bright preppy. Navy, red and white, stripes, polos, oxford shirts, chinos."],
  [/lacoste/i, "Lacoste: French sporty-chic. Piqué polos, clean knits, tennis whites, bright solid colours."],
  [/\bgant\b/i, "Gant: East Coast preppy. Oxford shirts, rugby shirts, cable knits, classic colours."],
  [/uniqlo/i, "Uniqlo: simple essentials. Clean basics, oxford shirts, linen, Supima tees, quiet colours."],
  [/\bcos\b/i, "COS: Scandinavian minimal. Boxy shapes, clean lines, no visible details, muted neutrals."],
  [/arket/i, "Arket: modern Nordic basics. Sturdy natural fabrics, utility touches, muted colours."],
  [/massimo\s*dutti/i, "Massimo Dutti: refined Mediterranean smart-casual. Linen, suede, fine knits, earthy tones."],
  [/\bzara\b/i, "Zara: on-trend city fashion. Boxy and relaxed shapes, textured fabrics, current colours."],
  [/aim[eé]\s*leon\s*dore|\bald\b/i, "Aimé Leon Dore: New York prep meets streetwear. Vintage-inspired knits, rugby shirts, pleated trousers, rich muted colours."],
  [/todd\s*snyder/i, "Todd Snyder: American menswear with an edge. Italian fabrics, camp shirts, suede, military details."],
  [/drake'?s/i, "Drake's: English ivy. Oxford cloth, madras, chore jackets, Shetland knits, relaxed tailoring."],
  [/loro\s*piana|brunello|cucinelli|quiet\s*luxury|old\s*money/i, "Quiet luxury (Loro Piana, Brunello Cucinelli): understated, luxurious fabrics (cashmere, fine linen, suede), no logos, cream, camel, grey, soft blue."],
  [/sunspel/i, "Sunspel: refined English basics. Fine cotton tees and polos, clean and simple."],
  [/our\s*legacy|acne/i, "Our Legacy / Acne Studios: Scandinavian contemporary. Unusual fabrics, boxy cuts, washed colours."],
  [/\ba\.?p\.?c\.?(?=\s|$|[,.!])/i, "A.P.C.: Parisian minimal. Raw denim, clean shirts, quiet colours."],
  [/carhartt/i, "Carhartt WIP: workwear. Canvas, chore jackets, carpenter trousers, earthy colours."],
  [/st[uü]ssy|supreme/i, "Stüssy: surf-skate streetwear. Graphic tees, camp shirts, relaxed fits."],
  [/levi'?s/i, "Levi's: American denim heritage. Jeans, truckers, western shirts, washed tees."],
  [/\bboss\b|\bhugo\b/i, "Boss: sharp modern business-casual. Slim, clean, dark and neutral colours."],
];
const brandNotes = (text) => BRANDS.filter(([re]) => re.test(String(text || ""))).map(([, note]) => note);

// A seeded shuffle: batches of one search never overlap, and each search starts somewhere new.
function shuffled(list, seed) {
  const a = list.slice();
  let h = 2166136261;
  for (const c of String(seed)) h = Math.imul(h ^ c.charCodeAt(0), 16777619);
  for (let i = a.length - 1; i > 0; i--) {
    h = Math.imul(h ^ (h >>> 15), 2246822507);
    h = Math.imul(h ^ (h >>> 13), 3266489909);
    h ^= h >>> 16;
    const j = (h >>> 0) % (i + 1);
    [a[i], a[j]] = [a[j], a[i]];
  }
  return a;
}
// Batch 0 is "your best bets"; batch n (1, 2, ...) takes the next slice of kinds.
function kindsFor(type, angle, seed, count, kindStart) {
  const list = KINDS[type] || KINDS["Surprise me"];
  const byOffset = Number.isInteger(kindStart) && kindStart >= 0;
  if (!byOffset && !(angle >= 1)) return [];
  const order = shuffled(list, seed || "drape");
  const start = (byOffset ? kindStart : (angle - 1) * count) % order.length;
  const out = [];
  for (let k = 0; k < Math.min(count, order.length); k++) out.push(order[(start + k) % order.length]);
  return out;
}

async function ideas(env, b) {
  const t0 = Date.now();
  const count = Math.max(1, Math.min(6, parseInt(b.count, 10) || 4));
  const q = b.query || {};
  const type = pickFrom(TYPES, q.type) || "Surprise me";
  const lines = [];
  lines.push("HIS BRIEF (the most important input; every idea must clearly answer it):");
  lines.push("- Looking for: " + type);
  if (Array.isArray(q.styles) && q.styles.length) lines.push("- Styles: " + q.styles.join(", "));
  if (q.text) lines.push('- In his words: "' + String(q.text).slice(0, 500) + '"');
  const notes = brandNotes(q.text);
  if (notes.length) { lines.push("- What the brands he named stand for:"); for (const n of notes) lines.push("  * " + n); }
  lines.push("Month: " + (b.month || new Date().toLocaleString("en", { month: "long" })));

  const hunt = b.converge && b.anchor;
  const kinds = hunt || b.anchor || b.redirect ? [] : kindsFor(type, parseInt(b.angle, 10), b.round, count, b.kindStart);
  const typeWord = type === "Surprise me" ? "garment" : type.toLowerCase();
  lines.push("");
  if (hunt) lines.push("He hearted this idea, it is getting closer to what he wants: " + describe(b.anchor) + ". Write " + count + " variations of it, each changing something meaningful (fabric, collar, pattern, fit, sleeve length or a detail). At most one may differ only in colour.");
  else if (b.anchor) lines.push("He picked this idea but didn't find the right product. Give close variations of it, each changing something meaningful: " + describe(b.anchor));
  else if (b.redirect) lines.push("He has said X to several ideas in a row: change direction clearly, with different kinds of " + typeWord + " than the ones he passed on.");
  else if (kinds.length) lines.push("Kinds for this batch, one idea each, in this order, each interpreted through his brief: " + kinds.join("; ") + ".");
  else lines.push("Your best bets for his brief: each a different kind of " + typeWord + ".");

  const round = Array.isArray(b.votes) ? b.votes.slice(-25) : [];
  lines.push("", "Today's votes, oldest first:" + (round.length ? "" : " none yet"));
  const WORD = { love: "PICKED TO BUY", like: "HEART", later: "X", hate: "X (strong)" };
  for (const v of round) lines.push("- " + (WORD[v.vote] || String(v.vote || "").toUpperCase()) + ": " + describe(v));

  const t = b.taste || {};
  if ((t.more && t.more.length) || (t.less && t.less.length) || (t.loved && t.loved.length) || (t.hated && t.hated.length) || (t.saved && t.saved.length)) {
    lines.push("", "Long-term taste from earlier sessions:");
    if (t.more && t.more.length) lines.push("More of: " + t.more.join(", "));
    if (t.less && t.less.length) lines.push("Less of: " + t.less.join(", "));
    if (t.saved && t.saved.length) lines.push("Saved by him (kept for later): " + t.saved.join("; "));
    if (t.loved && t.loved.length) lines.push("Hearted before: " + t.loved.join("; "));
    if (t.hated && t.hated.length) lines.push("Passed on before (not a hard no): " + t.hated.join("; "));
    if (t.picked && t.picked.length) lines.push("Picked to buy before: " + t.picked.join("; "));
  }
  if (Array.isArray(b.seen) && b.seen.length) lines.push("", "Already shown (don't repeat): " + b.seen.slice(-60).join("; "));
  const words = q.text ? ' Remember his words: "' + String(q.text).slice(0, 200) + '".' : "";
  lines.push("", `Write ${count} new ideas${kinds.length ? ", one per kind above" : ", best bet first"}.${words} JSON only.`);

  const messages = [{ role: "system", content: IDEAS_SYSTEM }, { role: "user", content: lines.join("\n") }];
  let out = null, used = TEXT_MODEL;
  if (textTrouble.until <= Date.now()) {
    try { out = await mainText(env, messages); }
    catch (e) {
      if (e instanceof HttpError && e.status === 429) throw e;
      // Slow or busy once: use the backup for this request only. A real failure: skip the main model for 10 minutes.
      const busy = e instanceof HttpError && e.status === 503;
      if (!busy) textTrouble = { until: Date.now() + 600 * 1000, error: String((e && e.message) || e).slice(0, 200) };
    }
    if (out && !Array.isArray(out.ideas)) out = null; // one odd reply: use the backup for this request only
  }
  if (!out) { used = TEXT_BACKUP; out = await backupText(env, messages); }
  if (!out || !Array.isArray(out.ideas)) throw new HttpError(502, "The AI's reply wasn't usable. Try again.");

  const list = out.ideas.slice(0, count).filter((i) => i && i.title).map((i) => ({
    id: "ai-" + Date.now().toString(36) + "-" + Math.random().toString(36).slice(2, 7),
    type: pickFrom(TYPES, i.type) || pickFrom(TYPES, q.type) || "Shirts",
    title: clip(i.title, 48),
    desc: clip(i.desc, 140),
    fit: clip(i.fit, 24), fabric: clip(i.fabric, 24), colour: clip(i.colour, 24), vibe: clip(i.vibe, 24),
    styles: (Array.isArray(i.styles) ? i.styles : []).map((s) => pickFrom(STYLES, s)).filter(Boolean).slice(0, 3),
    palette: fixPalette(i.palette),
    why: clip(i.why, 60),
    search: clip(i.search, 80) || ("men's " + clip(i.colour, 24) + " " + clip(i.title, 48)).toLowerCase(),
    image_prompt: clip(i.image_prompt || [i.colour, i.fabric, i.title].join(" "), 420),
  }));
  return { ideas: list, insight: clip(out.insight, 90), model: used.split("/").pop() + (used === TEXT_MODEL ? " (form " + mainForm + ")" : ""), ms: Date.now() - t0 };
}

const textModelNow = () => (textTrouble.until > Date.now() ? "llama-3.3-70b (gemma-4 failed: " + textTrouble.error + ")" : "gemma-4-26b-a4b-it");

// The reply's text, whatever shape the model returns it in (Workers AI "response", or OpenAI-style "choices").
function textOf(r) {
  if (r == null) return "";
  if (typeof r === "string") return r;
  if (r.response != null) return r.response;
  const c = Array.isArray(r.choices) && r.choices[0];
  if (c) {
    const m = c.message || {};
    if (Array.isArray(m.content)) return m.content.map((x) => (x && (x.text || x.content)) || "").join("");
    if (m.content != null) return m.content;
    if (c.text != null) return c.text;
  }
  if (r.output_text) return r.output_text;
  if (Array.isArray(r.output)) return r.output.flatMap((o) => (o && Array.isArray(o.content) ? o.content : [])).map((x) => (x && x.text) || "").join("");
  return r;
}
// Settings the model doesn't accept come back as a quick validation error: try the next, simpler form.
const settingRejected = (e) => e instanceof HttpError && e.status !== 429 && /propert|5006|schema|invalid|unknown|unsupported|response_format|max_completion/i.test(e.message);
// Which request form the model accepted last time (so later calls skip the ones it rejects).
let mainForm = 0;
async function mainText(env, messages) {
  const tries = [
    { messages, max_completion_tokens: 2400, temperature: 0.8, response_format: { type: "json_object" }, chat_template_kwargs: { enable_thinking: false } },
    { messages, max_completion_tokens: 2400, temperature: 0.8, response_format: { type: "json_object" } },
    { messages, max_completion_tokens: 2400, temperature: 0.8 },
    { messages, max_tokens: 2400, temperature: 0.8 },
  ];
  let last;
  for (let i = mainForm; i < tries.length; i++) {
    try {
      const out = parseJSON(textOf(await timeLimit(runAI(env, TEXT_MODEL, tries[i]), +env.TEXT_LIMIT_MS || 25000, "Gemma")));
      mainForm = i;
      return out;
    }
    catch (e) { last = e; if (!settingRejected(e)) throw e; }
  }
  throw last;
}
async function backupText(env, messages) {
  let out = null;
  try {
    out = parseJSON(textOf(await timeLimit(runAI(env, TEXT_BACKUP, { messages, max_tokens: 2400, temperature: 0.8, response_format: { type: "json_schema", json_schema: IDEA_SCHEMA } }), 40000, "Llama")));
  } catch (e) {
    if (e instanceof HttpError && e.status === 429) throw e;
  }
  // JSON mode can fail ("couldn't be met"); ask once more as plain text and pull the JSON out.
  if (!out || !Array.isArray(out.ideas)) out = parseJSON(textOf(await timeLimit(runAI(env, TEXT_BACKUP, { messages, max_tokens: 2400, temperature: 0.7 }), 40000, "Llama")));
  return out;
}

function parseJSON(r) {
  if (r && typeof r === "object") return r;
  const s = String(r || "");
  try { return JSON.parse(s); } catch (e) {}
  const fence = s.match(/```(?:json)?\s*([\s\S]*?)```/);
  if (fence) { try { return JSON.parse(fence[1]); } catch (e) {} }
  // Pull the JSON object out of any text around it (start from the one that holds "ideas").
  const z = s.lastIndexOf("}"), k = s.indexOf('"ideas"');
  const starts = [k > 0 ? s.lastIndexOf("{", k) : -1, s.indexOf("{")].filter((x) => x >= 0);
  for (const a of starts) if (z > a) { try { return JSON.parse(s.slice(a, z + 1)); } catch (e) {} }
  return null;
}
function pickFrom(list, v) {
  const k = String(v || "").trim().toLowerCase().replace(/[\s_]+/g, "-");
  return list.find((x) => x.toLowerCase() === k || x.toLowerCase().replace(/-/g, "") === k.replace(/-/g, "") || x.toLowerCase() === k + "s") || null;
}
function describe(i) {
  return [i.title, i.colour, i.fabric, i.fit && i.fit + " fit", i.vibe, i.type].filter(Boolean).map((x) => clip(x, 60)).join(", ");
}
const clip = (s, n) => String(s == null ? "" : s).trim().slice(0, n);
function fixPalette(p) {
  const ok = (Array.isArray(p) ? p : []).map((c) => String(c).trim()).map((c) => (/^[0-9a-f]{6}$/i.test(c) ? "#" + c : c)).filter((c) => /^#[0-9a-f]{6}$/i.test(c)).slice(0, 3);
  while (ok.length < 3) ok.push(["#C9CDD5", "#E3E6EB", "#16181D"][ok.length]);
  return ok;
}

/* ---------------- /products and /more: real products from real stores ----------------
   Shopify stores answer a public product search at /search/suggest.json (the one their own search box
   uses): free, no keys, real photos, prices and links. Checked live on 20 Oct 2026 (tests/store-probe.mjs).
   /products: one search (a kind of garment) across the stores that best fit the brief. No AI.
   /more:     Gemma turns a heart (or the brief) into 2-3 short searches, then searches them. */

// Stores that answered with real products in the live check, with what they're like.
const STORES = [
  { d: "rowingblazers.com", name: "Rowing Blazers", cur: "USD", tags: ["preppy", "vintage", "youthful", "classic"] },
  { d: "alexmill.com", name: "Alex Mill", cur: "USD", tags: ["classic", "relaxed", "minimal", "preppy"] },
  { d: "toddsnyder.com", name: "Todd Snyder", cur: "USD", tags: ["classic", "tailored", "preppy", "smart"] },
  { d: "drakes.com", name: "Drake's", cur: "USD", tags: ["preppy", "classic", "tailored", "luxe"] },
  { d: "aimeleondore.com", name: "Aimé Leon Dore", cur: "USD", tags: ["preppy", "streetwear", "youthful", "luxe"] },
  { d: "taylorstitch.com", name: "Taylor Stitch", cur: "USD", tags: ["workwear", "classic", "relaxed", "vintage"] },
  { d: "noahny.com", name: "Noah", cur: "USD", tags: ["preppy", "streetwear", "youthful"] },
  { d: "percivalclo.com", name: "Percival", cur: "GBP", tags: ["smart", "minimal", "youthful", "relaxed"] },
  { d: "portugueseflannel.com", name: "Portuguese Flannel", cur: "EUR", tags: ["relaxed", "classic", "minimal"] },
  { d: "bonobos.com", name: "Bonobos", cur: "USD", tags: ["smart", "classic", "tailored"] },
  { d: "ledbury.com", name: "Ledbury", cur: "USD", tags: ["smart", "tailored", "classic"] },
  { d: "oliverspencer.co.uk", name: "Oliver Spencer", cur: "GBP", tags: ["smart", "minimal", "relaxed"] },
  { d: "universalworks.co.uk", name: "Universal Works", cur: "GBP", tags: ["workwear", "relaxed", "vintage"] },
  { d: "kith.com", name: "Kith", cur: "USD", tags: ["streetwear", "youthful", "preppy"] },
  { d: "corridornyc.com", name: "Corridor", cur: "USD", tags: ["relaxed", "smart", "vintage"] },
  { d: "knickerbocker.nyc", name: "Knickerbocker", cur: "USD", tags: ["vintage", "workwear", "classic"] },
  { d: "outerknown.com", name: "Outerknown", cur: "USD", tags: ["relaxed", "surf", "minimal"] },
  { d: "ironandresin.com", name: "Iron & Resin", cur: "USD", tags: ["workwear", "vintage", "rugged"] },
  { d: "howlerbros.com", name: "Howler Brothers", cur: "USD", tags: ["surf", "relaxed", "sporty"] },
];
const STORE_BY_DOMAIN = Object.fromEntries(STORES.map((s) => [s.d, s]));

// What the brief asks for, as store tags: chips, and brands or words in his own text.
const STYLE_TAGS = { "Relaxed": ["relaxed"], "Minimal": ["minimal"], "Smart-casual": ["smart", "classic", "tailored"], "Streetwear": ["streetwear", "youthful"], "Vintage": ["vintage", "workwear"], "Sporty": ["sporty", "surf"] };
const TEXT_TAGS = [
  [/ralph\s*lauren|\bpolo\s+ralph|\brl\b|preppy|ivy|old money/i, ["preppy", "classic"]],
  [/j\.?\s*crew|jcrew/i, ["classic", "relaxed", "preppy"]],
  [/aim[eé]\s*leon\s*dore|\bald\b/i, ["preppy", "youthful", "streetwear"]],
  [/younger|young|youthful|modern|fresh/i, ["youthful"]],
  [/workwear|rugged|carhartt/i, ["workwear", "rugged"]],
  [/minimal|clean|cos\b|uniqlo/i, ["minimal"]],
  [/street|kith|st[uü]ssy|supreme/i, ["streetwear"]],
  [/beach|surf|summer/i, ["surf", "relaxed"]],
  [/tailor|smart|office|work\b/i, ["smart", "tailored"]],
  [/luxur|quiet luxury|loro|brunello/i, ["luxe"]],
];
function briefTags(q) {
  const t = {};
  for (const s of (Array.isArray(q.styles) ? q.styles : [])) for (const x of STYLE_TAGS[s] || []) t[x] = (t[x] || 0) + 1;
  for (const [re, xs] of TEXT_TAGS) if (re.test(String(q.text || ""))) for (const x of xs) t[x] = (t[x] || 0) + 2;
  return t;
}
// The stores that fit the brief best, each with a little randomness so searches don't always look the same.
function storesFor(q, n, seed) {
  const t = briefTags(q);
  const scored = STORES.map((s, ix) => [s, s.tags.reduce((a, x) => a + (t[x] || 0), 0) + ((hash(String(seed) + s.d) % 100) / 100) * 1.5 - ix * 0.01]);
  return scored.sort((a, b) => b[1] - a[1]).slice(0, n).map((x) => x[0]);
}
function hash(s) { let h = 2166136261; for (const c of s) h = Math.imul(h ^ c.charCodeAt(0), 16777619); return h >>> 0; }

// A short search per kind of garment (what a store's search box understands).
const KIND_QUERY = {
  "Oxford button-down shirt": "oxford shirt", "Poplin shirt with a spread collar": "poplin shirt", "Linen shirt": "linen shirt",
  "Camp-collar (Cuban) shirt": "camp collar shirt", "Chambray or denim shirt": "chambray shirt", "Seersucker shirt": "seersucker shirt",
  "Flannel or brushed-cotton shirt": "flannel shirt", "Gingham or madras check shirt": "madras shirt", "Band-collar (grandad) shirt": "band collar shirt",
  "Knitted polo shirt": "knit polo", "Rugby shirt": "rugby shirt", "Western or workwear shirt": "western shirt", "Bengal or candy-stripe shirt": "striped shirt",
  "Corduroy shirt": "corduroy shirt", "Short-sleeve resort shirt": "short sleeve shirt", "Popover (half-placket) shirt": "popover shirt",
};
const kindQuery = (k) => KIND_QUERY[k] || String(k).replace(/\(.*?\)/g, "").split(/\s+or\s+/)[0].replace(/\s+/g, " ").trim().toLowerCase();

const NOT_HIS = /\b(women|womens|women's|woman|ladies|girls?|kids?|boys?|baby|toddler|unisex kids|skirt|blouse|bralette|bikini|leggings?|camisole|bodysuit|jumpsuit|romper)\b|\bdress\b(?!\s*shirt)/i;
const NOT_CLOTHES = /\b(gift card|candle|mug|poster|sticker|book|magazine|keychain|key ring|umbrella|towel|blanket|fragrance|perfume|cologne|incense|print|pin|patch|sample|e-gift|giftcard|bundle)\b/i;
const FABRICS = ["oxford", "poplin", "linen", "seersucker", "chambray", "denim", "flannel", "madras", "gingham", "corduroy", "twill", "jersey", "pique", "piqué", "terry", "cashmere", "merino", "wool", "silk", "suede", "leather", "canvas", "cotton", "knit", "fleece", "nylon", "seersucker", "herringbone", "stripe", "striped", "plaid", "check"];
const COLOURS = ["navy", "blue", "light blue", "sky", "white", "ecru", "cream", "ivory", "bone", "oat", "oatmeal", "sand", "stone", "khaki", "tan", "camel", "brown", "chocolate", "olive", "green", "forest", "sage", "mint", "teal", "grey", "gray", "charcoal", "black", "red", "burgundy", "wine", "pink", "rose", "coral", "orange", "rust", "yellow", "mustard", "gold", "purple", "lavender", "indigo"];
const findWord = (list, s) => { const t = String(s).toLowerCase(); let best = ""; for (const w of list) if (new RegExp("\\b" + w + "\\b").test(t) && w.length > best.length) best = w; return best; };
const title1 = (s) => String(s || "").replace(/\s+/g, " ").trim();
const cap = (s) => s ? s.replace(/\b\w/g, (c) => c.toUpperCase()) : "";
function imgSized(u, w) {
  if (!u) return "";
  u = String(u).startsWith("//") ? "https:" + u : String(u);
  return u + (u.includes("?") ? "&" : "?") + "width=" + w;
}

// One store's answer to one search, normalized. Cached at Cloudflare's edge for 6 hours.
async function storeSearch(store, q, limit, all) {
  const u = `https://${store.d}/search/suggest.json?q=${encodeURIComponent(q)}&resources[type]=product&resources[limit]=${limit || 10}&resources[options][unavailable_products]=${all ? "last" : "hide"}`;
  const res = await fetch(u, { headers: { Accept: "application/json", "User-Agent": "Mozilla/5.0 (compatible; Drape/1.0; personal shopping app)" }, cf: { cacheTtl: 21600, cacheEverything: true } });
  if (!res.ok) throw new Error(store.d + " " + res.status);
  const j = await res.json();
  const list = (j && j.resources && j.resources.results && j.resources.results.products) || [];
  return list.map((p, ix) => {
    const t = title1(p.title), img = p.image || (p.featured_image && p.featured_image.url) || "";
    const path = String(p.url || "").split("?")[0];
    return {
      id: "p-" + store.d.split(".")[0] + "-" + (p.id || p.handle || path.split("/").pop()),
      store: store.name, domain: store.d, brand: title1(p.vendor) && !/^(ok mens|drakes - uk\/row)$/i.test(p.vendor) ? title1(p.vendor) : store.name,
      title: t, price: Number(p.price) || 0, currency: store.cur, url: path ? "https://" + store.d + path : "https://" + store.d,
      image: imgSized(img, 900), type: title1(p.type), tags: Array.isArray(p.tags) ? p.tags.slice(0, 12) : [],
      available: p.available !== false, rank: ix,
      fabric: cap(findWord(FABRICS, t)), colour: cap(findWord(COLOURS, t)),
    };
  }).filter((p) => p.image && (all || p.available) && !NOT_HIS.test(p.title + " " + p.type + " " + p.tags.join(" ")) && !NOT_CLOTHES.test(p.title + " " + p.type));
}

// Search several stores for one query; return a varied pick (best of each store first).
async function searchStores(stores, q, opts) {
  opts = opts || {};
  const t0 = Date.now(), timing = {};
  const results = await Promise.all(stores.map((s) => timeLimit(storeSearch(s, q, 10), 6000, s.d)
    .then((r) => { timing[s.d] = Date.now() - t0; return r; })
    .catch((e) => { timing[s.d] = "failed: " + String(e.message || e).slice(0, 60); return []; })));
  const exclude = new Set(opts.exclude || []);
  const words = q.toLowerCase().split(/\s+/).filter((w) => w.length > 2 && !/^(shirt|shirts|men|mens)$/.test(w));
  const lists = results.map((list) => list.filter((p) => !exclude.has(p.id))
    // the store's own order, nudged towards titles that contain the search words
    .map((p) => [p, -p.rank + words.filter((w) => p.title.toLowerCase().includes(w)).length * 3])
    .sort((a, b) => b[1] - a[1]).map((x) => x[0]));
  const out = [], per = opts.perStore || 2, limit = opts.limit || 10;
  for (let round = 0; round < per && out.length < limit; round++)
    for (const l of lists) if (l[round] && out.length < limit) out.push(l[round]);
  return { products: out, timing };
}

async function products(env, b) {
  const q = b.query || {};
  const type = pickFrom(TYPES, q.type) || "Surprise me";
  const n = Math.max(1, Math.min(4, parseInt(b.kinds, 10) || 1));
  const kinds = kindsFor(type, 0, b.round || "drape", n, Math.max(0, parseInt(b.kindStart, 10) || 0));
  const per = Math.min(10, Math.max(3, Math.floor(40 / kinds.length))); // stay under the free plan's 50 subrequests per request
  const stores = storesFor(q, Math.min(per, STORES.length), (b.round || "") + ":" + (b.kindStart || 0));
  const out = [], timing = {};
  for (const r of await Promise.all(kinds.map((k) => searchStores(stores, kindQuery(k), { exclude: b.exclude, limit: b.limit || 10 }).then((x) => ({ k, ...x }))))) {
    for (const p of r.products) out.push({ ...p, why: cap(kindQuery(r.k)).replace(/^(\w)(.*)$/, (m, a, b) => a + b.toLowerCase()), kind: r.k, query: kindQuery(r.k) });
    Object.assign(timing, r.timing);
  }
  return { products: out, stores: stores.map((s) => s.name), timing };
}
const kindLabel = (k) => String(k).replace(/\s*\(.*?\)/g, "");

// A heart (or just the brief): Gemma writes 2-3 short searches, then those are searched.
const MORE_SYSTEM = `You help one man in Tel Aviv find a specific piece of menswear in real online stores (Rowing Blazers, Alex Mill, Todd Snyder, Drake's, Aimé Leon Dore, Taylor Stitch, Noah, Percival, Portuguese Flannel and similar). Write short searches for a store's search box. A store only finds products whose titles contain every word, so use 2 words each (3 at most), the plain words a product title would use, no brand names, e.g. "striped oxford", "madras shirt", "rugby shirt", "linen camp". Reply with JSON only: {"queries": ["...", "..."], "why": "up to 40 characters"}.`;
async function more(env, b) {
  const q = b.query || {};
  const p = b.product || null;
  const lines = [];
  lines.push("His brief: " + [q.type, (q.styles || []).join(", "), q.text ? '"' + String(q.text).slice(0, 300) + '"' : ""].filter(Boolean).join(" · "));
  if (p) lines.push("He just hearted: " + [p.title, p.brand, p.colour, p.fabric].filter(Boolean).join(", ") + ". Write 3 searches for close alternatives: the same kind of piece with one thing changed (colour, fabric, pattern, collar), and one search for the exact same kind.");
  else lines.push("Write 3 searches that capture his brief, each a different kind of " + String(q.type || "garment").toLowerCase() + ".");
  const liked = (b.liked || []).slice(-6), passed = (b.passed || []).slice(-8);
  if (liked.length) lines.push("He also hearted: " + liked.join("; "));
  if (passed.length) lines.push("He passed on: " + passed.join("; "));
  let queries = [], why = "", model = "";
  try {
    const out = await mainText(env, [{ role: "system", content: MORE_SYSTEM }, { role: "user", content: lines.join("\n") + "\nJSON only." }]);
    queries = (out && Array.isArray(out.queries) ? out.queries : []).map((x) => clip(String(x).toLowerCase().replace(/[^a-z0-9 '-]/g, " ").replace(/\s+/g, " "), 40)).filter(Boolean).slice(0, 3);
    why = clip(out && out.why, 50); model = "gemma";
  } catch (e) {
    if (e instanceof HttpError && e.status === 429) throw e;
  }
  // No AI (or it failed): search for the hearted piece's own kind and fabric.
  if (!queries.length) {
    queries = p ? [[p.fabric, p.query || "shirt"].filter(Boolean).join(" ").toLowerCase(), p.query || ""].filter(Boolean) : [kindQuery((KINDS[pickFrom(TYPES, q.type) || "Surprise me"] || ["shirt"])[0])];
    model = "none";
  }
  // Stay under 50 subrequests: up to 3 searches x 2 tries x 6 stores (+1 for the AI).
  const stores = storesFor(q, 6, b.round || "more");
  if (p && p.domain && STORE_BY_DOMAIN[p.domain] && !stores.includes(STORE_BY_DOMAIN[p.domain])) stores[stores.length - 1] = STORE_BY_DOMAIN[p.domain];
  const out = [], seen = new Set(b.exclude || []);
  if (p && p.id) seen.add(p.id);
  // A store finds only titles with every word, so a search that finds little is tried again with fewer words.
  const shorter = (x) => { const w = x.split(" "); return w.length > 2 ? w.slice(-2).join(" ") : w.length === 2 ? w[0] : ""; };
  const one = async (x) => {
    let r = await searchStores(stores, x, { exclude: [...seen], limit: 4, perStore: 1 });
    if (r.products.length < 2 && shorter(x)) { const y = shorter(x); const r2 = await searchStores(stores, y, { exclude: [...seen], limit: 4, perStore: 1 }); r = { products: r.products.concat(r2.products), timing: Object.assign({}, r.timing, Object.fromEntries(Object.entries(r2.timing).map(([k, v]) => [k + " (retry)", v]))), retried: y }; }
    return { x, ...r };
  };
  const found = {}, timing = {};
  for (const r of await Promise.all(queries.map(one))) {
    found[r.x] = r.products.length + (r.retried ? " (also tried: " + r.retried + ")" : "");
    for (const [k, v] of Object.entries(r.timing || {})) if (typeof v === "string") timing[k] = v;
    for (const prod of r.products) if (!seen.has(prod.id)) { seen.add(prod.id); out.push({ ...prod, why: p ? "More like: " + clip(p.title, 34) : clip(why || r.x, 40), query: r.x }); }
  }
  return { products: out, queries, found, model, stores: stores.map((s) => s.name), failed: timing };
}

/* ---------------- /keywords ---------------- */
// The app searches a catalog of real products on the phone (catalog/, rebuilt daily from the stores).
// The AI's only job is to read the brief, or a heart, as words that appear in product titles and tags.
const KEY_SYSTEM = `You help one man in Tel Aviv find a specific piece of menswear among real products from stores like Rowing Blazers, Alex Mill, Todd Snyder, Drake's, Aimé Leon Dore, Taylor Stitch, Noah, Percival, Portuguese Flannel, Universal Works, Oliver Spencer, Kith, Corridor and Outerknown. Turn what he says (and what he hearted or passed on) into single lowercase words or two-word phrases that appear in those stores' product titles and tags: kinds, fabrics, patterns, collars, colours (e.g. "oxford", "madras", "rugby", "seersucker", "button down", "camp collar", "stripe", "navy"). Reply with JSON only: {"keywords": [up to 10], "avoid": [up to 6], "stores": [up to 5 store names from the list that fit best], "why": "up to 40 characters, what you're going for"}.`;
async function keywords(env, b) {
  const q = b.query || {}, p = b.product || null;
  const lines = ["His brief: " + [q.type, (q.styles || []).join(", "), q.text ? '"' + String(q.text).slice(0, 300) + '"' : ""].filter(Boolean).join(" · ")];
  const notes = brandNotes(q.text);
  if (notes.length) lines.push("What the brands he named stand for: " + notes.join(" "));
  if (p) lines.push("He just hearted: " + [p.title, p.store, p.kind, p.colour, p.fabric, p.price && "$" + p.price].filter(Boolean).join(", ") + ". Give words for close alternatives to it.");
  const liked = (b.liked || []).slice(-8), passed = (b.passed || []).slice(-10);
  if (liked.length) lines.push("He hearted: " + liked.join("; "));
  if (passed.length) lines.push("He passed on: " + passed.join("; "));
  const words = (a, n) => (Array.isArray(a) ? a : []).map((x) => clip(String(x).toLowerCase().replace(/[^a-z0-9 '&-]/g, " ").replace(/\s+/g, " ").trim(), 30)).filter((x) => x.length > 2).slice(0, n);
  try {
    const out = await mainText(env, [{ role: "system", content: KEY_SYSTEM }, { role: "user", content: lines.join("\n") + "\nJSON only." }]);
    return { keywords: words(out && out.keywords, 10), avoid: words(out && out.avoid, 6), stores: (Array.isArray(out && out.stores) ? out.stores : []).map((x) => clip(x, 40)).slice(0, 5), why: clip(out && out.why, 50), model: "gemma" };
  } catch (e) {
    if (e instanceof HttpError && e.status === 429) throw e;
    return { keywords: [], avoid: [], stores: [], why: "", model: "none", error: clip(e.message, 120) };
  }
}

/* ---------------- /image ---------------- */

// Product photos, like a store's: the garment alone on an invisible mannequin. No person means
// no odd heads or hands, and the garment looks like something you can actually buy.
const SHOE_WORDS = /\b(sneakers?|trainers?|loafers?|boots?|sandals?|espadrilles?|derbys?|derbies|moccasins?|mules?|slides|runners|low-tops?|shoes?)\b/i;
const PERSON_BITS = /\b(worn|wearing|wears|framed|frame|face|faces|man|men|model|person|people|head|hands?|feet|body|torso|backdrop|background|studio|photo|catalogue|catalog)\b/i;

// Older ideas described a man wearing the piece; keep only the parts about the garment.
function cleanPrompt(p) {
  const parts = String(p || "").split(/[,.;]/).map((x) => x.trim()).filter(Boolean);
  const keep = parts.filter((x, ix) => ix === 0 || !PERSON_BITS.test(x));
  return keep.join(", ").replace(/\s*\b(worn|wearing)\b.*$/i, "").replace(/\s+by a man\b.*$/i, "").trim();
}
function productPrompt(p, type) {
  const g = cleanPrompt(p) || clip(p, 300);
  const shoes = type === "Shoes" || (!type && SHOE_WORDS.test(g) && !/\b(shirt|tee|jacket|trousers|shorts|sweater)\b/i.test(g));
  if (shoes) return `Professional e-commerce product photo of a pair of men's shoes: ${g}. Three-quarter side view, both shoes, centered, on a plain light grey background, soft even studio light, sharp material detail, true-to-life colours. No feet, no person, no text, no logos.`;
  const lower = type === "Trousers" || type === "Shorts";
  return `Professional e-commerce product photo of a men's garment: ${g}. Shown alone on an invisible ghost mannequin (hollow inside, no person, no head, no hands), front view, ${lower ? "full length from waistband to hem" : "whole garment in frame, collar to hem"}, centered, on a plain light grey background, soft even studio light, sharp fabric texture, true-to-life colours, realistic real-world garment construction. No text, no logos, no watermark.`;
}
const imageModelNow = () => "schnell for the first cards, klein after" + (imageTrouble.until > Date.now() ? " (" + imageTrouble.model + " failed: " + imageTrouble.error + ")" : "");

async function runKlein(env, prompt) {
  const form = new FormData();
  form.append("prompt", prompt);
  form.append("width", String(IMG_W));
  form.append("height", String(IMG_H));
  // FormData has no body or boundary of its own: a Response serializes it and sets the Content-Type.
  const r = new Response(form);
  return runAI(env, "@cf/black-forest-labs/flux-2-klein-4b", { multipart: { body: r.body, contentType: r.headers.get("content-type") } });
}
async function runSchnell(env, prompt) {
  try {
    return await runAI(env, "@cf/black-forest-labs/flux-1-schnell", { prompt, steps: 4 });
  } catch (e) {
    if (!(e instanceof HttpError) || e.status === 429 || !/propert|5006|schema|invalid/i.test(e.message)) throw e;
    return runAI(env, "@cf/black-forest-labs/flux-1-schnell", { prompt });
  }
}

async function image(env, prompt, type, origin, fast) {
  prompt = clip(prompt, 600);
  if (!prompt) throw new HttpError(400, "Missing prompt");
  const full = productPrompt(prompt, pickFrom(TYPES, type));
  const order = fast
    ? [["flux-1-schnell", () => runSchnell(env, full), +env.IMAGE_LIMIT_MS || 15000], ["flux-2-klein-4b", () => runKlein(env, full), 30000]]
    : [["flux-2-klein-4b", () => runKlein(env, full), +env.IMAGE_LIMIT_MS || 30000], ["flux-1-schnell", () => runSchnell(env, full), 15000]];
  if (imageTrouble.until > Date.now() && imageTrouble.model === order[0][0]) order.reverse();
  let bytes = null, used = "", last = null;
  for (const [name, run, ms] of order) {
    try { bytes = await imageBytes(await timeLimit(run(), ms, name)); used = name; break; }
    catch (e) {
      if (e instanceof HttpError && e.status === 429) throw e;
      last = e;
      // Slow once: just use the other model this time. A real failure: skip this model for 10 minutes.
      if (!(e instanceof HttpError && e.status === 503)) imageTrouble = { until: Date.now() + 600 * 1000, model: name, error: String((e && e.message) || e).slice(0, 200) };
    }
  }
  if (!bytes) throw last;
  const png = bytes[0] === 0x89 && bytes[1] === 0x50;
  const headers = { "Content-Type": png ? "image/png" : "image/jpeg", "Cache-Control": "public, max-age=31536000, immutable", "X-Drape-Image-Model": used, ...cors(origin) };
  return new Response(bytes, { headers });
}

// Models have returned a base64 string, raw bytes or a stream; accept all of them.
async function imageBytes(out) {
  if (out instanceof ReadableStream) return new Uint8Array(await new Response(out).arrayBuffer());
  if (out instanceof ArrayBuffer) return new Uint8Array(out);
  if (ArrayBuffer.isView(out)) return new Uint8Array(out.buffer, out.byteOffset, out.byteLength);
  let b64 = out && (out.image || out.result || (typeof out === "string" ? out : ""));
  if (b64 && typeof b64 === "object" && b64.image) b64 = b64.image;
  if (typeof b64 !== "string" || !b64) throw new HttpError(502, "The image model returned nothing usable (" + Object.keys(out || {}).join(",") + ")");
  b64 = b64.replace(/^data:image\/\w+;base64,/, "");
  if (typeof Uint8Array.fromBase64 === "function") { const u = Uint8Array.fromBase64(b64); if (u.length < 100) throw new HttpError(502, "The image model returned an empty image"); return u; }
  const bin = atob(b64);
  if (bin.length < 100) throw new HttpError(502, "The image model returned an empty image");
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  return bytes;
}

/* ---------------- /diag ---------------- */
// One tiny call per model (a few tokens, one small picture: almost free), each with Cloudflare's exact
// answer, so a report shows what's really wrong instead of a guess.
/* ---------------- /tryon and /stylist: your photos ---------------- */
// A photo from the app: base64 JPEG, already made smaller than 512x512 on the phone (the model's limit for
// reference images), under 300 KB.
function photoBytes(b64, what) {
  const s = String(b64 || "").replace(/^data:image\/[\w+.-]+;base64,/, "");
  if (s.length < 200) throw new HttpError(400, "Missing " + what);
  if (s.length > 400000) throw new HttpError(413, what + " is too big (make it smaller than 512 px)");
  if (typeof Uint8Array.fromBase64 === "function") { try { return Uint8Array.fromBase64(s); } catch (e) { throw new HttpError(400, what + " isn't a valid image"); } }
  let bin;
  try { bin = atob(s); } catch (e) { throw new HttpError(400, what + " isn't a valid image"); }
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
}
// Store photos come from Shopify's image server; it can hand them over already fitted inside 500x500.
const PIECE_HOSTS = /(^|\.)(cdn\.shopify\.com|shopifycdn\.net)$/i;
async function piecePhoto(u) {
  let url;
  try { url = new URL(String(u || "")); } catch (e) { throw new HttpError(400, "Missing the piece's photo"); }
  if (url.protocol !== "https:" || !PIECE_HOSTS.test(url.hostname)) throw new HttpError(400, "The piece's photo must come from the store's image server");
  url.searchParams.set("width", "500"); url.searchParams.set("height", "500"); url.searchParams.delete("crop");
  const r = await fetch(url.toString(), { headers: { Accept: "image/jpeg,image/png;q=0.9,*/*;q=0.5" } });
  if (!r.ok) throw new HttpError(502, "The store's photo didn't load (" + r.status + ")");
  const blob = await r.blob();
  if (blob.size < 500 || blob.size > 2e6) throw new HttpError(502, "The store's photo isn't usable");
  return { blob, type: (r.headers.get("content-type") || "image/jpeg").split(";")[0] };
}
const SLOT = { Shirts: "shirt or top", "T-shirts": "top", Polos: "top", Knitwear: "top or sweater", Sweatshirts: "top", Overshirts: "top layer", Jackets: "top layer, worn over his clothes", Coats: "top layer, worn over his clothes", Blazers: "jacket, worn over his shirt", Suits: "jacket and trousers", Trousers: "trousers", Jeans: "trousers", Shorts: "trousers, as shorts", Swimwear: "trousers, as swim shorts (bare chest is fine)", Shoes: "shoes", Accessories: "accessory" };
// Kept far inside the free plan's CPU time per request (10 ms, and a cold worker runs plain JavaScript slowly):
// no byte-by-byte work at all. The photo arrives as a file, the store's photos stay blobs, and the picture goes
// back as the model gave it (base64 in JSON); the phone turns it into an image.
async function tryon(env, b, origin) {
  let you;
  if (b.photoFile && typeof b.photoFile === "object" && "size" in b.photoFile) {
    if (b.photoFile.size < 1000) throw new HttpError(400, "Missing your photo");
    if (b.photoFile.size > 300000) throw new HttpError(413, "Your photo is too big (make it smaller than 512 px)");
    you = b.photoFile;
  } else you = new Blob([photoBytes(b.photo, "your photo")], { type: "image/jpeg" });
  // Up to two of the store's photos (the first is sometimes a close-up of the collar or the fabric).
  const pieces = [];
  if (b.garmentFiles && b.garmentFiles.length) {
    // photos of a piece from your closet, made smaller on the phone
    for (const f of b.garmentFiles) pieces.push({ blob: f, type: f.type || "image/jpeg" });
  } else {
    const urls = (Array.isArray(b.garments) && b.garments.length ? b.garments : [b.garment]).slice(0, 2);
    for (const u of urls) { try { pieces.push(await piecePhoto(u)); } catch (e) { if (!pieces.length && u === urls[urls.length - 1]) throw e; } }
  }
  if (!pieces.length) throw new HttpError(400, "Missing the piece's photo");
  const t0s = String(b.title || "").toLowerCase();
  const sleeves = /short[- ]sleeve|\bs\/s\b/.test(t0s) ? "It has short sleeves." : /long[- ]sleeve|\bl\/s\b/.test(t0s) || ["Shirts", "Knitwear", "Sweatshirts", "Overshirts", "Jackets", "Coats", "Blazers", "Suits"].includes(b.type) ? "It has long sleeves." : "";
  const type = Object.keys(SLOT).includes(b.type) ? b.type : "Shirts";
  const what = clip([b.colour, b.kind && b.kind !== type ? b.kind : "", b.title].filter(Boolean).join(" · "), 160);
  const dim = (x, d) => Math.max(384, Math.min(768, Math.round((+x || d) / 16) * 16));
  const w = dim(b.w, 512), h = dim(b.h, 768);
  const fit = clip(b.fit, 120);
  const refs = pieces.length > 1 ? "Images 1 and 2 are store photos of one piece of men's clothing" : "Image 1 is a store photo of a piece of men's clothing";
  const prompt = `Image 0 is a photo of a man. ${refs} (${type}${what ? ": " + what : ""}). ${sleeves} ` +
    `Make a realistic photo of the same man from image 0, with exactly the same face, hair, skin tone, body shape, height and proportions, the same pose, the same background and light, ` +
    `now wearing the ${type === "Suits" ? "suit" : "piece"} from ${pieces.length > 1 ? "images 1 and 2" : "image 1"} as his ${SLOT[type]}. Copy the piece exactly as the store shows it: its colour, fabric and texture, pattern and stripe width, collar, sleeves (long sleeves stay long, short stay short), buttons, pockets, length and cut. ` +
    `Add nothing the store's photos don't show: no extra pockets, flaps, epaulettes or trims. ` +
    `It sits on his body naturally${fit ? ", " + fit : ""}. Keep the rest of his clothes as they are. Take only the piece from the store's photos: not their model, not their background. ` +
    `Photorealistic, sharp, his whole figure in frame. No text, no watermark.`;
  const form = new FormData();
  form.append("prompt", prompt);
  form.append("input_image_0", you, "you.jpg");
  pieces.forEach((pc, k) => form.append("input_image_" + (k + 1), pc.blob, "piece" + (k + 1) + "." + (/png/.test(pc.type) ? "png" : "jpg")));
  form.append("width", String(w)); form.append("height", String(h));
  const r = new Response(form);
  const t0 = Date.now();
  const out = await timeLimit(runAI(env, IMAGE_BACKUP, { multipart: { body: r.body, contentType: r.headers.get("content-type") } }), +env.TRYON_LIMIT_MS || 50000, "FLUX.2 klein");
  return imageOut(out, Date.now() - t0, origin);
}
// 1.16: the night run. One call makes one waiting piece's studio photo (so each stays inside the free plan's CPU time) and
// checks it; the phone picks it up the next time the app opens, puts its colour right and shows it. A bad drawing isn't
// kept: the piece is tried again another night, three times in all. At most NIGHT_MAX drawings a night: about 1,500 of
// the 10,000 free neurons each, so some of the day's share is left for the day.
const NIGHT_MAX = 4, NIGHT_TRIES = 3;
// show: the live test gets a refused drawing back too, to see what was wrong with it.
async function nightRun(env, who, skip, show) {
  const day = new Date().toISOString().slice(0, 10), lk = "nl:" + who;
  let log = JSON.parse((await env.DRAPE.get(lk)) || "{}");
  if (log.day !== day) log = { day, drawn: 0, made: 0 };
  const note = (x) => env.DRAPE.put(lk, JSON.stringify(Object.assign(log, { at: Date.now(), out: false }, x || {})));
  const all = (await env.DRAPE.list({ prefix: "nj:" + who + ":" })).keys.filter((k) => k.metadata && (k.metadata.tries || 0) < NIGHT_TRIES);
  const todo = all.filter((k) => !skip.includes(k.metadata.id)).sort((a, b) => a.metadata.p - b.metadata.p || (a.metadata.tries || 0) - (b.metadata.tries || 0) || a.metadata.at - b.metadata.at);
  const say = (did, x) => ({ did, waiting: all.length, drawn: log.drawn, made: log.made, ...(x || {}) });
  if (!todo.length) { await note(); return say("nothing"); }
  if (log.drawn >= (+env.NIGHT_MAX || NIGHT_MAX)) return say("enough");
  const key = todo[0].name, m = todo[0].metadata, buf = await env.DRAPE.get(key, { type: "arrayBuffer" });
  if (!buf) return say("gone", { id: m.id });
  const fd = await new Response(buf, { headers: { "Content-Type": m.ct } }).formData(), b = {};
  for (const k of ["type", "kind", "title", "colour", "fabric", "pattern", "details", "look_colour", "look_hex", "look_fabric", "note", "told"]) b[k] = fd.get(k) || "";
  b.photoFiles = fd.getAll("photo_files").filter((f) => f && typeof f === "object" && f.size > 500).slice(0, 2);
  const sw = fd.get("swatch_file"), small = fd.getAll("small").map(String).slice(0, 2); b.swatch = sw && typeof sw === "object" && sw.size > 500 ? sw : null;
  // 1.17: his words on the photo it has: two nights that photo is corrected, the third a new one is drawn
  const bf = fd.get("base_file"); b.base = bf && typeof bf === "object" && bf.size > 500 && (m.tries || 0) < 2 ? bf : null;
  b.real = fd.getAll("real_files").filter((f) => f && typeof f === "object" && f.size > 500).slice(0, 2);
  let look = null, solid = fd.get("solid") === "1";
  // Not made: kept for another night, and after three the phone is told why.
  const fail = async (err) => {
    const n = { ...m, tries: (m.tries || 0) + 1, err: clip(err, 160) };
    if (n.tries >= NIGHT_TRIES) { await env.DRAPE.put(key.replace(/^nj:/, "no:"), "{}", { metadata: { id: m.id, sig: m.sig, ok: false, err: n.err }, expirationTtl: 30 * 86400 }); await env.DRAPE.delete(key); }
    else await env.DRAPE.put(key, buf, { metadata: n, expirationTtl: 60 * 86400 });
    await note(); return say("refused", { id: m.id, why: n.err });
  };
  try {
    if (!b.look_colour && small.length) try { look = await pieceLook(env, { ...b, photos: small }); b.look_colour = look.colour; b.look_hex = look.hex; b.look_fabric = look.fabric; solid = look.solid; } catch (e) { if (e.status === 429) throw e; }
    let r;
    try { r = await studio(env, b, null); }
    catch (e) {
      // the model's filter sometimes refuses a brand's name or a second photo: once more without them
      if (!/3030|flagged/i.test(e.message)) throw e;
      try { r = await studio(env, { ...b, title: "", details: "", photoFiles: b.photoFiles.slice(0, 1) }, null); } catch (e2) { if (/3030|flagged/i.test(e2.message)) return await fail("The image model refused this photo"); throw e2; }
    }
    const j = /json/.test(r.headers.get("Content-Type") || "") ? await r.json() : null;
    if (!j || !j.image) throw new HttpError(502, "The image model returned nothing usable");
    log.drawn++; await note();
    const c = small.length ? await studioCheck(env, { made: "data:" + j.type + ";base64," + j.image, photo: small[0], type: b.type, kind: b.kind, title: b.title, colour: b.colour, look: [b.look_colour, b.look_fabric].filter(Boolean).join("; "), recolour: solid, note: b.note, told: b.told }, 4e6) : { ok: true };
    if (!c.ok) { const said = await fail("It didn't look right" + (c.problems && c.problems.length ? ": " + c.problems.slice(0, 2).join(", ") : "")); return show ? { ...said, image: j.image, type: j.type } : said; }
    await env.DRAPE.put(key.replace(/^nj:/, "no:"), JSON.stringify({ image: j.image, type: j.type, look }), { metadata: { id: m.id, sig: m.sig, ok: true, at: Date.now() }, expirationTtl: 30 * 86400 });
    await env.DRAPE.delete(key);
    log.made++; await note();
    return say("made", { id: m.id });
  } catch (e) {
    if (e.status === 429) { await note({ out: true }); return say("out"); }
    return say("error", { id: m.id, why: clip(String(e.message || e), 160) });
  }
}
// The picture back as the model gave it: base64 in JSON (the phone turns it into an image), or the bytes as they are.
function imageOut(out, ms, origin, model) {
  model = model || "flux-2-klein-4b";
  const head = { "Cache-Control": "no-store", "X-Drape-Image-Model": model, "X-Drape-Ms": String(ms), "Access-Control-Expose-Headers": "X-Drape-Image-Model, X-Drape-Ms", ...cors(origin) };
  let b64 = out && (out.image || out.result);
  if (b64 && typeof b64 === "object" && b64.image) b64 = b64.image;
  if (typeof b64 === "string" && b64.length > 100) {
    b64 = b64.replace(/^data:image\/\w+;base64,/, "");
    return new Response(JSON.stringify({ image: b64, type: b64.startsWith("iVBOR") ? "image/png" : "image/jpeg", model, ms }), { headers: { "Content-Type": "application/json", ...head } });
  }
  // Bytes already (a stream or a buffer): pass them on as they are.
  if (out instanceof ReadableStream || out instanceof ArrayBuffer || ArrayBuffer.isView(out)) return new Response(out, { headers: { "Content-Type": "image/jpeg", ...head } });
  throw new HttpError(502, "The image model returned nothing usable (" + Object.keys(out || {}).join(",") + ")");
}

// A shop's photo of a piece from your closet, drawn from your own photos of it (worn, hung, folded, cut off):
// the piece alone, on the closet's warm light grey, the way a store shows it.
const STUDIO_SHAPE = { Shirts: "top", "T-shirts": "top", Polos: "top", Knitwear: "top", Sweatshirts: "top", Overshirts: "top", Jackets: "top", Coats: "top", Blazers: "top", Suits: "top", Trousers: "bottom", Jeans: "bottom", Shorts: "bottom", Shoes: "shoes" };
const STUDIO_POSE = {
  top: "shown on an invisible ghost mannequin (no person, no mannequin visible), front view, collar and sleeves in their natural shape, buttoned the way the photos show",
  bottom: "laid perfectly flat, front view, full length, the legs straight and side by side",
  // 1.30 / 1.14: one shoe from the side, the way shops show it: a pair often came out as three shoes
  shoes: "exactly one single shoe of the pair (not two, not three), in full side profile, the toe pointing left, standing level",
  flat: "laid flat, front view",
};
// 1.17: what the owner says is wrong in the photo it has, in any language, put for the image model: it follows what is there
// ("a flat sole") better than what isn't ("no heel").
const FIX_SYSTEM = `A man looked at an AI-made studio photo of a piece of his own clothing and said, in any language, how it differs from the real piece. Put his words for an image-editing model, in English.
- "fix": what he says now, as one or two short, concrete instructions: the part to remove or change, and in positive words what is there instead (for "it added a heel, there isn't one": "Remove the raised heel. The sole is flat, one even thickness from toe to back."). Only what he said: invent nothing.
- "known": what he said earlier, as short facts about the real piece ("" if nothing).
Answer in JSON only: {"fix": "", "known": ""}`;
async function fixRead(env, b) {
  const now = clip(b.note, 300), old = clip(b.told, 600);
  if (!now && !old) return { fix: "", known: "" };
  const messages = [{ role: "system", content: FIX_SYSTEM }, { role: "user", content: [{ type: "text", text: `The piece: ${clip([b.kind, b.title, b.type].filter(Boolean).join(" · "), 160) || "a piece of clothing"}.\nHe says now: ${now || "(nothing)"}\nHe said earlier: ${old || "(nothing)"}\nJSON only.` }] }];
  try {
    const o = parseJSON(textOf(await timeLimit(runAI(env, TEXT_MODEL, { messages, max_completion_tokens: 250, temperature: 0, response_format: { type: "json_object" }, chat_template_kwargs: { enable_thinking: false } }), 12000, "Reading what to fix")));
    if (o && (!now || o.fix)) return { fix: now ? clip(String(o.fix), 400) : "", known: old ? clip(String(o.known || ""), 400) || old : "" };
  } catch (e) { if (e instanceof HttpError && e.status === 429) throw e; }
  return { fix: now, known: old };   // his own words, as they are
}
async function studio(env, b, origin) {
  let files = (b.photoFiles || []).slice(0, 2);
  if (!files.length) throw new HttpError(400, "Missing a photo of the piece");
  const type = clip(b.type, 30), shape = STUDIO_SHAPE[type] || "flat";
  // 1.15: its colour and fabric as read from the owner's photo (/piece-look), plus a close-up of the cloth itself
  const seen = clip(b.look_colour, 90), hex = /^#[0-9a-f]{6}$/i.test(b.look_hex || "") ? b.look_hex : "", cloth = clip(b.look_fabric, 200), swatch = b.swatch || null;
  const what = clip([seen || b.colour, b.kind && b.kind.toLowerCase() !== type.toLowerCase() ? b.kind : "", b.title].filter(Boolean).join(" · "), 200);
  const more = clip([b.fabric, b.pattern && b.pattern !== "solid" ? b.pattern : "", b.details].filter(Boolean).join("; "), 260);
  const { fix, known } = await fixRead(env, b), base = fix && b.base ? b.base : null, facts = [base ? "" : fix, known].filter(Boolean).join(" ");
  // 1.17.1: for a correction his photos go without the plain margin: its frame showed faintly in the corrected photo (seen live)
  if (base && (b.real || []).length) files = b.real.slice(0, files.length);
  // 1.17: his photo is good but for one thing: that photo is edited, not drawn anew, so the rest stays
  const edit = base && `Image 0 is a studio photo of ${shape === "shoes" ? "a shoe" : "a piece of men's clothing"}${what ? " (" + what + ")" : ""}. It is right except for this. Edit image 0: ${fix} ` +
    `Change only that. Everything else in image 0 stays exactly as it is: the same piece, shape, angle, size and place in the frame, colour, fabric, pattern, logo, stitching, light, shadow, and the background one plain even tone from edge to edge, with no frame or box in it. ` +
    `${files.length > 1 ? "Images 1 and 2 are real photos" : "Image 1 is a real photo"} of the piece: look there only for how that part really is, and take nothing else from it (not its background, framing or light, and no person). ` +
    (known ? `Also true of the real piece: ${known} ` : "") +
    `The whole piece stays in frame with an empty margin on all sides. No person, no hands, no mannequin, no props, no text, no watermark.`;
  const prompt = edit || `${files.length > 1 ? "Images 0 and 1 are photos" : "Image 0 is a photo"} of one piece of men's clothing (${(type || "a piece").toLowerCase()}${what ? ": " + what : ""}${more ? "; " + more : ""}). ` +
    `In the photos it may be worn by a person, hung, folded, wrinkled, badly lit or partly cut off. Each photo is set on a plain light margin: where the photo's edge cuts the piece, the piece goes on into that margin, so draw it to its real ends (both cuffs, the full hem) and never draw the photo's own straight edge. ` +
    `Make a professional e-commerce studio photo of ${shape === "shoes" ? "one shoe of this exact pair" : "this exact piece"} alone, ${STUDIO_POSE[shape]}, the whole piece in frame and centred, small enough to leave a wide empty margin on all four sides${shape === "bottom" ? ", from the waistband down to both hems" : ""}. ` +
    (swatch ? `Image ${files.length} is a close-up of its cloth, cropped from the same photo: use it only to copy the colour and the weave, never as an object in the picture, and ignore its creases, blur and any wavy moiré lines from the camera. ` : "") +
    `COLOUR comes first: ${seen ? `the piece is ${seen}${hex ? ` (about ${hex})` : ""}. Paint exactly this shade` : "paint exactly the shade in the photos"}, not lighter, whiter, darker, cleaner, warmer or more saturated, and don't let the background or the studio light tint it. ` +
    `FABRIC next: ${cloth ? cloth + ". Show" : "show"} the same material as in the photos, with its real weave or knit, weight, drape and sheen visible at true scale; never a smoother, shinier or plainer cloth. ` +
    `Keep everything else as in the photos too: pattern, collar, buttons, pockets, seams, wash and fading, logo (same place, size and colour) and proportions. Complete any hidden or cut-off part naturally and add nothing that isn't there. ` +
    (facts ? `The owner says about the real piece, and it must be so in the photo: ${facts} ` : "") +
    `Soft even studio light, a seamless very light warm-grey background (almost white, the same flat tone edge to edge), a soft natural shadow, crisp and sharp. No person, no face, no skin, no hands, no mannequin or neck form, no hanger, no props, no text, no watermark.`;
  const form = new FormData();
  form.append("prompt", prompt);
  (base ? [base, ...files] : files).forEach((f, k) => form.append("input_image_" + k, f, "piece" + k + ".jpg"));
  if (swatch && !base) form.append("input_image_" + files.length, swatch, "cloth.jpg");
  // 1.12: the 9B model (sharper, truer to the piece; about 1,500 of the 10,000 free neurons a day, so a few a day).
  // Billed for the first megapixel whatever the size, so it's drawn at just under one.
  form.append("width", "864"); form.append("height", "1152");
  const r = new Response(form);
  const t0 = Date.now();
  const out = await timeLimit(runAI(env, STUDIO_MODEL, { multipart: { body: r.body, contentType: r.headers.get("content-type") } }), +env.STUDIO_LIMIT_MS || 55000, "FLUX.2 klein 9B");
  return imageOut(out, Date.now() - t0, origin, "flux-2-klein-9b");
}
const STUDIO_MODEL = "@cf/black-forest-labs/flux-2-klein-9b";

// 1.14: the piece itself, cut out of the owner's photo (nothing drawn): a transparent WebP, at most 900 px. Not stored.
async function cutout(env, f, origin) {
  if (!env.IMAGES) throw new HttpError(503, "Cut-outs need the worker's Images binding; it isn't set up yet");
  if (!f || typeof f !== "object" || !(f.size > 500)) throw new HttpError(400, "Missing a photo of the piece");
  if (f.size > 2e6) throw new HttpError(413, "That photo is too big");
  const t0 = Date.now();
  let r;
  try {
    r = (await timeLimit(env.IMAGES.input(f.stream()).transform({ width: 900, height: 900, fit: "scale-down", segment: "foreground" }).output({ format: "image/webp", quality: 88 }), 35000, "Cloudflare Images")).response();
  } catch (e) {
    if (e instanceof HttpError) throw e;
    const m = String((e && e.message) || e).slice(0, 160);
    throw new HttpError(/9422|limit|quota/i.test(m) ? 503 : 502, "The photo couldn't be cut out (Cloudflare Images: " + m + ")");
  }
  return new Response(r.body, { headers: { "Content-Type": "image/webp", "Cache-Control": "no-store", "X-Drape-Ms": String(Date.now() - t0), ...cors(origin) } });
}

// 1.12: a studio photo is checked before the app shows it. Image 0 is the made photo, image 1 the owner's own photo of the piece.
const CHECK_SYSTEM = `You check AI-made e-commerce photos of one piece of men's clothing before a shop shows them. Be strict: a customer must see exactly one piece, whole and true to the real one.
Image 0 is the AI-made studio photo. Image 1 is a real photo of the piece (it may be worn, folded, badly lit, taken from close up and cut off by its own edges: that is fine, judge only image 0).
The photo FAILS if any of these is true:
- more than one piece, or a duplicated piece (for shoes: one single shoe or one pair is right; three or more shoes fails);
- in image 0 (never mind image 1) the piece is cut off by the edge of the frame (a sleeve, a leg, a hem, a toe or a heel missing);
- a person, face, skin, hand, leg or a mannequin is visible;
- it is a different kind of piece or a different pattern from image 1;
- side by side it is a different colour or shade from the real one, once the light in image 1 is allowed for (a grey piece drawn white, a faded navy drawn dark navy, beige drawn yellow);
- its cloth is a different material: smooth where the real one is ribbed, knitted, brushed, corduroy, linen or denim, or the other way round;
- deformed or garbled parts: melted shapes, extra or missing sleeves, legs, laces, soles, broken logos or text, impossible seams;
- text, watermark, props or a busy background.
First count and look: how many separate pieces or shoes are in image 0, one by one from left to right, and whether every end of the piece (both hems, both cuffs, toe and heel) is inside the frame.
Answer in JSON only: {"count": how many separate garments (for shoes: single shoes) are in image 0, "cut_off": true|false, "ok": true|false, "problems": ["short phrases, empty when ok"]}`;
// 1.14: a cut-out of the owner's own photo: it's the real piece, so only what's in the picture matters.
const CUT_SYSTEM = `Image 0 is one piece of men's clothing cut out of a real photo (image 1), on white. It will stand for the piece in a closet app. Wrinkles, folds, a tilt and uneven light are all fine.
It FAILS if any of these is true:
- a person, face, skin, hand, arm, leg or foot is visible, or the piece is being worn;
- it doesn't show the whole piece from the front or back: a close-up of a label, a collar or the fabric, or a large part (a sleeve, a leg, half the body) missing;
- something that isn't the piece is clearly visible: furniture, a chair, a hanger, bedding, another garment;
- it can't be recognised as the piece described.
Answer in JSON only: {"count": how many separate garments (for shoes: single shoes) are in image 0, "cut_off": true if a large part of the piece is missing, "ok": true|false, "problems": ["short phrases, empty when ok"]}`;
// The model's own count and "cut off" decide too, whatever it says in "ok" (it passed a photo of three shoes).
function checkFails(out, type) {
  const n = +out.count, no = [];
  if (n && type === "Shoes" && n > 2) no.push(n + " shoes instead of a pair");
  if (n && type !== "Shoes" && type !== "Suits" && n > 1) no.push("more than one piece");
  if (out.cut_off === true || out.cut_off === "true") no.push("the piece is cut off");
  return no;
}
// 1.14.1: a pair of shoes is a right photo, but the model calls two shoes "more than one piece": that alone doesn't refuse them.
function checkVerdict(out, type) {
  const no = checkFails(out, type), said = (Array.isArray(out.problems) ? out.problems : []).map((x) => clip(String(x), 80)).filter(Boolean), n = +out.count;
  const pair = type === "Shoes" && (n === 1 || n === 2), left = pair ? said.filter((x) => !/^\W*(more than one (piece|shoe|item|garment)|two (separate )?(shoes|pieces)|(a )?duplicated? (piece|shoe))\W*$/i.test(x)) : said;
  const ok = out.ok === true || out.ok === "true" || (pair && said.length > 0 && !left.length);
  return { ok: ok && !no.length, problems: no.concat(left).slice(0, 5) };
}
// 1.15: what the drawing must match, read from the owner's own photos: the true colour, the cloth, and where in the photo
// the phone can measure it (a flat, evenly lit patch of the cloth).
const LOOK_SYSTEM = `You are a textile colour expert. You get one or two real photos of ONE piece of men's clothing (it may be worn, folded or badly lit). Describe the cloth so that a photographer can match it exactly.
- "photo": the number (0 or 1) of the photo that shows the cloth's colour best.
- "box": in that photo, the largest patch that is ONLY the main cloth of the piece described: flat, evenly lit, not in deep shadow, not blown out, no logo, seam, button, skin, other garment or background. As [y1, x1, y2, x2], each 0 to 1000.
- "hex": the cloth's true colour as #rrggbb, the way it looks in neutral daylight: allow for a yellow lamp or a shadow, but never drift to a cleaner or more typical colour.
- "colour": that colour in 3 to 10 precise words: lightness, hue, undertone, any fading, wash or melange (e.g. "light cool grey with a faint green tint", "faded greyish navy"). Not just "grey" or "blue".
- "fabric": the cloth in 5 to 20 words as seen: material, weave or knit, weight, surface, sheen (e.g. "thin smooth cotton jersey, matte, fine vertical knit lines").
- "solid": true if the piece is one single colour apart from a small logo or trims; false for checks, stripes, prints, colour blocks, tweed or a strong denim wash.
Answer in JSON only: {"photo": 0, "box": [0,0,0,0], "hex": "#000000", "colour": "", "fabric": "", "solid": true}`;
async function pieceLook(env, b) {
  const photos = (Array.isArray(b.photos) ? b.photos : []).slice(0, 2).map((x, k) => photoUrl(x, "Photo " + (k + 1)));
  if (!photos.length) throw new HttpError(400, "Missing a photo of the piece");
  const what = clip([b.title, b.type, b.kind, b.colour, b.fabric].filter(Boolean).join(" · "), 240);
  const messages = [{ role: "system", content: LOOK_SYSTEM }, { role: "user", content: [{ type: "text", text: `The piece: ${what || "the main garment"}. JSON only.` }].concat(photos.map((u) => ({ type: "image_url", image_url: { url: u } }))) }];
  const tries = [
    [TEXT_MODEL, { messages, max_completion_tokens: 300, temperature: 0, response_format: { type: "json_object" }, chat_template_kwargs: { enable_thinking: false } }],
    [VISION_BACKUP, { messages, max_tokens: 300, temperature: 0 }],
  ];
  let last = null;
  const t0 = Date.now();
  for (const [model, input] of tries) {
    try {
      const o = parseJSON(textOf(await timeLimit(runAI(env, model, input), 22000, model.split("/").pop())));
      if (o && /^#[0-9a-f]{6}$/i.test(o.hex || "") && o.colour) {
        const box = (Array.isArray(o.box) ? o.box : []).map(Number), good = box.length === 4 && box.every((v) => v >= 0 && v <= 1000) && box[2] - box[0] > 25 && box[3] - box[1] > 25;
        return { photo: +o.photo === 1 && photos.length > 1 ? 1 : 0, box: good ? box : null, hex: o.hex.toLowerCase(), colour: clip(String(o.colour), 90), fabric: clip(String(o.fabric || ""), 200), solid: o.solid === true || o.solid === "true", model: model.split("/").pop(), ms: Date.now() - t0 };
      }
    } catch (e) { if (e instanceof HttpError && e.status === 429) throw e; last = e; }
  }
  throw last || new HttpError(502, "The model couldn't read the piece's colour");
}
async function studioCheck(env, b, max) {
  const made = photoUrl(b.made, "The studio photo", max), real = photoUrl(b.photo, "The photo of the piece");
  const what = clip([b.look || b.colour, b.kind, b.title, b.type].filter(Boolean).join(" · "), 330), said = b.cut ? "" : clip([b.told, b.note].filter(Boolean).join("; "), 700).replace(/"/g, "'");
  const messages = [{ role: "system", content: b.cut ? CUT_SYSTEM : CHECK_SYSTEM }, { role: "user", content: [{ type: "text", text: `The piece: ${what || "one piece of clothing"}.${b.recolour ? " Its exact shade is corrected after this check: don't fail it for a lighter, darker or slightly different shade." : ""}${said ? ` The owner said this about an earlier made photo: "${said}". If image 0 still has what he says is wrong, it fails, with the problem "what you asked to change is still there".` : ""} JSON only.` }, { type: "text", text: "Image 0:" }, { type: "image_url", image_url: { url: made } }, { type: "text", text: "Image 1:" }, { type: "image_url", image_url: { url: real } }] }];
  const tries = [
    [TEXT_MODEL, { messages, max_completion_tokens: 300, temperature: 0, response_format: { type: "json_object" }, chat_template_kwargs: { enable_thinking: false } }],
    [TEXT_MODEL, { messages, max_completion_tokens: 300, temperature: 0 }],
    [VISION_BACKUP, { messages, max_tokens: 300, temperature: 0 }],
  ];
  let last = null;
  const t0 = Date.now();
  for (const [model, input] of tries) {
    const left = 45000 - (Date.now() - t0);
    if (left < 6000) break;
    try {
      const out = parseJSON(textOf(await timeLimit(runAI(env, model, input), Math.min(left, 25000), model.split("/").pop())));
      if (out && (typeof out.ok === "boolean" || out.ok === "true" || out.ok === "false")) {
        let { ok, problems } = checkVerdict(out, clip(b.type, 30));
        // 1.16.2: a whole tee was refused as cut off because the owner's own photo was (seen live): when that's all
        // that's wrong, the made photo is looked at once more, alone.
        if (!ok && !b.cut && problems.length && problems.every((x) => CUT_OFF.test(x)) && (await isWhole(env, made).catch((e) => { if (e.status === 429) throw e; return false; }))) { ok = true; problems = []; }
        return { ok, count: +out.count || null, problems, model: model.split("/").pop(), ms: Date.now() - t0 };
      }
    } catch (e) { if (e instanceof HttpError && e.status === 429) throw e; last = e; }
  }
  throw last || new HttpError(502, "The model couldn't check the photo");
}

const CUT_OFF = /cut[ -]?off|cropped|edge of the|out of (the )?frame/i;
async function isWhole(env, made) {
  const messages = [{ role: "user", content: [{ type: "text", text: `Look only at the framing of this photo of one piece of men's clothing. For each side, does the piece itself (not its shadow) touch or run past the edge of the photo, or is there empty background between them? JSON only: {"top": "touches" or "empty", "bottom": "...", "left": "...", "right": "...", "whole": true if every end of the piece (hems, cuffs, toes) can be seen} ` }, { type: "image_url", image_url: { url: made } }] }];
  const out = parseJSON(textOf(await timeLimit(runAI(env, TEXT_MODEL, { messages, max_completion_tokens: 150, temperature: 0, chat_template_kwargs: { enable_thinking: false } }), 20000, "The framing check")));
  return !!out && (out.whole === true || out.whole === "true") && ["top", "bottom", "left", "right"].every((k) => /empty/i.test(String(out[k])));
}

const VISION_BACKUP = "@cf/google/gemma-3-12b-it";
const STYLIST_SYSTEM = `You are an experienced men's stylist at a first fitting. From photos of one man, say what will look best on him, by the principles stylists use:
- his colouring: skin undertone (warm, cool, neutral, olive) and the contrast between his hair, skin and eyes (low, medium, high), which decide the colours and how much contrast to wear near the face;
- his proportions: height, shoulders, torso and leg length, build, which decide lengths, rise, lapel and collar size, and how close a cut should be;
- his face and features: which collars, necklines and lapels frame them.
Not beauty standards, not guesses about anything personal. Be specific and practical, kind and honest; no flattery. Only what you can see, plus what he tells you.
Answer in JSON only, in English:
{"summary": "2 sentences: what to build his wardrobe around",
 "undertone": "warm|cool|neutral|olive", "contrast": "low|medium|high", "colouring": "1 sentence",
 "best_colours": ["up to 8 single colour words, e.g. navy, charcoal, burgundy"],
 "avoid_colours": ["up to 6 single colour words"],
 "proportions": "1-2 sentences on lengths, rise, how close the cut should be",
 "cuts": [{"piece": "e.g. jackets", "how": "short advice"}],
 "look_for": ["up to 8 words or short phrases to search for in a menswear catalog, e.g. 'spread collar', 'high rise', 'cropped', 'peak lapel'"],
 "avoid": ["up to 6 words or short phrases to avoid"],
 "patterns": "1 sentence on pattern and texture scale",
 "tips": ["up to 4 short tips"]}`;
// The photos go to the model as they came (data URLs): no decoding here, so the worker stays far inside
// the free plan's CPU time per request.
function photoUrl(x, what, max) {
  const s = String(x || "");
  const m = /^data:image\/(jpeg|jpg|png|webp);base64,([A-Za-z0-9+/=]+)$/.exec(s);
  if (!m || m[2].length < 200) throw new HttpError(400, what + " isn't a usable photo");
  if (m[2].length > (max || 400000)) throw new HttpError(413, what + " is too big (make it smaller than 512 px)");
  return s;
}
async function stylist(env, b) {
  const photos = (Array.isArray(b.photos) ? b.photos : []).slice(0, 3).map((x, k) => photoUrl(x, "Photo " + (k + 1)));
  if (!photos.length) throw new HttpError(400, "Add a photo first");
  const me = b.me || {};
  const about = [me.height && "height " + clip(me.height, 30), me.build && "build " + clip(me.build, 20), me.fit && "likes a " + clip(me.fit, 20) + " fit", me.skin && clip(me.skin, 20) + " skin", b.words && "he says: " + clip(b.words, 300), b.likes && "pieces he liked: " + clip(b.likes, 400)].filter(Boolean).join("; ");
  const content = [{ type: "text", text: (about ? "What he told me: " + about + ".\n" : "") + photos.length + " photo" + (photos.length > 1 ? "s" : "") + " of him follow. JSON only." }].concat(photos.map((u) => ({ type: "image_url", image_url: { url: u } })));
  const messages = [{ role: "system", content: STYLIST_SYSTEM }, { role: "user", content }];
  const tries = [
    [TEXT_MODEL, { messages, max_completion_tokens: 1400, temperature: 0.4, response_format: { type: "json_object" }, chat_template_kwargs: { enable_thinking: false } }],
    [TEXT_MODEL, { messages, max_completion_tokens: 1400, temperature: 0.4 }],
    [VISION_BACKUP, { messages, max_tokens: 1400, temperature: 0.4 }],
  ];
  // All tries together stay under 50 s: phones give up on a request after about a minute.
  let out = null, used = "", last = null;
  const t0 = Date.now(), budget = +env.STYLIST_LIMIT_MS || 50000;
  for (const [model, input] of tries) {
    const left = budget - (Date.now() - t0);
    if (left < 8000) break;
    try { out = parseJSON(textOf(await timeLimit(runAI(env, model, input), Math.min(left, 35000), model.split("/").pop()))); if (out && (out.summary || out.best_colours)) { used = model; break; } }
    catch (e) { if (e instanceof HttpError && e.status === 429) throw e; last = e; }
  }
  if (!out || !used) throw last || new HttpError(502, "The stylist didn't answer");
  const words = (a, n, len) => (Array.isArray(a) ? a : []).map((x) => clip(String(typeof x === "object" && x ? x.piece || x.name || "" : x).toLowerCase().replace(/[^a-z0-9 '&-]/g, " ").replace(/\s+/g, " ").trim(), len || 30)).filter((x) => x.length > 1).slice(0, n);
  const pick = (x, list) => (list.includes(String(x || "").toLowerCase()) ? String(x).toLowerCase() : "");
  return {
    summary: clip(out.summary, 320), undertone: pick(out.undertone, ["warm", "cool", "neutral", "olive"]), contrast: pick(out.contrast, ["low", "medium", "high"]), colouring: clip(out.colouring, 220),
    best_colours: words(out.best_colours, 8, 20), avoid_colours: words(out.avoid_colours, 6, 20), proportions: clip(out.proportions, 320),
    cuts: (Array.isArray(out.cuts) ? out.cuts : []).filter((x) => x && typeof x === "object").slice(0, 6).map((x) => ({ piece: clip(x.piece, 30), how: clip(x.how, 200) })).filter((x) => x.piece && x.how),
    look_for: words(out.look_for, 8), avoid: words(out.avoid, 6), patterns: clip(out.patterns, 220), tips: (Array.isArray(out.tips) ? out.tips : []).map((x) => clip(x, 160)).filter(Boolean).slice(0, 4),
    model: used.split("/").pop(), ms: Date.now() - t0,
  };
}

/* ---------------- /food: Gym Buddy's food log (photos never stored) ---------------- */
const FOOD_SYSTEM = `You are a careful nutrition estimator for a 40-year-old man in Israel who weighs much of his food.
Foods are what people eat in Israel: hummus, tahini, pita, laffa, shakshuka, schnitzel, Israeli salad, cottage cheese 5%, labneh, Tnuva/Strauss yogurts, bamba, bourekas, sabich, falafel, jachnun, rice with lentils (mujadara), chicken breast, tuna, eggs, whole-wheat bread, fruit and vegetables.
Split the meal into its parts (each food on its own line). For each part give its weight in grams (from his note when he gives one, else your best estimate from the photo: plate about 26 cm, fork about 19 cm, pita about 16 cm) and its nutrition per 100 g as eaten (cooked, with its oil).
"veg" and "fruit": the share of that part's weight that is vegetables or fruit (0 to 1; e.g. Israeli salad 0.9 veg, hummus 0, banana 1 fruit).
Hidden oil and tahini matter: count them as their own part when you can see or guess them.
Answer JSON only: {"title":"2 to 5 words for the meal","items":[{"name":"plain English food name","key":"","g":120,"kcal":165,"p":31,"c":0,"f":3.6,"veg":0,"fruit":0}],"note":"one short sentence on what was hard to tell, or ''"}
kcal, p (protein g), c (carbs g), f (fat g) are per 100 g.`;
const MEALS_SYSTEM = `You suggest meals for a 40-year-old man in Israel trying to lose weight slowly while keeping protein high (100-120 g a day).
Use foods easy to buy in any Israeli supermarket (Shufersal, Rami Levy) or quick to make at home. English names only.
Each meal must fit what's left today; never push his day much below 1,500 kcal: if very little is left, suggest a light high-protein option and say so.
Answer JSON only: {"meals":[{"title":"short name","when":"breakfast|lunch|dinner|snack","kcal":400,"p":35,"c":30,"f":12,"items":[{"name":"food","g":150}],"why":"one sentence: why it fits what's left"}]}`;
async function foodRead(env, b) {
  const mode = ["photo", "text", "fix", "meals"].includes(b.mode) ? b.mode : "photo";
  const num = (v, lo, hi) => { const x = +v; return Number.isFinite(x) ? Math.max(lo, Math.min(hi, x)) : 0; };
  const s = (x, n) => clip(typeof x === "string" ? x : x == null ? "" : String(x), n || 80);
  const note = s(b.note, 400), calib = s(b.calib, 1500);
  let messages;
  if (mode === "meals") {
    const l = b.left || {};
    const user = `Left today: about ${Math.round(num(l.kcal, -3000, 4000))} kcal and ${Math.round(num(l.p, -300, 400))} g protein (target ${Math.round(num(l.target, 0, 5000))} kcal). Time now: ${s(b.time, 10) || "unknown"}. Eaten so far: ${s(b.eaten, 600) || "nothing yet"}. Worked out today: ${s(b.burn, 200) || "no"}.${note ? " He wants: " + note + "." : ""} Give ${Math.round(num(b.count, 1, 5)) || 3} different suggestions. JSON only.`;
    messages = [{ role: "system", content: MEALS_SYSTEM }, { role: "user", content: user }];
  } else {
    const photos = mode === "photo" ? (Array.isArray(b.photos) ? b.photos : []).slice(0, 3).map((x, k) => photoUrl(x, "Photo " + (k + 1))) : [];
    if (mode === "photo" && !photos.length) throw new HttpError(400, "Add a photo first");
    if (mode !== "photo" && !note) throw new HttpError(400, "Say what you ate");
    const prev = Array.isArray(b.items) ? b.items.slice(0, 20).map((i) => ({ name: s(i && i.name, 60), g: num(i && i.g, 0, 3000), kcal: num(i && i.kcal, 0, 950), p: num(i && i.p, 0, 100), c: num(i && i.c, 0, 100), f: num(i && i.f, 0, 100), veg: num(i && i.veg, 0, 1), fruit: num(i && i.fruit, 0, 1) })) : [];
    let text = mode === "photo" ? `${photos.length} photo${photos.length > 1 ? "s" : ""} of one meal follow (different angles of the same food, don't count it twice).` : "";
    if (mode === "fix") text = `Your earlier estimate: ${JSON.stringify(prev)}. Change it as he says, keep the rest.`;
    if (note) text += ` He says: ${note}.`;
    if (calib) text += `\nHis past corrections (your estimate → what he weighed), learn from them:\n${calib}`;
    const foods = (Array.isArray(b.foods) ? b.foods : []).slice(0, 500).map((x) => s(x, 40)).filter(Boolean);
    if (foods.length) text += `\nHis food list (nutrition per 100 g is known for these): ${foods.join("; ")}.\nFor each part, put the closest name from this list in "key", copied exactly, when one is really the same food; else "key": "". Still give your own kcal/p/c/f.`;
    text += " JSON only.";
    messages = [{ role: "system", content: FOOD_SYSTEM }, { role: "user", content: [{ type: "text", text }].concat(photos.map((u) => ({ type: "image_url", image_url: { url: u } }))) }];
    if (!photos.length) messages[1].content = text;
  }
  const tries = [
    [TEXT_MODEL, { messages, max_completion_tokens: 1400, temperature: 0.2, response_format: { type: "json_object" }, chat_template_kwargs: { enable_thinking: false } }],
    [TEXT_MODEL, { messages, max_completion_tokens: 1400, temperature: 0.2 }],
    [mode === "photo" ? VISION_BACKUP : TEXT_BACKUP, { messages, max_tokens: 1400, temperature: 0.2 }],
  ];
  let out = null, used = "", last = null;
  const t0 = Date.now();
  for (const [model, input] of tries) {
    const left = 50000 - (Date.now() - t0);
    if (left < 8000) break;
    try { out = parseJSON(textOf(await timeLimit(runAI(env, model, input), Math.min(left, 35000), model.split("/").pop()))); if (out && (Array.isArray(out.items) || Array.isArray(out.meals))) { used = model; break; } }
    catch (e) { if (e instanceof HttpError && e.status === 429) throw e; last = e; }
  }
  if (!used) throw last || new HttpError(502, "The model couldn't read the meal");
  const res = { model: used.split("/").pop(), ms: Date.now() - t0, mode };
  if (mode === "meals") {
    res.meals = out.meals.filter((m) => m && typeof m === "object").slice(0, 5).map((m) => ({ title: s(m.title, 60), when: s(m.when, 12).toLowerCase(), kcal: Math.round(num(m.kcal, 0, 2500)), p: Math.round(num(m.p, 0, 200)), c: Math.round(num(m.c, 0, 400)), f: Math.round(num(m.f, 0, 200)),
      items: (Array.isArray(m.items) ? m.items : []).slice(0, 8).map((i) => ({ name: s(i && i.name, 50), g: Math.round(num(i && i.g, 0, 2000)) })).filter((i) => i.name), why: s(m.why, 200) })).filter((m) => m.title);
    return res;
  }
  res.title = s(out.title, 50); res.note = s(out.note, 200);
  res.items = out.items.filter((i) => i && typeof i === "object").slice(0, 20).map((i) => ({ name: s(i.name, 60), key: s(i.key, 40), g: Math.round(num(i.g, 0, 3000)), kcal: Math.round(num(i.kcal, 0, 950)), p: Math.round(num(i.p, 0, 100) * 10) / 10, c: Math.round(num(i.c, 0, 100) * 10) / 10, f: Math.round(num(i.f, 0, 100) * 10) / 10, veg: num(i.veg, 0, 1), fruit: num(i.fruit, 0, 1) })).filter((i) => i.name);
  return res;
}
/* ---------------- /closet and /find: your own clothes ---------------- */
const CLOSET_TYPES = ["Shirts", "T-shirts", "Polos", "Knitwear", "Sweatshirts", "Overshirts", "Jackets", "Coats", "Blazers", "Suits", "Trousers", "Jeans", "Shorts", "Swimwear", "Shoes", "Accessories"];
const CLOSET_SYSTEM = `You catalogue a man's own clothes from his photo, for his wardrobe app. Describe only what you can see; never guess a brand you can't read.
The photo is one of:
- "piece": one piece of clothing (laid flat, on a hanger, folded, or worn), maybe with its label showing. Describe that one piece.
- "worn": him wearing an outfit. List every piece of clothing and accessory you can see (each layer, trousers, shoes, belt, watch, hat, bag...), one entry each.
- "inspo": a photo he saved for its style (a lookbook page, a street-style photo, a screenshot), usually someone else wearing an outfit. List every piece of clothing and the shoes like "worn" (skip jewellery and bags), and read the look as a whole.
- "quick": a contact sheet of numbered photos (1, 2, 3…), all of ONE piece of his: views from different angles and close-ups of its labels or tags. Read just the basics: what it is, its main colour, the brand (from a label, tag or logo you can actually read), the size (from a size label, e.g. S, M, 32/30, EU 43). A size label often has no word "size", just the letters: "S P CH" or "S / P / CH" is S (small in three languages), "M M M" is M, "L G G" is L: give it once. Describe that one piece with only name, type, kind, colour, brand and size. Also give "best": the number of the photo that shows the whole piece best, and "labels": the numbers of the photos that are labels or tags.
- "label": a photo that should show a label or tag (brand, size, composition, care). Read only text you can actually see on a label or tag. If there is no label or tag with readable text (the back of a garment, a detail, a product photo), answer "seen": false and leave everything else empty: never name a brand from the look of the clothes.
Each piece: {"name": "how a store would name it, e.g. 'Navy wool flannel double-breasted blazer'",
 "type": one of ${JSON.stringify(CLOSET_TYPES)},
 "kind": "e.g. oxford shirt, chinos, penny loafers, belt, watch",
 "colour": "main colour, one or two words", "colours": ["up to 3"],
 "pattern": "solid|stripe|check|herringbone|houndstooth|print|texture|other",
 "fabric": "your best reading, e.g. cotton oxford, wool flannel, linen, denim, suede",
 "brand": "only if a logo or label is readable, else ''",
 "fit": "slim|regular|relaxed|oversized or ''",
 "details": ["up to 6 short details: collar, lapels, buttons, pockets, cuffs, rise, sole..."],
 "formality": 1 to 5 (1 beach or gym, 3 smart casual, 5 black tie),
 "seasons": ["spring", "summer", "autumn", "winter" that it suits],
 "box": [left, top, right, bottom] as fractions 0-1 of the photo, where the piece is}
Answer JSON only: {"items": [...]} for "piece" and "worn"; {"items": [one piece], "best": 1, "labels": [2], "text": "every word you can read on its labels and tags, exactly as written"} for "quick"; {"items": [...], "look": {"title": "3 to 5 plain words", "words": ["three style words, e.g. relaxed, preppy, tonal"], "palette": ["up to 4 colours"]}} for "inspo"; {"label": {"seen": true or false, "brand": "", "size": "", "fabric": "composition as written", "made_in": "", "care": ""}} for "label".`;
// A size from a label's words: "S P CH" or "S / P / CH" is S, "M M M" is M, "XL TG EG" is XL; else "32/30", "W32 L30", "EU 43".
const SIZE_LETTERS = ["XXS", "XS", "S", "M", "L", "XL", "XXL", "XXXL", "2XL", "3XL", "4XL"];
function sizeFrom(text) {
  const t = String(text || "").toUpperCase();
  const words = t.split(/[\s\/|,;:()]+/).map((w) => w.replace(/^[.\-]+|[.\-]+$/g, "")).filter(Boolean);
  const letter = words.find((w) => SIZE_LETTERS.includes(w));
  if (letter) return letter;
  let m = t.match(/\bW\s?(\d{2})\s?L\s?(\d{2})\b/); if (m) return m[1] + "/" + m[2];
  m = t.match(/\b(\d{2})\s?\/\s?(\d{2})\b/); if (m && +m[1] >= 24 && +m[1] <= 48 && +m[2] >= 26 && +m[2] <= 38) return m[1] + "/" + m[2];
  m = t.match(/\b(EUR?|US|UK|IT|FR)\s?(\d{1,2}(?:[.,]5)?)\b/); if (m) return (m[1] === "EUR" ? "EU" : m[1]) + " " + m[2].replace(",", ".");
  return "";
}
async function closetRead(env, b) {
  const photo = photoUrl(b.photo, "The photo");
  const mode = ["piece", "worn", "label", "inspo", "quick"].includes(b.mode) ? b.mode : "piece";
  const hint = clip(b.hint, 200);
  const messages = [{ role: "system", content: CLOSET_SYSTEM }, { role: "user", content: [{ type: "text", text: `Mode: ${mode}.${hint ? " He says: " + hint + "." : ""}${mode === "worn" || mode === "inspo" ? " Give every piece its box, so it can be cut out of the photo." : ""} JSON only.` }, { type: "image_url", image_url: { url: photo } }] }];
  const tries = [
    [TEXT_MODEL, { messages, max_completion_tokens: 1600, temperature: 0.2, response_format: { type: "json_object" }, chat_template_kwargs: { enable_thinking: false } }],
    [TEXT_MODEL, { messages, max_completion_tokens: 1600, temperature: 0.2 }],
    [VISION_BACKUP, { messages, max_tokens: 1600, temperature: 0.2 }],
  ];
  let out = null, used = "", last = null;
  const t0 = Date.now();
  for (const [model, input] of tries) {
    const left = 50000 - (Date.now() - t0);
    if (left < 8000) break;
    try { out = parseJSON(textOf(await timeLimit(runAI(env, model, input), Math.min(left, 35000), model.split("/").pop()))); if (out && (Array.isArray(out.items) || out.label)) { used = model; break; } }
    catch (e) { if (e instanceof HttpError && e.status === 429) throw e; last = e; }
  }
  if (!used) throw last || new HttpError(502, "The model couldn't read the photo");
  const str = (x, n) => clip(typeof x === "string" ? x : "", n || 60);
  const list = (a, n, len) => (Array.isArray(a) ? a : []).map((x) => str(x, len || 40).toLowerCase()).filter(Boolean).slice(0, n);
  const res = { model: used.split("/").pop(), ms: Date.now() - t0, mode };
  if (mode === "label") {
    // No label in the photo: nothing from it (a brand "read" off the back of a shirt is a guess).
    const l = out.label || {}, seen = l.seen !== false && l.seen !== "false";
    res.label = seen ? { seen, brand: str(l.brand), size: str(l.size, 20), fabric: str(l.fabric, 120), made_in: str(l.made_in, 40), care: str(l.care, 160) } : { seen, brand: "", size: "", fabric: "", made_in: "", care: "" };
    return res;
  }
  res.items = (out.items || []).filter((x) => x && typeof x === "object").slice(0, 12).map((x) => {
    const box = Array.isArray(x.box) && x.box.length === 4 && x.box.every((v) => typeof v === "number" && v >= 0 && v <= 1.001) && x.box[2] > x.box[0] && x.box[3] > x.box[1] ? x.box.map((v) => Math.round(v * 1000) / 1000) : null;
    return { name: str(x.name, 90), type: CLOSET_TYPES.includes(x.type) ? x.type : "", kind: str(x.kind, 40).toLowerCase(), colour: str(x.colour, 30).toLowerCase(), colours: list(x.colours, 3, 20),
      pattern: str(x.pattern, 20).toLowerCase(), fabric: str(x.fabric, 60).toLowerCase(), brand: str(x.brand, 40), fit: str(x.fit, 12).toLowerCase(), details: list(x.details, 6, 50),
      formality: Math.max(1, Math.min(5, Math.round(+x.formality || 3))), seasons: list(x.seasons, 4, 10).filter((v) => ["spring", "summer", "autumn", "winter"].includes(v)), box, size: str(x.size, 20) };
  }).filter((x) => x.name || x.kind || (mode === "quick" && (x.brand || x.size)));
  if (mode === "quick") {
    // 1.11.2: the model copies a label's words more reliably than it reads a size out of them ("S P CH" came back as no size),
    // so the words come back too, and the size is taken from them when the model gave none.
    res.text = str(out.text, 300);
    if (res.text && res.items[0] && !res.items[0].size) res.items[0].size = sizeFrom(res.text);
    if (res.text && !res.items.length) { const sz = sizeFrom(res.text); if (sz) res.items = [{ name: "", type: "", kind: "", colour: "", colours: [], pattern: "", fabric: "", brand: "", fit: "", details: [], formality: 3, seasons: [], box: null, size: sz }]; }
  }
  if (mode === "quick") { const n = (v) => Math.round(+v); res.items = res.items.slice(0, 1); res.best = Number.isFinite(n(out.best)) ? n(out.best) : 0; res.labels = (Array.isArray(out.labels) ? out.labels : []).map(n).filter((v) => Number.isFinite(v) && v >= 1 && v <= 12).slice(0, 8); }
  if (mode === "inspo") { const l = out.look && typeof out.look === "object" ? out.look : {}; res.look = { title: str(l.title, 60), words: list(l.words, 3, 24), palette: list(l.palette, 4, 20) }; }
  return res;
}
// Search the stores the app names (their public search), sold-out pieces too: a piece you own may be gone.
// Looks from his own closet: the stylist may only use the ids it's given; anything else is dropped.
async function outfits(env, b) {
  const s = (x, n) => clip(typeof x === "string" ? x : x == null ? "" : String(x), n || 60);
  const pieces = (Array.isArray(b.pieces) ? b.pieces : []).slice(0, 80).map((p) => ({ id: s(p.id, 40), name: s(p.name, 80), type: s(p.type, 30), kind: s(p.kind, 40), colour: s(p.colour, 40), pattern: s(p.pattern, 30), fabric: s(p.fabric, 60), brand: s(p.brand, 40), formality: Math.max(0, Math.min(5, +p.formality || 0)), plain: p.photo === "plain" })).filter((p) => p.id && p.type);
  if (pieces.length < 2) throw new HttpError(400, "Add at least two pieces to the closet first");
  const ids = new Set(pieces.map((p) => p.id)), occasion = s(b.occasion, 30) || "Any day", must = ids.has(s(b.must, 40)) ? s(b.must, 40) : "";
  const second = pieces.some((p) => p.plain && p.id !== must) && pieces.some((p) => !p.plain);   // 1.18.2: pieces without a nice photo of their own
  const list = (v, n) => (Array.isArray(v) ? v : []).map((x) => s(x, 160)).filter(Boolean).slice(0, n);
  const liked = list(b.liked, 8), disliked = list(b.disliked, 8), styles = list(b.styles, 8), worn = list(b.worn, 10);
  // 1.9: the day's weather (from the app) and how many looks; the app has already left out pieces wrong for the weather.
  const weather = s(b.weather, 300), asked = Math.max(1, Math.min(6, Math.round(+b.count) || 4));
  // 1.18.4: what the stylist needs to judge layers by. It took "low 24°C" for a cool evening (seen live), so it's told how the evening is.
  const deg = (k) => { const m = new RegExp(k + " (-?\\d+)").exec(weather); return m ? +m[1] : null; }, hi = deg("high"), lo = deg("low"), hot = hi !== null && hi >= 28, count = asked + (hot ? 1 : 0);   // one to spare, for the second look below
  const evening = !hot || lo === null ? "" : lo >= 20 ? ` It stays warm all evening and night (${lo}°C at the lowest): there is no cool evening to dress for.` : ` It cools down to ${lo}°C at night: a light extra layer for the evening can make sense in one of the looks.`;
  const sys = `You are a menswear stylist dressing one man from his own closet, for ${occasion === "Any day" ? "everyday wear" : occasion.toLowerCase()}${weather ? ", today" : ""}. Put together ${count} look${count === 1 ? "" : "s"} using only the pieces listed, by their ids.${weather ? `
Dress for the weather: ${weather}. Hot (28°C and up): light, breathable pieces, as few as it takes.${evening} Cool (under 17°C): a knit or a layer on top. Cold (under 11°C): a jacket or coat. Rain: no suede, a layer that copes with it. Say in "why" how the look suits the weather.` : ""}
Each look: one top (shirt, tee, polo or knit) and one bottom, or a suit; on a cool day a knit can go over a shirt or tee; a casual button-down shirt can be worn open over a T-shirt (list both ids, and say so in "why"), never over a polo, never two patterns${hot ? "" : "; when the closet has both, dress one of the looks this way"}; always one pair of shoes if the list has any (never a look without them); at most one layer on top (overshirt, jacket, blazer or coat) when it helps.
Use judgement about layers, as a man who has to walk around in them all day would: how hot it feels, how much it cools by evening, how heavy each cloth is. Every layer must earn its place. In real heat a second layer usually only makes him hotter, so one piece on top is the normal answer; a thin, airy shirt (linen, light cotton) open over a T-shirt can still be right when there's a reason, like a cool evening, and then give that reason in "why". Heavy cloth (twill, flannel, oxford, denim, wool) over a T-shirt in the heat is wrong.
Colours that sit together: tonal, or quiet neutrals (navy, white, grey, olive, beige, brown, black) with at most one stronger colour. Keep every piece within one step of the same dress level. Make the ${count} looks different from each other; use a piece in at most two looks.${must ? ` Every look must include ${must}.` : ""}${second ? `
Pieces marked "second choice": use one only when no other piece does its job in the look (the weather, the colours, the dress level). Never mention this in "why".` : ""}
Answer JSON only: {"looks":[{"title":"3 to 5 plain words","ids":["..."],"why":"one sentence on why it works: colour, texture, proportion"}]}`;
  const user = `His closet:\n${pieces.map((p) => p.id + ": " + [p.name, p.type, p.kind, p.colour, p.pattern, p.fabric, p.brand, p.formality ? "dress level " + p.formality + "/5" : "", second && p.plain && p.id !== must ? "second choice" : ""].filter(Boolean).join(" | ")).join("\n")}${b.me ? "\nAbout him: " + s(b.me, 300) : ""}${styles.length ? "\nStyles he likes: " + styles.join(", ") : ""}${liked.length ? "\nLooks he loved: " + liked.join("; ") : ""}${disliked.length ? "\nLooks he turned down: " + disliked.join("; ") : ""}${worn.length ? "\nWorn lately (don't repeat these exact looks): " + worn.join("; ") : ""}`;
  const messages = [{ role: "system", content: sys }, { role: "user", content: user }];
  let out = null, model = TEXT_MODEL;
  try { out = await mainText(env, messages); } catch (e) { if (e instanceof HttpError && e.status === 429) throw e; }
  if (!out || !Array.isArray(out.looks)) { model = TEXT_BACKUP; out = parseJSON(textOf(await timeLimit(runAI(env, TEXT_BACKUP, { messages, max_tokens: 1600, temperature: 0.7 }), 40000, "Llama"))); }
  const looks = (out && Array.isArray(out.looks) ? out.looks : []).map((l) => ({ title: s(l && l.title, 60), why: s(l && l.why, 240), ids: [...new Set((l && Array.isArray(l.ids) ? l.ids : []).map((x) => s(x, 40)).filter((x) => ids.has(x)))].slice(0, 7) })).filter((l) => l.ids.length >= 2).slice(0, 7);
  return { looks: (hot ? await heatSense(env, looks, pieces, weather, evening) : looks).slice(0, asked), model: model.replace("@cf/", "") };
}

// 1.18.5: while composing, the stylist puts a twill shirt over a T-shirt at 32°C and finds a reason for it (seen live). Asked about that one
// look alone it judges well, so on a hot day every look with two pieces on top is weighed once more. No answer: the look stays.
async function heatSense(env, looks, pieces, weather, evening) {
  const by = new Map(pieces.map((p) => [p.id, p])), low = new Set(["Trousers", "Jeans", "Shorts", "Shoes", "Suits", "Accessories", "Swimwear"]);
  const tops = (l) => l.ids.map((id) => by.get(id)).filter((p) => !low.has(p.type)), two = looks.filter((l) => tops(l).length > 1);
  if (!two.length) return looks;
  const messages = [{ role: "system", content: `You are a sensible man deciding what to put on. The weather: ${weather}.${evening} For each numbered outfit, think about wearing all of it from noon to night: does the extra layer on top do something for him in this weather (a really cool evening, sun cover in thin, airy cloth such as linen), or does it only make him hotter? Style or "texture" alone is no reason in the heat. Answer JSON only: {"outfits":[{"n":1,"because":"a few words","sensible":true}]}` },
    { role: "user", content: two.map((l, k) => (k + 1) + ". " + tops(l).map((p) => [p.name, p.fabric].filter(Boolean).join(", ")).join(" + ")).join("\n") }];
  try {
    const r = await mainText(env, messages), no = new Set((Array.isArray(r && r.outfits) ? r.outfits : []).filter((x) => x && x.sensible === false).map((x) => two[x.n - 1]));
    return looks.filter((l) => !no.has(l));
  } catch (e) { return looks; }
}

async function findPiece(b) {
  const q = clip(b.q, 80);
  if (q.length < 3) throw new HttpError(400, "Say what to look for");
  const stores = (Array.isArray(b.stores) ? b.stores : []).slice(0, 6)
    .filter((x) => x && /^[a-z0-9-]+(\.[a-z0-9-]+)+$/i.test(String(x.d || "")))
    .map((x) => ({ d: String(x.d).toLowerCase(), name: clip(x.name, 40) || String(x.d), cur: /^[A-Z]{3}$/.test(x.cur) ? x.cur : "USD" }));
  if (!stores.length) throw new HttpError(400, "No stores to search");
  const t0 = Date.now(), timing = {};
  const lists = await Promise.all(stores.map((s) => timeLimit(storeSearch(s, q, 8, true), 7000, s.d).then((r) => { timing[s.d] = Date.now() - t0; return r; }).catch((e) => { timing[s.d] = "failed: " + String(e.message || e).slice(0, 60); return []; })));
  const out = [];
  for (let k = 0; k < 8; k++) for (const l of lists) if (l[k] && out.length < 24) out.push(l[k]);
  return { products: out, timing };
}

async function diag(env) {
  const out = { version: SERVER_VERSION, at: new Date().toISOString() };
  const msg = [{ role: "user", content: "Reply with the word ok." }];
  const tryIt = async (name, fn) => {
    const t0 = Date.now();
    try { const r = await timeLimit(fn(), 25000, name); out[name] = "ok " + (Date.now() - t0) + "ms" + (r ? ": " + r : ""); }
    catch (e) { out[name] = "FAILED " + (Date.now() - t0) + "ms: " + String((e && e.message) || e).slice(0, 300); }
  };
  await tryIt("gemma", async () => clip(String(textOf(await rawRun(env, TEXT_MODEL, { messages: msg, max_completion_tokens: 5 }))), 20));
  await tryIt("llama", async () => clip(String(textOf(await rawRun(env, TEXT_BACKUP, { messages: msg, max_tokens: 5 }))), 20));
  await tryIt("schnell", async () => (await imageBytes(await rawRun(env, IMAGE_MODEL, { prompt: "a plain white t-shirt on a grey background", steps: 1 }))).length + " bytes");
  await tryIt("klein", async () => {
    const form = new FormData();
    form.append("prompt", "a plain white t-shirt on a grey background"); form.append("width", "256"); form.append("height", "256");
    const r = new Response(form);
    const bytes = await imageBytes(await rawRun(env, IMAGE_BACKUP, { multipart: { body: r.body, contentType: r.headers.get("content-type") } }));
    return bytes.length + " bytes";
  });
  out.textModelNow = textModelNow(); out.imageModelNow = imageModelNow();
  return out;
}
// Like runAI, but keeps Cloudflare's error exactly as it came.
async function rawRun(env, model, input) {
  if (!env.AI) throw new Error("The Workers AI binding isn't set up");
  return env.AI.run(model, input);
}
