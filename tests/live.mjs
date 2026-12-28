// Live test for Drape: the real app (this checkout, served locally) against the real AI server.
// Run by .github/workflows/live-test.yml. Writes results/summary.json, summary.md, report.txt,
// screenshots and the AI photos, which the workflow saves to the "live-results" branch.
import fs from "node:fs";
import http from "node:http";
import path from "node:path";
import { recorder } from "./ai-record.mjs";

const WORKER = process.env.WORKER || "https://clothes.srul7022.workers.dev";
const OUT = path.resolve("results");
fs.mkdirSync(OUT, { recursive: true });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const R = { started: new Date().toISOString(), worker: WORKER, log: [] };
const log = (...a) => { const line = a.map((x) => (typeof x === "string" ? x : JSON.stringify(x))).join(" "); console.log(line); R.log.push(line); };
const save = () => fs.writeFileSync(path.join(OUT, "summary.json"), JSON.stringify(R, null, 2));
const BRIEF = { type: "Shirts", styles: ["Smart-casual"], text: "Ralph Lauren, Club Monaco and J.Crew style" };

// The real AI is asked only what it hasn't passed before (see ai-record.mjs); AI=all asks everything again.
const AIR = recorder({ base: WORKER, dir: path.join(OUT, "ai"), mode: process.env.AI || "changed", workerSrc: fs.readFileSync("worker/worker.js", "utf8"), appSrc: fs.readFileSync("index.html", "utf8") });
const fetch = (u, o) => AIR.fetch(u, o);

// A short-lived GitHub token for this repo; the worker accepts it in place of the access code.
async function token() {
  if (process.env.TEST_CODE) return process.env.TEST_CODE; // local dry run against the mock server
  const r = await fetch(process.env.ACTIONS_ID_TOKEN_REQUEST_URL + "&audience=drape-live-test", { headers: { Authorization: "Bearer " + process.env.ACTIONS_ID_TOKEN_REQUEST_TOKEN } });
  return (await r.json()).value;
}
async function timed(fn) {
  const t = Date.now();
  try { return { ok: true, ms: Date.now() - t, ...(await fn()), ms: Date.now() - t }; }
  catch (e) { return { ok: false, ms: Date.now() - t, error: String((e && e.message) || e) }; }
}

try {
  /* ---------- 0. the deployed server is the one in this commit ---------- */
  const expected = /SERVER_VERSION = "([^"]+)"/.exec(fs.readFileSync("worker/worker.js", "utf8"))[1];
  R.expectedServer = expected;
  for (let i = 0; i < 40; i++) {
    const r = await fetch(WORKER + "/").then((x) => x.json()).catch((e) => ({ error: String(e) }));
    R.deployed = r.version || r.error;
    if (r.version === expected) break;
    log("waiting for Cloudflare to deploy", expected, "- now:", R.deployed);
    await sleep(15000);
  }
  log("server version", R.deployed, R.deployed === expected ? "(as expected)" : "(NOT the expected " + expected + ")");

  /* ---------- 1. the API directly ---------- */
  let tok = await token();
  R.health = await timed(async () => { const r = await fetch(WORKER + "/health?code=" + encodeURIComponent(tok)); return { status: r.status, body: await r.json() }; });
  log("health", R.health);
  // The catalog (built daily from the stores) and the AI's reading of the brief.
  const cat = JSON.parse(fs.readFileSync("catalog/stores.json", "utf8"));
  R.catalog = { updated: cat.updated, counts: cat.counts, failedStores: cat.report.filter((r) => r.error).map((r) => r.store + ": " + r.error) };
  const shirts = JSON.parse(fs.readFileSync("catalog/shirts.json", "utf8"));
  // Format 2 saves photos without the store's folder ("ip") and without a size; the app asks for one.
  const photo = (x, k, w) => { const st = cat.stores[x.s]; let u = x.im[k]; if (!/^https?:/.test(u)) u = (st.ip || "") + u; u = u.replace(/([?&])width=\d+&?/, "$1").replace(/[?&]$/, ""); return u + (u.includes("?") ? "&" : "?") + "width=" + w; };
  const nPh = shirts.map((x) => x.im.length).sort((a, b) => a - b);
  R.catalog.format = cat.format || 1;
  R.catalog.photosPerShirt = { median: nPh[Math.floor(nPh.length / 2)], min: nPh[0], max: nPh[nPh.length - 1], oneOnly: nPh.filter((n) => n === 1).length, of: nPh.length };
  if (cat.format === 2) {
    const files = fs.readdirSync("catalog/details"), det = {};
    for (const f of files) Object.assign(det, JSON.parse(fs.readFileSync(path.join("catalog/details", f), "utf8")));
    R.catalog.details = { files: files.length, pieces: Object.keys(det).length, withDescription: Object.values(det).filter((d) => d.d).length, withSoldOutSizes: Object.values(det).filter((d) => d.so).length, onSale: shirts.filter((x) => x.cp).length + " shirts" };
  }
  R.photosApi = [];
  for (const [n, x] of shirts.filter((_, k) => k % Math.floor(shirts.length / 6) === 0).slice(0, 6).entries()) {
    for (const [k, w] of [[0, 900], [Math.min(1, x.im.length - 1), 2000]]) {
      const res = await timed(async () => { const r = await fetch(photo(x, k, w)); const buf = Buffer.from(await r.arrayBuffer()); if (r.ok) fs.writeFileSync(path.join(OUT, `catalog-photo-${n + 1}${w === 2000 ? "-big" : ""}.jpg`), buf); return { status: r.status, bytes: buf.length }; });
      R.photosApi.push({ title: x.t, store: cat.stores[x.s].name, width: w, ...res });
    }
  }
  R.keywordsApi = await timed(async () => {
    const r = await fetch(WORKER + "/keywords", { method: "POST", headers: { "Content-Type": "text/plain" }, body: JSON.stringify({ code: tok, query: BRIEF }) });
    return { status: r.status, body: await r.json() };
  });
  log("keywords (API)", R.keywordsApi);
  // 1.13 (server): Gym Buddy's food log, from words (the photo path is the same vision call as /stylist)
  R.foodApi = await timed(async () => {
    const r = await fetch(WORKER + "/food", { method: "POST", headers: { "Content-Type": "text/plain" }, body: JSON.stringify({ code: tok, mode: "text", note: "2 eggs fried in a teaspoon of olive oil, Israeli salad, a whole-wheat pita" }) });
    return { status: r.status, body: await r.json() };
  });
  log("food (API)", R.foodApi);
  save();

  /* ---------- 2. the real app, as on the phone ---------- */
  const TYPES = { ".html": "text/html", ".js": "text/javascript", ".json": "application/json", ".png": "image/png" };
  const server = http.createServer((req, res) => {
    const u = decodeURIComponent(req.url.split("?")[0]);
    const p = path.join(process.cwd(), u === "/" ? "index.html" : u);
    fs.readFile(p, (err, data) => { if (err) { res.writeHead(404); return res.end(); } res.writeHead(200, { "Content-Type": TYPES[path.extname(p)] || "application/octet-stream" }); res.end(data); });
  }).listen(+process.env.APP_PORT || 8000);

  const { chromium } = await import("playwright");
  const browser = await chromium.launch(process.env.CHROME_PATH ? { executablePath: process.env.CHROME_PATH } : {});
  const ctx = await browser.newContext({ viewport: { width: 390, height: 844 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true, timezoneId: "Asia/Jerusalem" });
  await AIR.attach(ctx);
  const page = await ctx.newPage();
  // Local dry run only: stand-in photos when the stores' image server can't be reached.
  if (process.env.FAKE_PHOTOS) await page.route("https://cdn.shopify.com/**", (r) => r.fulfill({ status: 200, contentType: "image/jpeg", body: fs.readFileSync(process.env.FAKE_PHOTOS) }));
  R.app = { requests: [], errors: [], cards: [] };
  page.on("pageerror", (e) => R.app.errors.push("pageerror: " + e.message));
  page.on("console", (m) => { if (m.type() === "error") R.app.errors.push("console: " + m.text()); });
  const started = new Map();
  page.on("request", (q) => { if (q.url().startsWith(WORKER)) started.set(q, Date.now()); });
  page.on("requestfailed", (q) => { if (q.url().startsWith(WORKER)) R.app.requests.push({ kind: new URL(q.url()).pathname, failed: q.failure() && q.failure().errorText, ms: Date.now() - (started.get(q) || Date.now()) }); });
  page.on("response", async (r) => {
    if (!r.url().startsWith(WORKER)) return;
    const kind = new URL(r.url()).pathname, ms = Date.now() - (started.get(r.request()) || Date.now());
    const e = { kind, status: r.status(), ms, at: Date.now() };
    if ((kind === "/ideas" || kind === "/products" || kind === "/more")) { try { const j = await r.json(); e.model = j.model; e.serverMs = j.ms; e.count = (j.ideas || j.products || []).length; e.error = j.error; } catch (x) {} }
    if (kind === "/image") e.model = r.headers()["x-drape-image-model"];
    R.app.requests.push(e);
  });

  await page.goto("http://localhost:" + (+process.env.APP_PORT || 8000) + "/");
  await page.evaluate(([w, t, v, q]) => {
    localStorage.setItem("clothes:ai", JSON.stringify({ url: w, code: t, on: true, health: { ideas: true, images: true, version: v } }));
    localStorage.setItem("clothes:studio-auto", JSON.stringify("off")); // made on purpose in the 1.19 step
    localStorage.setItem("clothes:query", JSON.stringify(q));
  }, [WORKER, (tok = await token()), expected, BRIEF]);
  await page.reload();
  await page.waitForTimeout(800);
  R.app.home = await page.evaluate(() => ({ screen: S.screen, tiles: [...document.querySelectorAll(".idx b")].map((b) => b.innerText) }));
  await page.click('.idx [data-act="discover"]'); await page.waitForTimeout(300);
  await page.click('[data-act="go"]');
  const t0 = Date.now();
  let tokAt = Date.now();
  const first = await page.waitForSelector("#card", { timeout: 90000 }).then(() => true).catch(() => false);
  R.app.firstCardMs = first ? Date.now() - t0 : null;
  log("first card", first ? R.app.firstCardMs + "ms" : "NOT SHOWN in 90s");
  if (!first) {
    await page.screenshot({ path: path.join(OUT, "stuck.png") });
    R.app.stuck = await page.evaluate(() => ({ text: document.body.innerText.slice(0, 600), aiErr: S.aiErr, fetching: !!S.fetching, queue: S.queue.length }));
  }

  // Swipe through cards: left = not now, right = getting closer (keys do the same as swipes).
  // Eight cards: enough to see speed, variety and a heart, without using much of the daily allowance.
  const plan = ["later", "like", "later", "later", "later", "like", "later", "later"];
  let swipedAt = null;
  for (let n = 0; first && n < plan.length; n++) {
    if (Date.now() - tokAt > 150000) { const t = await token(); await page.evaluate((x) => { AI.code = x; }, t); tokAt = Date.now(); }
    const shownAt = Date.now(), waitedMs = swipedAt ? shownAt - swipedAt : R.app.firstCardMs;
    const card = await page.evaluate(() => S.current && { id: S.current.id, title: S.current.title, why: S.current.why, colour: S.current.colour, fabric: S.current.fabric, store: S.current.store, brand: S.current.brand, price: S.current.price, currency: S.current.currency, url: S.current.url, boost: S.current._boost || 0 });
    const photo = await page.waitForSelector(".idea-img img.ok", { timeout: 40000 }).then(() => Date.now() - shownAt).catch(() => null);
    const imgErr = photo == null ? await page.evaluate(() => S.imgErr || (document.querySelector(".idea-img .ph") || {}).innerText || "") : undefined;
    await page.screenshot({ path: path.join(OUT, `card-${String(n + 1).padStart(2, "0")}.png`) });
    R.app.cards.push({ n: n + 1, ...card, waitedMs, photoMs: photo, photoError: imgErr, swipe: plan[n] });
    await page.waitForTimeout(1500); // a person looks at the card for a moment
    log("card", n + 1, card && card.title, "| photo", photo == null ? "FAILED " + imgErr : photo + "ms", "| swipe", plan[n]);
    const before = card && card.id;
    await page.keyboard.press(plan[n] === "like" ? "ArrowRight" : "ArrowLeft");
    swipedAt = Date.now();
    const next = await page.waitForFunction((id) => S.current && S.current.id !== id && document.getElementById("card"), before, { timeout: 90000 }).then(() => true).catch(() => false);
    if (!next) {
      await page.screenshot({ path: path.join(OUT, `stuck-after-${n + 1}.png`) });
      R.app.stuckAfter = { n: n + 1, ...(await page.evaluate(() => ({ text: document.body.innerText.slice(0, 600), aiErr: S.aiErr, fetching: !!S.fetching, queue: S.queue.length }))) };
      log("STUCK after card", n + 1, R.app.stuckAfter);
      break;
    }
    await page.waitForTimeout(300);
  }
  // The same piece (in any colour) never comes back in a search.
  R.app.samePiece = await page.evaluate(() => { const k = S.round.votes.map(seenKey), d = k.filter((x, j) => k.indexOf(x) !== j); return d; }).catch((e) => ["check failed: " + e.message]);
  /* ---------- 3. more photos, the details view, the full-screen photo, saved ---------- */
  if (first && !R.app.stuckAfter) {
    const g = (R.app.gallery = {});
    const votes0 = await page.evaluate(() => TASTE.votes.length), a0votes = () => votes0;
    try {
      await page.waitForSelector("#card img.prod.ok", { timeout: 20000 });
      g.card = await page.evaluate(() => ({ title: S.current.title, store: S.current.store, photos: photosOf(S.current).length }));
      const box = await page.locator("#card .idea-img").boundingBox();
      let t = Date.now();
      await page.touchscreen.tap(box.x + box.width * 0.8, box.y + box.height / 2);
      g.flipMs = await page.waitForFunction(() => { const i = document.querySelector("#card img.prod"); return curPh() === 1 && i && i.complete && i.naturalWidth > 0 && i.src === photoAt(S.current, 1, 900); }, null, { timeout: 15000 }).then(() => Date.now() - t).catch(() => null);
      g.tapVoted = await page.evaluate(() => TASTE.votes.length) !== a0votes();
      await page.screenshot({ path: path.join(OUT, "gallery-photo-2.png") });
      // The middle of the card's photo opens it full screen (sharp copy), on the same photo.
      t = Date.now();
      await page.touchscreen.tap(box.x + box.width / 2, box.y + box.height * 0.45);
      await page.waitForSelector("#zoom", { timeout: 5000 });
      g.cardZoom = { opened: true, photo: await page.evaluate(() => Z.k + 1) };
      await page.waitForTimeout(300);
      g.cardZoom.opensAt = await page.evaluate(() => ({ scale: +Z.sc.toFixed(2), fill: +(Z.def || 0).toFixed(2), shown: document.getElementById("zImg").style.opacity }));
      g.cardZoom.sharpMs = await page.waitForFunction(() => { const i = document.getElementById("zImg"); return i && /width=2000/.test(i.src) && i.complete && i.naturalWidth > 0; }, null, { timeout: 20000 }).then(() => Date.now() - t).catch(() => null);
      await page.waitForTimeout(400);
      await page.screenshot({ path: path.join(OUT, "card-zoom.png") });
      await page.keyboard.press("Escape"); await page.waitForTimeout(500);
      g.cardZoom.closed = await page.evaluate(() => !document.getElementById("zoom") && !!document.getElementById("card"));
      // In full screen: a double-tap goes closer.
      await page.touchscreen.tap(box.x + box.width / 2, box.y + box.height * 0.45);
      await page.waitForSelector("#zoom", { timeout: 5000 }); await page.waitForTimeout(600);
      const zb = await page.locator("#zStage").boundingBox();
      await page.touchscreen.tap(zb.x + zb.width / 2, zb.y + zb.height * 0.4); await page.waitForTimeout(120);
      await page.touchscreen.tap(zb.x + zb.width / 2, zb.y + zb.height * 0.4); await page.waitForTimeout(700);
      g.zoomScale = await page.evaluate(() => +(Z.sc / (Z.def || 1)).toFixed(2));
      await page.screenshot({ path: path.join(OUT, "zoom-2-double-tap.png") });
      await page.keyboard.press("Escape"); await page.waitForTimeout(500);
      // The card's photo is clean; the name, price and the store's details are below it (scroll down).
      g.card.onPhoto = await page.evaluate(() => document.querySelectorAll("#card .tag, #card .card-zoom, #card .idea-body, #card .insight, #card .swipe-hint").length);
      g.card.layout = await page.evaluate(() => { const r = (s) => { const e = document.querySelector(s); return e ? Math.round(e.getBoundingClientRect().bottom) : null; }; return { photoBottom: r("#card"), titleBottom: r("#idea-t"), screen: innerHeight }; });
      t = Date.now();
      g.moreMs = await page.waitForFunction(() => S.more[S.current.id] !== undefined, null, { timeout: 10000 }).then(() => Date.now() - t).catch(() => null);
      await page.evaluate(() => scrollTo(0, document.body.scrollHeight)); await page.waitForTimeout(1000);
      g.details = await page.evaluate(() => ({ thumbs: document.querySelectorAll(".card-more .dt-thumb").length, desc: ((document.querySelector("#card-more-in .dt-desc") || {}).innerText || "").slice(0, 300), sizes: [...document.querySelectorAll("#card-more-in .sz")].map((x) => x.innerText + (x.classList.contains("out") ? " (sold out)" : "")), specs: [...document.querySelectorAll(".card-more .specs div")].map((x) => x.innerText.replace("\n", ": ")) }));
      await page.screenshot({ path: path.join(OUT, "card-scrolled.png") });
      await page.evaluate(() => scrollTo(0, 0)); await page.waitForTimeout(300);
      await page.screenshot({ path: path.join(OUT, "card-clean.png") });
      // Back to the previous piece, then forward again.
      const before = await page.evaluate(() => ({ title: S.current.title, prev: S.round.votes[S.round.votes.length - 1].title }));
      await page.click('[data-act="prev"]'); await page.waitForTimeout(500);
      g.back = { was: before.title, nowShowing: await page.evaluate(() => S.current.title), expected: before.prev };
      g.back.ok = g.back.nowShowing === before.prev;
      await page.keyboard.press("ArrowLeft"); await page.waitForTimeout(600);
      g.back.thenNext = await page.evaluate(() => S.current.title);
      await page.click('[data-act="save"]'); await page.waitForTimeout(300);
      await page.click('header [data-act="saved"]'); await page.waitForTimeout(1500);
      g.saved = await page.evaluate(() => ({ screen: S.screen, cards: document.querySelectorAll(".sv-card").length, photos: [...document.querySelectorAll(".sv-card img")].filter((i) => i.complete && i.naturalWidth > 0).length }));
      await page.screenshot({ path: path.join(OUT, "saved.png") });
      await page.click('[data-act="saved-tab"][data-v="liked"]'); await page.waitForTimeout(1200);
      g.liked = await page.evaluate(() => ({ cards: [...document.querySelectorAll(".sv-card .sv-t")].map((e) => e.innerText), hearted: S.round.votes.filter((v) => v.v === "like").map((v) => v.title) }));
      await page.screenshot({ path: path.join(OUT, "liked.png") });
      await page.click('[data-act="saved-back"]'); await page.waitForTimeout(400);
    } catch (e) { g.error = String((e && e.message) || e); await page.screenshot({ path: path.join(OUT, "gallery-error.png") }).catch(() => {}); }
    log("gallery & details", g);
  }
  /* ---------- 4. shoes: many different shoes, not a few in several colours ---------- */
  if (first) {
    try {
      await page.evaluate(() => { Q.type = "Shoes"; Q.styles = []; Q.text = "Quiet luxury style"; save("query", Q); startRound(); });
      await page.waitForSelector("#card img.prod.ok", { timeout: 20000 }); await page.waitForTimeout(800);
      R.app.shoes = await page.evaluate(() => {
        const l = [S.current].concat(S.queue).slice(0, 20);
        const same = []; for (let a = 0; a < l.length; a++) for (let b = a + 1; b < l.length; b++) if (sameFamily(l[a], l[b])) same.push(l[a].title + " ~ " + l[b].title);
        const kinds = {}, makers = {}; for (const i of l){ kinds[i.kind] = (kinds[i.kind] || 0) + 1; makers[makerOf(i)] = (makers[makerOf(i)] || 0) + 1; }
        return { cards: l.map((i) => i.store + " | " + i.kind + " | " + i.title), sameModel: same, kinds: Object.keys(kinds).length, topMaker: Object.entries(makers).sort((x, y) => y[1] - x[1])[0] };
      });
      await page.screenshot({ path: path.join(OUT, "shoes.png") });
      log("shoes", R.app.shoes);
    } catch (e) { R.app.shoes = { error: String((e && e.message) || e) }; }
  }
  /* ---------- 4b. the new categories: suits, swimwear, coats, sneakers, hats ---------- */
  if (first) {
    R.app.categories = {};
    for (const cat of ["Suits", "Swimwear", "Coats", "Sneakers", "Hats"]) {
      try {
        await page.evaluate((c) => { Q.type = c; Q.styles = ["Preppy"]; Q.text = ""; save("query", Q); startRound(); }, cat);
        await page.waitForSelector("#card img.prod.ok", { timeout: 20000 }); await page.waitForTimeout(600);
        R.app.categories[cat] = await page.evaluate(() => ({ pool: S.pool.length, first: [S.current].concat(S.queue).slice(0, 5).map((i) => i.store + " | " + i.title + " | " + i.why) }));
        await page.screenshot({ path: path.join(OUT, "category-" + cat.toLowerCase() + ".png") });
      } catch (e) { R.app.categories[cat] = { error: String((e && e.message) || e) }; }
    }
    log("categories", R.app.categories);
  }
  /* ---------- 5. About you: short and slim, looking for jackets ---------- */
  if (first) {
    try {
      const run = async (me) => {
        await page.evaluate((m) => { PREFS.me = m; save("prefs", PREFS); Q.type = "Jackets"; Q.styles = []; Q.text = ""; save("query", Q); startRound(); }, me);
        await page.waitForSelector("#card", { timeout: 20000 }); await page.waitForTimeout(800);
        return page.evaluate(() => { const l = [S.current].concat(S.queue).slice(0, 20); return { long: l.filter((i) => (i.ct || "").includes("L") || LONGISH.test(i.title.toLowerCase())).length, suitYou: l.filter((i) => fitForMe(i).s > 0).length, first: l.slice(0, 6).map((i) => i.store + " | " + i.title + " | " + i.why) }; });
      };
      R.app.aboutYou = { notSet: await run({ height: "", build: "", fit: "" }), shortSlim: await run({ height: "short", build: "slim", fit: "" }) };
      await page.screenshot({ path: path.join(OUT, "about-you-jackets.png") });
      log("about you", R.app.aboutYou);
    } catch (e) { R.app.aboutYou = { error: String((e && e.message) || e) }; }
  }
  /* ---------- 6. 1.8: answered pieces stay away; your words about you; find a style vs shop; the tailor's brief ---------- */
  if (first) {
    try {
      const v18 = (R.app.v18 = {});
      // a) a new search after the swipes above: none of the pieces answered before come back
      await page.evaluate((q) => { Q = Object.assign({}, q, { mode: "style" }); save("query", Q); startRound(); }, BRIEF);
      await page.waitForSelector("#card", { timeout: 20000 }); await page.waitForTimeout(800);
      v18.again = await page.evaluate(() => { const past = new Set(TASTE.votes.map((v) => v.id)); const l = [S.current].concat(S.queue); return { answered: past.size, waiting: l.length, shownAgain: l.filter((i) => past.has(i.id)).map((i) => i.title) }; });
      // b) your words about you, for a wedding
      await page.evaluate(() => { Q.type = "Suits"; Q.styles = ["Tailored"]; Q.text = "I have white skin, I am the groom's brother, I'm 184 cm/95 kg"; Q.mode = "style"; save("query", Q); startRound(); });
      await page.waitForSelector("#card img.prod.ok", { timeout: 20000 }); await page.waitForTimeout(800);
      v18.words = await page.evaluate(() => ({ read: textMeLine(), styles: briefRead().styles, first: [S.current].concat(S.queue).slice(0, 6).map((i) => i.store + " | " + i.title + " | " + i.why + " | " + (fitForMe(i).good || fitForMe(i).bad)) }));
      await page.screenshot({ path: path.join(OUT, "v18-wedding.png") });
      // c) find a style vs shop (Suits): sold out and not-shipping pieces only when finding a style
      const count = () => page.evaluate(() => { const l = [S.current].concat(S.queue); return { pool: S.pool.length, soldInPool: S.pool.filter((i) => i.sold).length, cards: l.length, soldOut: l.filter((i) => i.sold).length, notShipping: l.filter((i) => i.ships === false).length }; });
      await page.evaluate(() => { Q.text = ""; Q.styles = []; save("query", Q); startRound(); }); await page.waitForSelector("#card", { timeout: 20000 }); await page.waitForTimeout(600);
      v18.style = await count();
      await page.evaluate(() => { Q.mode = "shop"; save("query", Q); startRound(); }); await page.waitForSelector("#card", { timeout: 20000 }); await page.waitForTimeout(600);
      v18.shop = await count();
      // d) "My style": saved, and the brief for a tailor
      await page.evaluate(() => { Q.mode = "style"; Q.type = "Blazers"; save("query", Q); startRound(); }); await page.waitForSelector("#card img.prod.ok", { timeout: 20000 }); await page.waitForTimeout(600);
      await page.click('[data-act="pick"]'); await page.waitForSelector("#brief", { timeout: 5000 }); await page.waitForTimeout(2500);
      v18.brief = { saved: await page.evaluate(() => SAVED.some((x) => x.id === S.current.id)), text: (await page.innerText("#brief")).slice(0, 700) };
      await page.screenshot({ path: path.join(OUT, "v18-brief.png") });
      await page.click('[data-act="sheet-close"]');
      log("1.8", v18);
    } catch (e) { R.app.v18 = Object.assign(R.app.v18 || {}, { error: String((e && e.message) || e) }); }
  }
  /* ---------- 6b. 1.9: people on this phone ---------- */
  if (first) {
    try {
      const before = await page.evaluate(() => ({ votes: TASTE.votes.length, saved: SAVED.length }));
      await page.evaluate(() => { S.screen = "hub"; S.stack = []; render(); });
      await page.click('.who [data-act="people"]'); await page.fill("#pp-name", "Dan");
      await Promise.all([page.waitForNavigation(), page.click('[data-act="person-add"]')]); await page.waitForTimeout(600);
      const dan = await page.evaluate(() => ({ name: person().name, screen: S.screen, votes: TASTE.votes.length, saved: SAVED.length, about: document.getElementById("about-h").innerText }));
      await page.click('[data-act="me"][data-k="height"][data-v="tall"]'); await page.click('[data-act="me"][data-k="build"][data-v="broad"]');
      await page.click('[data-act="profile-back"]'); await page.waitForTimeout(300);
      await page.click('.idx [data-act="discover"]'); await page.waitForTimeout(300);
      await page.selectOption("#cat", "Suits"); await page.click('[data-act="go"]'); await page.waitForSelector("#card img.prod.ok", { timeout: 20000 }); await page.waitForTimeout(500);
      dan.header = await page.innerText("header .meta"); dan.first = await page.evaluate(() => S.current.store + " | " + S.current.title + " | " + S.current.why);
      await page.keyboard.press("ArrowLeft"); await page.waitForTimeout(300);
      await page.screenshot({ path: path.join(OUT, "v19-dan.png") });
      await page.click('[data-act="home"]'); await page.waitForTimeout(300); await page.click('[data-act="hub"]'); await page.waitForTimeout(300); await page.click('.who [data-act="people"]');
      await Promise.all([page.waitForNavigation(), page.click('.person[data-v="me"]')]); await page.waitForTimeout(600);
      const back = await page.evaluate(() => ({ name: person().name, votes: TASTE.votes.length, saved: SAVED.length, people: PEOPLE.list.map((x) => x.name) }));
      R.app.people = { before, dan, back, same: back.votes === before.votes && back.saved === before.saved };
      log("people", R.app.people);
    } catch (e) { R.app.people = { error: String((e && e.message) || e) }; }
  }
  /* ---------- 6c. 1.11: photos, the stylist (by itself) and "On me" searches. The photos are a made-up man the
     worker draws (/portrait), never a real person, with grain added so they weigh what phone photos weigh. ---------- */
  if (first) {
    try {
      const v = (R.app.v111 = {});
      v.portrait = await timed(async () => { const r = await fetch(WORKER + "/portrait?code=" + encodeURIComponent(tok)); const buf = Buffer.from(await r.arrayBuffer()); if (r.ok) fs.writeFileSync(path.join(OUT, "portrait.jpg"), buf); return { status: r.status, bytes: buf.length, error: r.ok ? "" : buf.toString().slice(0, 200) }; });
      if (v.portrait.status === 200) {
        const b64 = fs.readFileSync(path.join(OUT, "portrait.jpg")).toString("base64");
        const photos = await page.evaluate(async (b) => {
          const img = new Image(); img.src = "data:image/jpeg;base64," + b; await img.decode();
          const make = (side, q, seed, crop, amp) => { const sw = img.width * crop, sh = img.height; const k = side / Math.max(sw, sh); const w = Math.round(sw * k), h = Math.round(sh * k); const c = document.createElement("canvas"); c.width = w; c.height = h; const g = c.getContext("2d"); g.drawImage(img, (img.width - sw) / 2, 0, sw, sh, 0, 0, w, h); const d = g.getImageData(0, 0, w, h); let s = seed; for (let i = 0; i < d.data.length; i += 4) { s = (s * 1103515245 + 12345) & 0x7fffffff; const n = (s % (2 * (amp || 6) + 1)) - (amp || 6); d.data[i] += n; d.data[i + 1] += n; d.data[i + 2] += n; } g.putImageData(d, 0, 0); return c.toDataURL("image/jpeg", q); };
          return { old: [1, 2, 3].map((x) => make(500, 0.86, x, 0.75)), now: [1, 2, 3].map((x) => make(448, 0.8, x, 0.75)), heavy: [1, 2, 3].map((x) => make(500, 0.9, x, 0.75, 24)) };
        }, b64);
        v.kb = { "1.10": photos.old.map((u) => Math.round(u.length * 0.75 / 1024)), "1.11": photos.now.map((u) => Math.round(u.length * 0.75 / 1024)), heavy: photos.heavy.map((u) => Math.round(u.length * 0.75 / 1024)) };
        photos.heavy.forEach((u, k) => fs.writeFileSync(path.join(OUT, "photo-" + (k + 1) + ".jpg"), Buffer.from(u.split(",")[1], "base64"))); // phone-weight photos into the app
        // The stylist with three photos of the size 1.10 sent (his report: "no connection") and of the size 1.11 sends, straight from the page.
        for (const [name, list] of [["1.10", photos.old], ["1.11", photos.now], ["heavy", photos.heavy]]) {
          v["stylist " + name] = await page.evaluate(async ([w, code, l]) => { const t = Date.now(); try { const r = await fetch(w + "/stylist", { method: "POST", headers: { "Content-Type": "text/plain" }, body: JSON.stringify({ code, photos: l }) }); const j = await r.json().catch(() => null); return { status: r.status, ms: Date.now() - t, model: j && j.model, error: j && j.error, summary: j && j.summary }; } catch (e) { return { failed: String(e), ms: Date.now() - t }; } }, [WORKER, tok, list]);
        }
        // The app: three photos in, the stylist reads them by itself
        await page.evaluate(() => { S.screen = "start"; S.tryon = null; render(); });
        await page.click('header [data-act="profile"]'); await page.waitForSelector("#stylist");
        await page.setInputFiles("#photo-in", [1, 2, 3].map((k) => path.join(OUT, "photo-" + k + ".jpg"))); await page.waitForTimeout(1500);
        v.photos = await page.evaluate(() => PHOTOS.map((x) => x.w + "x" + x.h + " " + Math.round(x.url.length * 0.75 / 1024) + "KB"));
        const t1 = Date.now();
        await page.waitForFunction(() => !S.stylistBusy && (STYLIST || S.stylistErr), null, { timeout: 80000 });
        v.stylist = await page.evaluate(() => (STYLIST ? { model: STYLIST.model, ms: STYLIST.ms, summary: STYLIST.summary, best: STYLIST.best_colours, less: STYLIST.avoid_colours, lookFor: STYLIST.look_for, avoid: STYLIST.avoid } : { error: S.stylistErr }));
        v.stylist.wallMs = Date.now() - t1;
        await page.evaluate(() => { const a = document.getElementById("stylist"); if (a) a.scrollIntoView(); }); await page.screenshot({ path: path.join(OUT, "v111-stylist.png") });
        // On me: each card drawn on the photo, the next two ahead
        await page.click('[data-act="profile-back"]'); await page.waitForTimeout(300);
        await page.click('[data-act="onme"][data-v="1"]'); await page.waitForTimeout(200);
        await page.screenshot({ path: path.join(OUT, "v111-start.png") });
        await page.evaluate(() => { Q.type = "Blazers"; Q.styles = []; Q.text = ""; Q.mode = "style"; save("query", Q); startRound(); });
        await page.waitForSelector("#card", { timeout: 20000 });
        v.cards = [];
        for (let n = 0; n < 6; n++) {
          const t2 = Date.now();
          await page.waitForFunction(() => { const r = S.current && TRY.get(tryKey(S.current)); return r && r.state !== "busy"; }, null, { timeout: 70000 }).catch(() => {});
          const c = await page.evaluate(() => { const r = TRY.get(tryKey(S.current)) || {}; return { piece: S.current.store + " | " + S.current.title, state: r.state || "none", ms: r.ms, err: r.err || "" }; });
          c.waitedMs = Date.now() - t2;
          if (c.state === "ok" && n < 3) {
            const b = await page.evaluate(async () => { const r = TRY.get(tryKey(S.current)); const u = new Uint8Array(await r.blob.arrayBuffer()); let x = ""; for (let i = 0; i < u.length; i += 0x8000) x += String.fromCharCode.apply(null, u.subarray(i, i + 0x8000)); return btoa(x); });
            fs.writeFileSync(path.join(OUT, "onme-" + (n + 1) + ".jpg"), Buffer.from(b, "base64"));
            const src = await page.evaluate(() => S.current.images[0]);
            try { const r = await fetch(src + (src.includes("?") ? "&" : "?") + "width=500&height=500"); if (r.ok) fs.writeFileSync(path.join(OUT, "onme-" + (n + 1) + "-piece.jpg"), Buffer.from(await r.arrayBuffer())); } catch (e) {}
          }
          if (n === 0) await page.screenshot({ path: path.join(OUT, "v111-card.png") });
          if (n === 1 && c.state === "ok") { await page.click('[data-act="save"]'); await page.waitForTimeout(500); c.looks = await page.evaluate(() => LOOKS.length); }
          v.cards.push(c);
          await page.keyboard.press("ArrowLeft"); await page.waitForTimeout(1500); // a look at each card
        }
        v.onMe = await page.evaluate(() => askSnapshot().split("\n").find((l) => l.startsWith("ON ME:")));
      }
      log("1.11", v);
    } catch (e) { R.app.v111 = Object.assign(R.app.v111 || {}, { error: String((e && e.message) || e) }); }
  }
  /* ---------- 6d. 1.12: the closet. A store's photo of a shirt as "a piece", the made-up man (/portrait) as "what
     I'm wearing"; then the piece found in the catalog and in the stores' own search. ---------- */
  if (first) {
    try {
      const v = (R.app.v112 = {});
      const shirt = await page.evaluate(() => loadTypes(["Shirts"]).then(() => { const p = CAT.lists.Shirts.find((x) => /oxford/i.test(x.title) && x.images && x.images.length) || CAT.lists.Shirts[0]; return { src: p.images[0], title: p.store + " | " + p.title }; }));
      v.pieceSource = shirt.title;
      const r = await fetch(shirt.src + (shirt.src.includes("?") ? "&" : "?") + "width=900");
      fs.writeFileSync(path.join(OUT, "closet-piece.jpg"), Buffer.from(await r.arrayBuffer()));
      if (!fs.existsSync(path.join(OUT, "portrait.jpg"))) { const q = await fetch(WORKER + "/portrait?code=" + encodeURIComponent(tok)); if (q.ok) fs.writeFileSync(path.join(OUT, "portrait.jpg"), Buffer.from(await q.arrayBuffer())); }
      await page.evaluate(() => { S.screen = "hub"; S.stack = []; S.tryon = null; S.sheet = false; render(); });
      await page.click('.idx [data-act="closet"]'); await page.waitForTimeout(400);
      const add = async (mode, file) => {
        const t = Date.now();
        await page.evaluate((m) => { CLOSET_IN.dataset.mode = m; }, mode);
        await page.setInputFiles("#closet-in", file);
        // 1.24: a piece's photos are collected first; Done reads them
        if (mode === "piece") { await page.waitForFunction(() => S.cadd && S.cadd.state === "collect" && (S.cadd.shots || []).length && !S.cadd.busy, null, { timeout: 15000 }); await page.click('[data-act="cadd-read"]'); }
        await page.waitForFunction(() => S.cadd && S.cadd.state === "review", null, { timeout: 70000 });
        const res = await page.evaluate(() => ({ model: S.cadd.model, ms: S.cadd.ms, err: S.cadd.err || "", items: S.cadd.items.map((x) => [x.name, x.type, x.kind, x.colour, x.fabric, x.brand, x.formality, x.box ? x.box.join(",") : "-"].join(" | ")) }));
        res.wallMs = Date.now() - t;
        await page.screenshot({ path: path.join(OUT, "v112-review-" + mode + ".png") });
        await page.click('[data-act="closet-save"]'); await page.waitForTimeout(1200);
        return res;
      };
      v.piece = await add("piece", path.join(OUT, "closet-piece.jpg"));
      if (fs.existsSync(path.join(OUT, "portrait.jpg"))) v.worn = await add("worn", path.join(OUT, "portrait.jpg"));
      v.closet = await page.evaluate(() => ({ n: CLOSET.length, groups: closetSummary(), photos: CLOSET.reduce((a, x) => a + (x.photos || 0), 0) }));
      v.idbPhotos = await page.evaluate(() => IDB.keys().then((k) => k.length));
      await page.screenshot({ path: path.join(OUT, "v112-closet.png") });
      // find the shirt
      const sid = await page.evaluate(() => (CLOSET.find((x) => x.type === "Shirts") || CLOSET[CLOSET.length - 1]).id);
      await page.click(`[data-act="closet-open"][data-v="${sid}"]`); await page.waitForSelector("#ci-t");
      v.sheetPhotos = await page.locator(".ci-pics img").count();
      // 1.17: more photos of a piece, two at once; photos that aren't labels mustn't change its brand
      try {
        const before = await page.evaluate((id) => { const it = CLOSET.find((x) => x.id === id); return { photos: it.photos, brand: it.brand, size: it.size, fabric: it.fabric }; }, sid);
        const more = [path.join(OUT, "closet-piece.jpg")].concat(fs.existsSync(path.join(OUT, "portrait.jpg")) ? [path.join(OUT, "portrait.jpg")] : []);
        await page.evaluate(() => { CLOSET_IN.dataset.mode = "more"; CLOSET_IN.multiple = true; });
        const t17 = Date.now();
        await page.setInputFiles("#closet-in", more);
        await page.waitForFunction((n) => !S.cbusy && (CLOSET.find((x) => x.id === S.citem) || {}).photos >= n, before.photos + more.length, { timeout: 70000 }).catch(() => {});
        await page.waitForTimeout(400);
        v.more = Object.assign({ before, files: more.length, ms: Date.now() - t17 }, await page.evaluate((id) => { const it = CLOSET.find((x) => x.id === id); return { photos: it.photos, brand: it.brand, size: it.size, fabric: it.fabric, claude: it.claude, strip: document.querySelectorAll(".ci-pics .web-ph").length, stripH: Math.round((document.querySelector(".ci-pics") || { getBoundingClientRect: () => ({ height: 0 }) }).getBoundingClientRect().height) }; }, sid));
        await page.screenshot({ path: path.join(OUT, "v117-more.png") });
      } catch (e) { v.more = { err: String(e).slice(0, 200) }; }
      // ...and a label photo (drawn here) is read and fills the piece in
      v.labelRead = await page.evaluate(async (id) => {
        const c = document.createElement("canvas"); c.width = 700; c.height = 900; const g = c.getContext("2d"); g.fillStyle = "#f4f1ea"; g.fillRect(0, 0, 700, 900); g.fillStyle = "#111"; g.textAlign = "center";
        g.font = "bold 64px serif"; g.fillText("HACKETT", 350, 190); g.font = "34px serif"; g.fillText("LONDON", 350, 240); g.font = "40px sans-serif"; g.fillText("SIZE M", 350, 360); g.fillText("100% COTTON", 350, 450); g.fillText("MADE IN PORTUGAL", 350, 540); g.font = "28px sans-serif"; g.fillText("MACHINE WASH 30°", 350, 640);
        const f = new File([await new Promise((r) => c.toBlob(r, "image/jpeg", 0.9))], "label.jpg", { type: "image/jpeg" });
        const it = CLOSET.find((x) => x.id === id), t = Date.now();
        try { await closetAddPhotos(it, [f]); } catch (e) { return { err: e.message }; }
        return { ms: Date.now() - t, photos: it.photos, brand: it.brand, size: it.size, fabric: it.fabric, notes: it.notes, labels: it.labels, waiting: (it.newPh || []).length };
      }, sid);
      const t3 = Date.now();
      await page.evaluate(() => ACTIONS["closet-find"]());
      await page.waitForFunction(() => S.cfound && S.cfound.state === "done", null, { timeout: 45000 });
      v.find = await page.evaluate(() => ({ catalog: S.cfound.cat.map((p) => p.store + " | " + p.title).slice(0, 4), stores: S.cfound.web.map((p) => p.store + " | " + p.title).slice(0, 4), searched: S.cfound.searched, err: S.cfound.err || "" }));
      v.find.wallMs = Date.now() - t3;
      await page.screenshot({ path: path.join(OUT, "v112-find.png") });
      if (v.find.catalog.length) { await page.click('[data-act="closet-link"][data-from="cat"][data-v="0"]'); await page.waitForTimeout(300); v.linked = await page.evaluate((id) => (CLOSET.find((x) => x.id === id).match || {}).title, sid); }
      await page.click('[data-act="closet-close"]').catch(() => {});
      v.report = await page.evaluate(() => askSnapshot().split("\n").find((l) => l.startsWith("CLOSET:")));
      log("1.12", v);
      // 1.18: Looks from the closet, put together by the AI stylist on the server
      try {
        const x = (R.app.v118 = {});
        await page.evaluate(() => { S.citem = null; S.cfound = null; S.screen = "hub"; S.stack = []; render(); });
        // 1.30: only pieces with a photo go in a look; the test's pieces get theirs later, so here (and in 1.21-1.23) they count as having one
        x.withoutPhotos = await page.evaluate(() => { const n = lookPieces().length; window.realHasPic = hasPic; window.hasPic = () => true; return n + " of " + lookPieces().length + " could be worn without counting photos"; });
        x.home = await page.evaluate(() => [...document.querySelectorAll(".idx li")].map((li) => li.innerText.replace("\n", ": ")) || [...document.querySelectorAll(".idx b")].map((b) => b.innerText));
        const t8 = Date.now();
        await page.click('.idx [data-act="outfits"]');
        await page.waitForFunction(() => S.looks && S.looks.state === "done", null, { timeout: 75000 }).catch(() => {});
        x.looks = await page.evaluate(() => S.looks ? { state: S.looks.state, src: S.looks.src, model: S.looks.model, err: S.looks.err, ms: S.looks.ms, list: S.looks.list.map((l) => ({ title: l.title, why: l.why, pieces: l.ids.map((id) => (CLOSET.find((y) => y.id === id) || {}).name), ok: lookOk(l.ids) })) } : null);
        x.wallMs = Date.now() - t8;
        x.collages = await page.locator(".look-col").count();
        await page.screenshot({ path: path.join(OUT, "v118-looks.png"), fullPage: true });
        if (x.looks && x.looks.list.length) { await page.click('[data-act="lk-love"][data-v="0"]'); await page.waitForTimeout(300); x.saved = await page.evaluate(() => OUTFITS.saved.length); }
        await page.click('[data-act="hub"]'); await page.waitForTimeout(300);
        x.homeAfter = await page.evaluate(() => (document.querySelector('.idx [data-act="outfits"] small') || {}).innerText);
        await page.screenshot({ path: path.join(OUT, "v118-home.png"), fullPage: true });
        await page.click('.idx [data-act="closet"]'); await page.waitForTimeout(800);
        await page.screenshot({ path: path.join(OUT, "v118-closet.png"), fullPage: true });
        log("1.18", x);
      } catch (e) { R.app.v118 = Object.assign(R.app.v118 || {}, { err: String(e).slice(0, 300) }); }
      // 1.19: studio photos for the pieces with no shop photo, from the "what I'm wearing" crops (the real image model)
      try {
        const x = (R.app.v119 = { made: [] });
        // 1.27: a studio photo only once Claude has looked for the shop's photo (here: as if it found none); the 9B model
        // is about 1,500 of the day's 10,000 free neurons, so one drawing here (plus its check), the queue none
        await page.evaluate(() => { for (const it of CLOSET) if (!it.claude) closetUpdate(it.id, { claude: "done" }); });
        const worn = await page.evaluate(() => CLOSET.filter((it) => it.type !== "Shirts" && studioWanted(it)).sort((a, b) => (b.type === "Shoes") - (a.type === "Shoes")).map((it) => it.id));   // shoes: one shoe, from the side (1.30)
        x.wanted = worn.length;
        for (const id of worn.slice(0, 1)) {
          const t9 = Date.now();
          const r = await page.evaluate(async (id) => { const it = CLOSET.find((y) => y.id === id); try { await studioMake(Object.assign(it, { studioManual: true })); } catch (e) { return { err: e.message, check: S.studioCheck }; }
            const cur = CLOSET.find((y) => y.id === id), b = await IDB.get(cKey(cur, cur.studio));
            const url = await new Promise((ok) => { const f = new FileReader(); f.onload = () => ok(f.result); f.readAsDataURL(b); });
            const img = new Image(); img.src = url; await img.decode();
            return { name: cur.name, studio: cur.studio, cover: coverN(cur), check: S.studioCheck, bytes: b.size, w: img.naturalWidth, h: img.naturalHeight, url }; }, id);
          if (r.url) { fs.writeFileSync(path.join(OUT, "v119-studio-" + x.made.length + ".jpg"), Buffer.from(r.url.split(",")[1], "base64")); delete r.url; }
          x.made.push(Object.assign(r, { wallMs: Date.now() - t9 }));
        }
        // the rest by themselves, as the app does when the closet opens
        await page.evaluate(() => { save("studio-day", { d: dayKey(), n: STUDIO_DAY }); localStorage.setItem("clothes:studio-auto", JSON.stringify("on")); studioQueue(); });
        await page.waitForTimeout(500);
        await page.waitForFunction(() => !STUDIO_RUN, null, { timeout: 120000 }).catch(() => {});
        x.after = await page.evaluate(() => CLOSET.map((it) => ({ name: it.name, studio: it.studio == null ? null : it.studio, cover: coverN(it), err: it.studioErr || "" })));
        await page.evaluate(() => localStorage.setItem("clothes:studio-auto", JSON.stringify("off")));
        await page.waitForTimeout(800);
        await page.screenshot({ path: path.join(OUT, "v119-closet.png"), fullPage: true });
        if (!x.made.length || x.made.some((m) => m.err)) { AIR.drop("studio"); AIR.drop("studio-check"); }   // not right: drawn again the next time
        log("1.19", x);
      } catch (e) { R.app.v119 = Object.assign(R.app.v119 || {}, { err: String(e).slice(0, 300) }); }
      // 1.30: cut-outs, the real Cloudflare Images: the store's photo of a piece comes out whole; the made-up man's photo is refused (a person)
      try {
        const x = (R.app.v130 = {});
        for (const [name, file, type] of [["piece", "closet-piece.jpg", "Shirts"], ["person", "portrait.jpg", "Coats"]]) {   // the piece is a shirt: called a coat, it was refused for that
          if (!fs.existsSync(path.join(OUT, file))) { x[name] = "no photo"; continue; }
          const src = "data:image/jpeg;base64," + fs.readFileSync(path.join(OUT, file)).toString("base64");
          const r = await page.evaluate(async ({ src, type }) => {
            const it = { id: "livecut", photos: 1, name: "a piece", type, kind: "", colour: "" };
            try {
              const b = await (await fetch(src)).blob(); await IDB.put(cKey(it, 0), b);
              const t = Date.now(), c = await cutFetch(b), ms = Date.now() - t, tidy = await cutTidy(c);
              const im = await createImageBitmap(c), cv = document.createElement("canvas"); cv.width = im.width; cv.height = im.height; const g = cv.getContext("2d"); g.drawImage(im, 0, 0);
              const d = g.getImageData(0, 0, im.width, im.height).data; let clear = 0; for (let i = 3; i < d.length; i += 4) if (d[i] < 20) clear++;
              const check = tidy ? await studioCheck(it, tidy, 0) : null;
              const url = tidy ? await new Promise((ok) => { const f = new FileReader(); f.onload = () => ok(f.result); f.readAsDataURL(tidy); }) : "";
              return { ms, type: c.type, size: im.width + "x" + im.height, clear: +(clear / (d.length / 4)).toFixed(2), whole: !!tidy, check, url };
            } catch (e) { return { err: e.message }; } finally { await IDB.del(cKey(it, 0)); }
          }, { src, type });
          if (r.url) fs.writeFileSync(path.join(OUT, "v130-cut-" + name + ".jpg"), Buffer.from(r.url.split(",")[1], "base64"));
          delete r.url; x[name] = r;
        }
        x.closet = await page.evaluate(() => CLOSET.map((it) => it.name + ": " + coverKind(it) + (realHasPic(it) ? "" : " (not offered)")));
        x.err = await page.evaluate(() => S.cutErr || "");
        log("1.30", x);
      } catch (e) { R.app.v130 = Object.assign(R.app.v130 || {}, { err: String(e).slice(0, 300) }); }
      // 1.21: Home is today: a look for the day's weather (Open-Meteo, Tel Aviv) from the real /outfits, Wear this, What's missing
      try {
        const x = (R.app.v121 = {});
        await page.evaluate(() => { localStorage.setItem("clothes:place", JSON.stringify({ name: "Tel Aviv", lat: 32.081, lon: 34.781, by: "city" })); PLACE = load("place", null); TODAY = null; S.wx = null; S.citem = null; S.cfound = null; S.screen = "hub"; S.stack = []; render(); });
        const sent = [];
        const onReq = (rq) => { if (rq.url().startsWith(WORKER) && new URL(rq.url()).pathname === "/outfits") { try { const b = JSON.parse(rq.postData() || "{}"); sent.push({ weather: b.weather, count: b.count, pieces: (b.pieces || []).length }); } catch (e) {} } };
        page.on("request", onReq);
        const t10 = Date.now();
        await page.evaluate(() => todayCompose(false));
        await page.waitForFunction(() => !S.todayBusy, null, { timeout: 90000 }).catch(() => {});
        x.ms = Date.now() - t10; x.sent = sent; page.off("request", onReq);
        await page.waitForTimeout(800);
        x.today = await page.evaluate(() => ({ wxLine: (document.querySelector(".td-wx") || {}).innerText, wxErr: S.wxErr || "", day: S.wx ? wxDay(S.wx) : null, src: TODAY && TODAY.src, model: TODAY && TODAY.model, err: S.todayErr || "",
          looks: TODAY ? TODAY.looks.map((l) => ({ title: l.title, why: l.why, pieces: l.ids.map((id) => (CLOSET.find((y) => y.id === id) || {}).name) })) : [], plate: document.querySelectorAll(".plate img, .plate i").length }));
        await page.screenshot({ path: path.join(OUT, "v121-home.png"), fullPage: true });
        if (await page.locator('[data-act="td-wear"]').count()) { await page.click('[data-act="td-wear"]'); await page.waitForTimeout(200); x.worn = await page.evaluate(() => WORN.map((w) => w.title)); await page.click('[data-act="td-undo"]'); }
        await page.click('.idx [data-act="missing"]'); await page.waitForTimeout(500);
        x.missing = await page.evaluate(() => gapsList().map((g) => g.st.name + ": " + g.looks + " looks. " + g.why));
        await page.screenshot({ path: path.join(OUT, "v121-missing.png"), fullPage: true });
        await page.click('[data-act="hub"]'); await page.waitForTimeout(300);
        log("1.21", x);
      } catch (e) { R.app.v121 = Object.assign(R.app.v121 || {}, { err: String(e).slice(0, 300) }); }
      // 1.22: Inspiration: the portrait read as a look you like (the real /closet, mode "inspo"), matched to the closet
      try {
        const x = (R.app.v122 = {});
        if (fs.existsSync(path.join(OUT, "portrait.jpg"))) {
          await page.evaluate(() => { S.citem = null; S.screen = "inspo"; S.stack = ["hub"]; render(); });
          const t11 = Date.now();
          await page.setInputFiles("#inspo-in", path.join(OUT, "portrait.jpg"));
          await page.waitForTimeout(300);
          await page.waitForFunction(() => !S.inspoBusy, null, { timeout: 75000 }).catch(() => {});
          x.ms = Date.now() - t11;
          x.read = await page.evaluate(() => INSPO[0] ? { title: INSPO[0].title, words: INSPO[0].words, palette: INSPO[0].palette, match: inspoMatch(INSPO[0]).map((r) => r.p.name + " | " + r.p.type + " -> " + (r.it ? r.how + ": " + r.it.name : "missing")) } : null);
          x.toast = await page.evaluate(() => (S.toast && S.toast.text) || "");
          await page.waitForTimeout(700);
          await page.screenshot({ path: path.join(OUT, "v122-inspo.png"), fullPage: true });
          x.missingTop = await page.evaluate(() => gapsList().slice(0, 3).map((g) => g.st.name + ": " + g.why));
          await page.evaluate(() => { S.screen = "hub"; S.stack = []; render(); });
        } else x.skipped = "no portrait";
        log("1.22", x);
      } catch (e) { R.app.v122 = Object.assign(R.app.v122 || {}, { err: String(e).slice(0, 300) }); }
      // 1.23: Packing: two trips with the real Open-Meteo (the forecast for one soon, last year's archive for one far away)
      try {
        const x = (R.app.v123 = {});
        const ds = (n) => { const t = new Date(); t.setDate(t.getDate() + n); return t.getFullYear() + "-" + String(t.getMonth() + 1).padStart(2, "0") + "-" + String(t.getDate()).padStart(2, "0"); };
        for (const [k, a, b, f] of [["soon", 2, 5, ["City", "Evening"]], ["far", 60, 63, ["Beach"]]]) {
          const t12 = Date.now();
          const r = await page.evaluate(async ([a, b, f]) => { await tripMake({ place: { name: "Lisbon", lat: 38.717, lon: -9.133 }, from: a, to: b, for: f });
            const tr = TRIPS[0]; return tr ? { wxSrc: tr.wxSrc, days: (tr.days || []).map((d) => d.date.slice(5) + " " + Math.round(d.min) + "-" + Math.round(d.max) + " rain " + d.rain), packed: tr.ids.map((id) => (CLOSET.find((y) => y.id === id) || {}).name), looks: (tr.dayLooks || []).map((l) => l.ids.length), miss: (tr.miss || []).map((m) => m.k), err: (S.trip && S.trip.err) || "" } : { err: (S.trip && S.trip.err) || "no trip" }; }, [ds(a), ds(b), f]);
          x[k] = Object.assign(r, { ms: Date.now() - t12 });
        }
        await page.evaluate(() => { S.screen = "packing"; S.stack = ["hub"]; S.tripId = TRIPS[1] && TRIPS[1].id; render(); });
        await page.waitForTimeout(600);
        await page.screenshot({ path: path.join(OUT, "v123-trip.png"), fullPage: true });
        await page.evaluate(() => { S.screen = "hub"; S.stack = []; S.tripId = null; render(); });
        log("1.23", x);
      } catch (e) { R.app.v123 = Object.assign(R.app.v123 || {}, { err: String(e).slice(0, 300) }); }
      // 1.24: a piece's photos read together as one contact sheet (the real /closet, mode "quick"): its photos and a drawn size label
      try {
        const x = (R.app.v124 = {});
        x.r = await page.evaluate(async () => {
          const it = CLOSET.find((y) => (y.photos || 0) >= 1 && !(y.web || []).includes(0)) || CLOSET[0]; const urls = [];
          for (let n = 0; n < Math.min(2, it.photos || 0); n++) { const b = await IDB.get(cKey(it, n)); if (b) urls.push(await new Promise((ok) => { const fr = new FileReader(); fr.onload = () => ok(fr.result); fr.readAsDataURL(b); })); }
          const c = document.createElement("canvas"); c.width = 600; c.height = 420; const g = c.getContext("2d"); g.fillStyle = "#151515"; g.fillRect(0, 0, 600, 420); g.fillStyle = "#fff";
          g.font = "bold 96px sans-serif"; g.fillText("NIKE", 170, 150); g.font = "44px sans-serif"; g.fillText("S     P     CH", 160, 250); g.font = "26px sans-serif"; g.fillText("MADE IN VIETNAM", 180, 330);
          urls.push(c.toDataURL("image/jpeg", 0.92));
          const t0 = Date.now(); const r = await quickRead(urls);
          return { piece: it.name, photos: urls.length, ms: Date.now() - t0, read: r.piece, best: r.best, labels: r.labels, model: r.model };
        });
        log("1.24", x);
      } catch (e) { R.app.v124 = Object.assign(R.app.v124 || {}, { err: String(e).slice(0, 300) }); }
      // 1.13: Claude's update for the shirt (with two store photos, in through /img), a try-on of it, the cloud backup and back
      const w = (R.app.v113 = {});
      w.screenStart = await page.evaluate(() => S.screen + (S.citem ? " + piece" : ""));
      w.task = await page.evaluate(async () => { const t = await claudeTask(); const l = t ? JSON.parse(t.split("PIECES: ")[1]) : []; return { pending: claudePending().length, inReport: l.length, withPhoto: l.filter((x) => x.photo).length, morePhotos: l.reduce((n, x) => n + (x.more_photos || []).length, 0), kb: Math.round(t.length / 1024) }; });
      // photos as Claude finds them on the web: a sneaker retailer's image server (as in the first real update) and a store's
      const urls = ["https://images.laced.com/products/11c39876-db31-4d2e-92b1-b26381496225.jpg?fm=jpg&fit=max&w=1200&q=80", "https://images.laced.com/products/f0ce63e8-54f2-4cdf-a67f-4e8bd3b6427b.jpg?fm=jpg&fit=max&w=1200&q=80", "https://images.laced.com/products/8a48b31c-5b68-4eaf-a36a-9784c3085500.jpg?width=1200"].concat(await page.evaluate(() => CAT.lists.Shirts.filter((p) => p.images && p.images.length > 1).slice(3, 4).flatMap((p) => p.images.slice(0, 1))));
      w.update = await page.evaluate(async ([id, photos]) => { await claudePaste(JSON.stringify({ kind: "drape-closet-update", person: person().name, items: [{ id, set: { model: "Test model 1", brand: "Test brand" }, info: "From the live test.", photos }] })); const before = CLOSET.find((x) => x.id === id).photos; await claudeApply(); const it = CLOSET.find((x) => x.id === id); return { before, after: it.photos, web: it.web, webShown: (it.webPhotos || []).length, webErr: it.webErr || "", model: it.model, last: S.lastUpdate }; }, [sid, urls]);
      // Claude's update through the inbox (the live test's own inbox): put by GitHub's sign-in, picked up and applied by the app
      const pname = await page.evaluate(() => person().name);
      const put = await fetch(WORKER + "/inbox?person=" + encodeURIComponent(pname), { method: "PUT", headers: { "X-Drape-Code": tok, "Content-Type": "application/json" }, body: JSON.stringify({ kind: "drape-closet-update", person: pname, items: [{ id: sid, set: { model: "Inbox model 2" }, info: "Came in through the inbox." }] }) });
      w.inbox = { put: put.status + " " + (await put.text()).slice(0, 80) };
      // KV can show an earlier read for up to 30 s at the edge: look again every 10 s, for up to 80 s
      const ti = Date.now();
      for (let k = 0; k < 8; k++) {
        await page.evaluate(() => checkInbox(true));
        if (await page.waitForFunction((id) => (CLOSET.find((x) => x.id === id) || {}).model === "Inbox model 2", sid, { timeout: 10000 }).then(() => true, () => false)) break;
      }
      w.inbox.ms = Date.now() - ti;
      w.inbox.applied = await page.evaluate((id) => (CLOSET.find((x) => x.id === id) || {}).model, sid);
      w.inbox.err = await page.evaluate(() => S.inboxErr || "");
      const left = await fetch(WORKER + "/inbox?person=" + encodeURIComponent(pname), { headers: { "X-Drape-Code": tok } });
      w.inbox.leftAfter = (await left.json()).updates.length;
      // the steps before (1.21–1.24) may have left it on another screen: open the closet as he would
      w.screenBefore = await page.evaluate(() => S.screen + (S.citem ? " + piece" : ""));
      await page.evaluate(() => { if (S.citem) ACTIONS["closet-close"](); if (S.screen !== "closet") openScreen("closet"); }); await page.waitForTimeout(400);
      await page.click(`[data-act="closet-open"][data-v="${sid}"]`); await page.waitForSelector("#ci-t"); await page.waitForTimeout(3000);
      w.sheetPhotos = await page.locator(".ci-pics:not(.web) img").count();
      w.webShownLoaded = await page.evaluate(() => [...document.querySelectorAll(".pc-gal img, .pc-web img")].map((i) => i.naturalWidth));
      w.mainPhoto = await page.evaluate((id) => { const it = CLOSET.find((x) => x.id === id); return { cover: coverN(it), web: it.web, photos: it.photos }; }, sid);
      w.aboutAboveFields = await page.evaluate(() => { const a = document.querySelector(".about-it"), f = document.querySelector("details.pc-edit"); return !!a && !!f && a.getBoundingClientRect().top < f.getBoundingClientRect().top; });
      await page.screenshot({ path: path.join(OUT, "v113-piece.png") });
      if (await page.locator('[data-act="closet-tryon"]').count()) {
        const t4 = Date.now(); await page.click('[data-act="closet-tryon"]');
        await page.waitForFunction(() => S.tryon && S.tryon.state !== "busy", null, { timeout: 70000 });
        w.tryon = await page.evaluate(() => ({ state: S.tryon.state, ms: S.tryon.ms, err: S.tryon.err || "" })); w.tryon.wallMs = Date.now() - t4;
        if (w.tryon.state === "ok") { const b = await page.evaluate(async () => { const u = new Uint8Array(await S.tryon.blob.arrayBuffer()); let x = ""; for (let i = 0; i < u.length; i += 0x8000) x += String.fromCharCode.apply(null, u.subarray(i, i + 0x8000)); return btoa(x); }); fs.writeFileSync(path.join(OUT, "closet-tryon.jpg"), Buffer.from(b, "base64")); }
        await page.screenshot({ path: path.join(OUT, "v113-tryon.png") });
        await page.click('[data-act="tryon-close"]').catch(() => {});
      } else { w.tryon = "no button (no photo of the person)"; await page.click('[data-act="closet-close"]').catch(() => {}); }
      await page.evaluate(() => { S.screen = "closet"; S.citem = null; render(); });
      const t5 = Date.now(); await page.click('[data-act="cloud-now"]');
      await page.waitForFunction(() => !S.cloudBusy && (CLOUD.at > 0 || CLOUD.err), null, { timeout: 60000 });
      w.backup = await page.evaluate(() => ({ line: cloudLine(), bytes: CLOUD.bytes, err: CLOUD.err })); w.backup.ms = Date.now() - t5;
      const n0 = await page.evaluate(() => [CLOSET.length, CLOSET.reduce((a, x) => a + (x.photos || 0), 0)]);
      await page.evaluate(async () => { for (const k of await IDB.keys()) await IDB.del(k); CLOSET = []; save("closet", CLOSET); S.cimg = {}; render(); });
      await page.click('[data-act="cloud-list"]'); await page.waitForFunction(() => S.cloudList && S.cloudList.state === "done", null, { timeout: 20000 });
      w.list = await page.evaluate(() => S.cloudList);
      if (w.list.list && w.list.list.length) { await page.click('[data-act="cloud-restore"][data-v="latest"]'); await page.waitForFunction(() => CLOSET.length > 0 || (S.cloudList && S.cloudList.err), null, { timeout: 30000 }); await page.waitForTimeout(800); }
      w.restored = { before: n0, after: await page.evaluate(() => [CLOSET.length, CLOSET.reduce((a, x) => a + (x.photos || 0), 0)]), idb: await page.evaluate(() => IDB.keys().then((k) => k.length)) };
      await page.screenshot({ path: path.join(OUT, "v113-closet.png") });
      log("1.13", w);
    } catch (e) { R.app.v112 = Object.assign(R.app.v112 || {}, { error: String((e && e.message) || e) }); }
  }
  /* ---------- 7. the deployed app (GitHub Pages) with the catalog from its branch ---------- */
  if (process.env.SITE) {
    try {
      const pg = await browser.newPage({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true });
      const cat = [];
      pg.on("response", async (r) => { if (r.url().includes("raw.githubusercontent.com")) { let n = 0; try { n = (await r.body()).length; } catch (e) {} cat.push({ file: r.url().split("/catalog/")[1], status: r.status(), bytes: n }); } });
      pg.on("pageerror", (e) => R.app.errors.push("deployed pageerror: " + e.message));
      await pg.goto(process.env.SITE + "?t=" + Date.now());
      await pg.evaluate(() => { localStorage.clear(); localStorage.setItem("clothes:query", JSON.stringify({ type: "Suits", styles: ["Tailored"], text: "", mode: "style" })); });
      await pg.reload(); await pg.waitForTimeout(800);
      const ver = await pg.evaluate(() => APP_VERSION);
      const home = await pg.evaluate(() => S.screen); await pg.click('.idx [data-act="discover"]'); await pg.waitForTimeout(300);
      await pg.click('[data-act="go"]'); const t1 = Date.now();
      const ok = await pg.waitForSelector("#card img.prod.ok", { timeout: 30000 }).then(() => true).catch(() => false);
      R.app.deployed = { version: ver, home, firstCardMs: ok ? Date.now() - t1 : null, base: await pg.evaluate(() => CAT_BASE), pool: await pg.evaluate(() => (S.pool || []).length), catalogFiles: cat, first: ok ? await pg.evaluate(() => S.current.store + " | " + S.current.title) : "" };
      await pg.screenshot({ path: path.join(OUT, "deployed.png") });
      log("deployed", R.app.deployed);
    } catch (e) { R.app.deployed = { error: String((e && e.message) || e) }; }
  }
  R.app.report = await page.evaluate(() => askSnapshot()).catch((e) => "report failed: " + e.message);
  fs.writeFileSync(path.join(OUT, "report.txt"), R.app.report);
  await page.screenshot({ path: path.join(OUT, "final.png") });
  await browser.close();
  server.close();
} catch (e) {
  R.crash = String((e && e.stack) || e);
  log("TEST CRASHED", R.crash);
}

/* ---------- summary ---------- */
const a = R.app || {}, reqs = a.requests || [];
const ideas = reqs.filter((r) => ["/ideas", "/products", "/more"].includes(r.kind)), imgs = reqs.filter((r) => r.kind === "/image");
const photoMs = (a.cards || []).map((c) => c.photoMs).filter((x) => x != null);
const md = [
  `# Drape live test — ${R.started}`,
  `Server: ${R.deployed} (expected ${R.expectedServer})`,
  `AI: ${AIR.line()}`,
  `Catalog: ${JSON.stringify(R.catalog)}`,
  `Catalog photos: ${(R.photosApi || []).map((i) => i.store + " w" + i.width + " " + i.status + " " + i.ms + "ms " + i.bytes + "B").join(" | ")}`,
  `API keywords: ${JSON.stringify(R.keywordsApi)}`,
  `API food: ${JSON.stringify(R.foodApi)}`,
  `Home: ${JSON.stringify(a.home)}`,
  `App first card: ${a.firstCardMs == null ? "NOT SHOWN" : a.firstCardMs + "ms"}`,
  `App searches: ${ideas.map((r) => r.kind + " " + (r.status || "fail") + " " + r.ms + "ms " + (r.count != null ? r.count + " items " : "") + (r.model || r.failed || r.error || "")).join(" | ")}`,
  `App photos: ${imgs.length} requests; ${imgs.filter((r) => r.status === 200).length} ok; models ${[...new Set(imgs.map((r) => r.model))].join(",")}; median card photo wait ${photoMs.length ? photoMs.sort((x, y) => x - y)[Math.floor(photoMs.length / 2)] + "ms" : "-"}`,
  `Cards (waited = from the previous swipe until the card was there; photo = until its photo was there):`, ...(a.cards || []).map((c) => `  ${c.n}. ${c.title} — ${c.brand || ""} at ${c.store || ""} ${c.price || ""} ${c.currency || ""} — why: ${c.why || ""} — waited ${c.waitedMs}ms — photo ${c.photoMs == null ? "FAILED " + c.photoError : c.photoMs + "ms"} — ${c.swipe}${c.boost === 10 ? " (heart variation)" : ""}`),
  `Same piece twice (any colour): ${a.samePiece && a.samePiece.length ? a.samePiece.join("; ") : "never"}`,
  `Cards that show what in your words they match: ${(a.cards || []).filter((c) => /^(Like |You asked|You named|From your words)/.test(c.why || "")).length} of ${(a.cards || []).length}`,
  `Gallery, details, zoom, saved: ${JSON.stringify(a.gallery || null)}`,
  `Shoes (first 20): ${a.shoes ? (a.shoes.error || a.shoes.kinds + " kinds; most from one maker: " + JSON.stringify(a.shoes.topMaker) + "; same model twice: " + (a.shoes.sameModel.length ? a.shoes.sameModel.join("; ") : "never")) : "-"}`,
  `About you (jackets, first 20): ${a.aboutYou ? (a.aboutYou.error || "not set: " + a.aboutYou.notSet.long + " long; short + slim: " + a.aboutYou.shortSlim.long + " long, " + a.aboutYou.shortSlim.suitYou + " that suit you — " + a.aboutYou.shortSlim.first.join(" / ")) : "-"}`,
  `New categories (Preppy): ${a.categories ? Object.entries(a.categories).map(([k, v]) => k + ": " + (v.error || v.pool + " pieces; " + v.first.slice(0, 3).join(" / "))).join(" || ") : "-"}`,
  `1.8 answered before, new search: ${a.v18 && a.v18.again ? a.v18.again.answered + " answered; " + a.v18.again.waiting + " waiting; shown again: " + (a.v18.again.shownAgain.join("; ") || "none") : JSON.stringify(a.v18 && a.v18.error)}`,
  `1.8 your words (wedding): ${a.v18 && a.v18.words ? a.v18.words.read + " — styles " + a.v18.words.styles.join(", ") + " — " + a.v18.words.first.join(" / ") : "-"}`,
  `1.8 Suits, find a style: ${JSON.stringify(a.v18 && a.v18.style)}   shop: ${JSON.stringify(a.v18 && a.v18.shop)}`,
  `1.8 my style: ${a.v18 && a.v18.brief ? "saved " + a.v18.brief.saved + " — " + a.v18.brief.text.replace(/\n/g, " / ") : "-"}`,
  `1.9 people: ${JSON.stringify(a.people || null)}`,
  `1.11 portrait: ${JSON.stringify(a.v111 && a.v111.portrait)}   photo KB: ${JSON.stringify(a.v111 && a.v111.kb)}   in the app: ${JSON.stringify(a.v111 && a.v111.photos)}`,
  `1.11 stylist straight, 3 photos of 1.10's size: ${JSON.stringify(a.v111 && a.v111["stylist 1.10"])}   of 1.11's size: ${JSON.stringify(a.v111 && a.v111["stylist 1.11"])}`,
  `1.11 stylist straight, 3 heavy photos (like the report's 80 KB): ${JSON.stringify(a.v111 && a.v111["stylist heavy"])}`,
  `1.11 stylist by itself in the app: ${JSON.stringify(a.v111 && (a.v111.stylist || a.v111.error))}`,
  `1.11 On me cards: ${JSON.stringify(a.v111 && a.v111.cards)}`,
  `1.11 ${(a.v111 && a.v111.onMe) || "ON ME: -"}`,
  `1.12 closet, a piece: ${JSON.stringify(a.v112 && a.v112.piece)}   (the store's photo of: ${a.v112 && a.v112.pieceSource})`,
  `1.12 closet, what I'm wearing: ${JSON.stringify(a.v112 && a.v112.worn)}`,
  `1.18 Looks: ${JSON.stringify(a.v118)}`,
  `1.19 studio photos: ${JSON.stringify(a.v119)}`,
  `1.30 cut-outs: ${JSON.stringify(a.v130)}`,
  `1.21 today and what's missing: ${JSON.stringify(a.v121)}`,
  `1.22 inspiration: ${JSON.stringify(a.v122)}`,
  `1.23 packing: ${JSON.stringify(a.v123)}`,
  `1.24 a piece's photos read together: ${JSON.stringify(a.v124)}`,
  `1.17 more photos of a piece: ${JSON.stringify(a.v112 && a.v112.more)}`,
  `1.17 then a label photo (drawn): ${JSON.stringify(a.v112 && a.v112.labelRead)}`,
  `1.12 closet: ${JSON.stringify(a.v112 && { closet: a.v112.closet, idbPhotos: a.v112.idbPhotos, sheetPhotos: a.v112.sheetPhotos, linked: a.v112.linked, error: a.v112.error })}`,
  `1.12 find it online: ${JSON.stringify(a.v112 && a.v112.find)}`,
  `1.13 Claude's task (by itself): ${JSON.stringify(a.v113 && a.v113.task)}   update: ${JSON.stringify(a.v113 && a.v113.update)}   sheet photos ${a.v113 && a.v113.sheetPhotos}   photos shown (width each): ${JSON.stringify(a.v113 && a.v113.webShownLoaded)}   main photo: ${JSON.stringify(a.v113 && a.v113.mainPhoto)}   About it above the fields: ${a.v113 && a.v113.aboutAboveFields}`,
  `1.14 Claude's inbox: ${JSON.stringify(a.v113 && a.v113.inbox)}   screen at 1.13: ${a.v113 && a.v113.screenStart}, before the piece: ${a.v113 && a.v113.screenBefore}`,
  `1.13 try on a closet piece: ${JSON.stringify(a.v113 && a.v113.tryon)}`,
  `1.13 cloud backup: ${JSON.stringify(a.v113 && a.v113.backup)}   list: ${JSON.stringify(a.v113 && a.v113.list)}   restored: ${JSON.stringify(a.v113 && a.v113.restored)}`,
  `Deployed app: ${JSON.stringify(a.deployed || null)}`,
  `Errors: ${(a.errors || []).join(" | ") || "none"}`,
  a.stuck ? `STUCK at start: ${JSON.stringify(a.stuck)}` : "",
  a.stuckAfter ? `STUCK after card ${a.stuckAfter.n}: ${JSON.stringify(a.stuckAfter)}` : "",
  R.crash ? `CRASH: ${R.crash}` : "",
].join("\n");
fs.writeFileSync(path.join(OUT, "summary.md"), md);
save();
console.log(md);
