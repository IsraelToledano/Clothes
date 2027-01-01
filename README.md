# Drape

A personal style finder for menswear. Tell it what you're looking for, then swipe through **real pieces from real stores** (their own photos, prices and links): right when a piece is getting closer, left when it's not right now. Hearts make the AI search for close alternatives; Save keeps pieces; "This is it" opens the piece in its store.

Completely free: no API keys and no credit card.

## Install on your phone

1. Open https://israeltoledano.github.io/Clothes/ in Safari.
2. Tap Share → **Add to Home Screen**.
3. Open it from the home screen. It runs full screen and works offline.

## How it works (v0.3)

- **Start**: pick a type of clothing, any styles, and optionally describe what you want in your own words.
- **Explore**: one idea at a time. Swipe: ← not now, → getting closer (← and → keys work too; screen readers get buttons). Not now is a gentle signal about that piece, not a ban on its style. **Save** keeps a piece in your profile, separate from buying it, and saved pieces shape future searches. A heart makes the AI write variations of that piece in the background; they come right after the next two cards.
  - With AI on, the first search asks for about 20 ideas at once (four requests in parallel). Each batch is given different kinds of garment (for shirts: oxford, linen, madras, rugby, chambray, camp collar...), so you don't get one shirt in five colours. Your own words lead the brief, and brands you name (Ralph Lauren, J.Crew, COS...) are spelled out for the AI as concrete styles. More ideas are written in the background whenever fewer than eight are left, using your latest swipes. Four "not now" in a row make it change direction. The photos of the next three cards are drawn ahead, so swiping doesn't wait.
  - With AI off, or when today's free AI allowance runs out, ideas come from a built-in sample list (`SAMPLE_IDEAS` in `index.html`).
  - Either way, a local taste model re-orders what's waiting after every vote.
- **Pick**: "This is it" asks for budget, size and shipping to Israel.
- **Shop**: opens the idea's search in stores, grouped and ordered by your budget: Google Shopping (Israel with your budget, and worldwide) and Lyst; Israel (Zara, Terminal X, Factory 54, Massimo Dutti); international stores that ship to Israel (ASOS, Amazon, END., Mr Porter, Farfetch); brands (Ralph Lauren, J.Crew); budget (Shein, AliExpress, eBay); and "See it styled" (GQ, Vogue, Pinterest, Google Images). Stores without a known search link open a Google search of that store's site.
- **Send to Claude** (the round sparkle button over every screen; drag it where you like): one tap shares a screenshot of the current screen plus a data file (app version, what's on screen, this round's votes, your taste, AI status and errors) to a Claude chat, like in Gym Bro and Skin Ritual. The access code is never included.
- **Taste profile**: what you like and dislike, recent votes and picks, and the AI connection. "Ask Claude about my style" shares a summary to the Claude app.

Everything you do is saved on the phone (`localStorage`, keys prefixed `clothes:`).

## AI server (Cloudflare Worker, free)

- **Server 1.13.0–1.13.1**: `POST /food` for Gym Buddy (the owner's workout app, same origin): a meal from up to 3 photos or from words, read by Gemma 4 into foods with grams and per-100 g kcal/protein/carbs/fat; `mode:"fix"` changes an earlier estimate, `mode:"meals"` suggests meals for what's left of the day. Photos are used for that answer only, never stored. Same access code and free allowance as Drape. 1.13.1: the app sends its food table names (`foods`) and each part comes back with the matching `key`, so nutrition comes from the table.

`worker/worker.js` runs on Cloudflare Workers AI. `wrangler.toml` is at the repo root so Cloudflare's GitHub integration deploys it, the same way as Gym Bro's push worker.

| Route | What it does | Model |
|---|---|---|
| `POST /studio` | A shop-style photo of a piece from your closet, from your own photos of it | FLUX.2 klein 4B |
| `POST /piece-look` | The real colour and cloth of a piece, read from your photos of it, for its studio photo | Gemma 4 |
| `/night`, `/night/photo`, `/night/run` | Studio photos made at night with the app closed: what waits, what's ready, make one | KV, FLUX.2 klein 9B, Gemma 4 |
| `POST /cutout` | A piece cut out of your own photo of it, on nothing | Cloudflare Images (`segment`), no neurons |
| `POST /outfits` | Looks from your closet: 4 outfits using only your pieces' ids (anything else is dropped), for an occasion and (since 1.9.0) the day's weather, learning from the looks you loved or turned down and not repeating what you wore this week | Gemma 4 26B; Llama 3.3 70B as backup |
| `POST /ideas` | Writes new ideas from the brief, today's swipes and long-term taste | Gemma 4 26B (`@cf/google/gemma-4-26b-a4b-it`); Llama 3.3 70B as backup |
| `GET /diag` | One tiny test call per model with Cloudflare's exact answer ("Run a quick AI check" in the app; the result goes into the Drape report) | all three |
| `GET /image` | Draws a product photo for one idea (the garment alone on an invisible mannequin, no person) | First five cards of a search: FLUX.1 schnell (1–2s, about 150 neurons). The rest: FLUX.2 klein 4B at 512×768 (9–14s, about 50 neurons), drawn ahead while you look at the current card. Each is the other's backup. |
| `POST /tryon` | You wearing a piece: your photo and the store's photo of it (fitted inside 500×500 by Shopify's image server) go in as reference images 0 and 1 | FLUX.2 klein 4B (about 10–30 s) |
| `POST /stylist` | Reads up to 3 photos of you the way a stylist does (undertone, contrast, proportions) and answers in JSON: best colours, colours to avoid, cuts, words to look for and avoid, patterns, tips | Gemma 4 26B with vision; Gemma 3 12B as backup |
| `POST /closet` | Your own clothes from a photo: one piece, an outfit you're wearing (each piece, with where it is), a label (brand, size, composition, care), or (1.10.0) a look you like for inspiration (its pieces, a title, style words, palette), as JSON fields | Gemma 4 26B with vision; Gemma 3 12B as backup |
| `POST /find` | One of your pieces in up to 6 stores' own search (the stores the app names), sold-out pieces too | — (the stores' public search) |
| `PUT /backup`, `GET /backup`, `GET /backups` | Your backup in Workers KV (binding `DRAPE`, created on deploy), per person, under a hash of the access code: put as it came, no parsing | — |
| `PUT/GET/DELETE /inbox` | Claude's closet updates for the app, per person: put by the `claude-inbox` workflow, picked up and removed by the app | — |
| `GET /img` | A photo from any https address passed through (for photos Claude found), so the phone can make it smaller and keep it | — |
| `GET /portrait` | A made-up man's full-length photo, only for the live test of `/tryon` and `/stylist` (so the test never uses a real person's photo) | FLUX.1 schnell |
| `GET /health` | Checks the access code | — |

### Setup

1. In the Cloudflare dashboard go to Workers & Pages → Create → Import a repository → pick `Clothes` and keep the defaults. The worker is named `clothes`.
2. In the worker's Settings → Variables and Secrets, add one secret: `ACCESS_CODE`, set to any passcode you choose.
3. In the app, open your taste profile → AI connection, type the access code and tap Connect. If the worker's address isn't `https://clothes.srul7022.workers.dev`, paste it under "Server address".

### The free limit

Workers AI gives 10,000 free "neurons" a day, shared by ideas and photos. Measured: a schnell photo costs about 150 (1024px, billed per tile and step), a klein photo about 50, and ideas about 10 each with Gemma. A search costs about 1,050 to start (about 20 ideas and the first five photos), then about 60 per card: roughly 130 cards a day. It resets at 00:00 UTC (03:00 in Israel in summer). Going over the limit can keep requests blocked for some hours. On the free plan Cloudflare blocks requests past the limit instead of charging, so the app shows sample ideas until then.

## Files

- `index.html`: the whole app
- `manifest.json`, `sw.js`, `icon-*.png`: home-screen install and offline support (AI photos are cached on the phone)
- `worker/worker.js`, `wrangler.toml`: the AI server

When you change `index.html`, bump `CACHE` in `sw.js` and `APP_VERSION` in `index.html` so phones load the new version.

On the phone, tap the version badge next to the logo (or **Update app** in the taste profile) to load the latest version. It keeps your search, votes and the round in progress, then says whether it updated.

## Real products (since 1.0)

AI-drawn photos on the free plan were too generic and too slow, so Drape shows real products: real photos, prices and links.

### 1.43: a design pass

- **On the margins**: the icons at the top, the closet's names, "Find it" and "Change" line up with the text of the page. Names and headings have room between their words.
- **The chosen tab** in the closet and in Looks has its line (the scrolling row cut it off). The heart on Looks is empty until you love the look, as on Home.
- **Nothing under the round Claude button or under a message**: messages ("Added to your closet") are a line at the bottom, beside it; the swipe card shows its name and its buttons at once, all clear of it.
- **About you**: each row of choices fills the width, no single size left on a line of its own. Inspiration: both captions on one line.
- One black (the warm ink) in every button, a control answers when pressed, and a sheet comes up once when it opens (not with "reduce motion").
- No empty line above names in a closet row where neither piece has a brand; "1 piece", not "1 pieces", in Backup.

### Server 1.18.5: judgement about layers

- The AI stylist weighs each layer (how hot it feels, the evening, how heavy the cloth is) instead of a flat ban on hot days: in the heat one piece on top is the normal answer, a thin shirt open over a T-shirt only with a reason it gives. On a hot day it's told how the evening really is, and isn't asked for a layered look; looks with two pieces on top are weighed once more, alone (`heatSense`, a short text call), and a layer that only makes you hotter is dropped. Nothing is blocked in the app.

### 1.42 (server 1.18.2): looks lean to pieces with a nice photo

- Today's look, Looks and Packing prefer pieces with a clean photo (`photoRank`, `photoCost`). The others are still offered when they fit better, or when nothing else does the job (the only coat on a cold day).
- The AI stylist gets the nice ones first and the rest marked "second choice"; it's asked for two looks more than are shown, the plainest are left out, and the one with the nicest photos is shown first (1.42.1).
- "Looks with this piece" keeps the piece, whatever its photo.

### 1.41: nice photos first

- In the closet (and each tab), and in every row of Edit the look, pieces come by how good their photo is (`photoRank`): clean shop or studio
  photos, then photos you picked yourself and old unchecked studio photos, then cut-outs and photos marked to be made again, then pieces with no photo. Within each, the order stays.
- Edit starts each row with what the look came with.

### 1.40: edit any look

- Every look on the Looks screen has Edit, the suggested ones and the ones you kept: the same sheet as today's look, with a row for each layer. A look you kept stays kept, with its new pieces.

### 1.39 (server 1.18.1): layers

- Edit on today's look has a row for each layer: jackets and coats, overshirts and blazers, knits, shirts, T-shirts and polos. One piece from each row, in any mix: a shirt open over a T-shirt, a knit over both, a coat over a blazer. Before, a shirt always took the T-shirt's place.
- Suggested looks (the AI stylist's and the app's own) can have an everyday shirt worn open over a T-shirt, when it isn't hot. Never over a polo, never two patterns.

### 1.38 (server 1.18.0): part of the free AI is kept for FitBite

- Drape's pictures get at most 7,500 of the 10,000 free neurons in any 24 hours (`IMAGE_SHARE`), so FitBite's food log always has room. Text calls aren't limited.
- Past that, a studio photo waits for the night; a try-on says when there's more.
- The night draws up to 4 photos (was 5), leaving room for one asked for by day.

### 1.37 (server 1.17.2): a look always has shoes

- Every suggested look (today's, Looks, Packing, a saved inspiration) has shoes whenever the closet has a pair with a photo. If the AI stylist leaves them out, or none of them suits the weather, the app adds the closest match.
- On cool and cold days a look that came without anything warm on top gets a layer.
- Editing today's look: it can't be saved without shoes.

### 1.36 (server 1.17): refused photos have their own mark; say what to change in a photo

- **Refused isn't waiting**: a piece the image model refused to draw (its filter), or whose three nights didn't come out right, has a
  red crossed circle instead of the clock (`photoRefused`), with what helps on its page. It goes when a photo comes, when you ask again
  or add a photo, or with "Keep the photo it has". A refused piece is still tried on the nights it has left.
- **Say what to change**: "Studio photo" on a piece that has one (or "Fix it" on the photo itself) asks what's wrong, in any language.
  The server puts it for the image model (`fixRead`) and that same photo is corrected, so the rest stays; the check is told too. When it
  can't be drawn now, or isn't good, it waits for the night with your words (two nights corrected, the third drawn anew). Left empty:
  a whole new photo. What you said counts for every later drawing of the piece (`told`, up to 4; "Forget" clears it), and the photo
  before the change can be brought back.
- By day, a drawing the model refused is tried once more without the piece's name and with one photo, as at night.
- 1.36.1 (server 1.17.1): for a correction his photos go without the plain margin, whose frame showed faintly in the result (seen live).
- `only=fix` runs this alone in the live test (one drawing).

### 1.35.5: small shoes too

- A shoe drawn small on a grey background was left in its box (the cut-out was taken for a leftover, seen live). Now it's cut out as well.

### 1.35.4: a tidier closet

- **Photos line up**: the closet is rows of two, both photos of a row at the same height, so tops, bottoms and names are level
  (`closetRows`); each piece stands next to the one closest to it in shape. Still no frames. In a look, the two columns start and end
  on the same lines (`packLook`).
- **AI photos on a grey, shaded background** couldn't be trimmed (`tightBox` needs a plain one), so they stood as grey boxes with a
  small piece in each. The server now cuts the piece out (`boxQueue` / `boxOut`: the free `/cutout`, no AI allowance, once a photo,
  three tries), and it's trimmed like the rest. The photo itself is kept. The report lists photos still with their background.
- **Edit the look**: a cross on every chosen piece; a tap takes it off. The rows and the page no longer jump when a piece is added.
- **Below the photos there's only Backup.** "Still to fill in", its log and the Claude section (with "Paste a block") are gone from the
  screen; what's missing is still in the report. Claude's updates come in by themselves; that note is now at the top.
- The round Claude button sits in the bottom corner; pages and sheets leave room for it at their end. It can still be dragged.

### 1.35.3: no light line around a recoloured piece

- `studioColour` took the soft shadow around a drawn piece for cloth and lightened it (seen live). The shadow now counts as background.
  A grey piece in the shade of its own shadow is told apart with the free cut-out (`cutMask`).

### 1.35.2 (server 1.16.2): good drawings no longer refused

- The check refused a whole, good drawing as "cut off" because the owner's own photo of the piece was (seen live). It's told to judge only
  the drawing, and when "cut off" is all that's wrong the drawing is looked at once more, alone (`isWhole`). The phone still measures its edges.

### 1.35.1 (server 1.16.1): whole pieces from close photos

- The image model copies the framing of the photo it's given: a tee photographed close came out cut off at the hem (seen live, refused by
  the check). His photos now go to it with a plain margin around (`roomBlob`), and the prompt says the piece goes on into it.
- GitHub starts scheduled runs hours late: the night run has two earlier starts.

### 1.35: a cleaner page for a piece

- **Send to Claude is one round button over every screen** (`askFabInit`, outside `#app`), sheets and full-screen photos included.
  Drag it to either side: it stays there (`clothes:ask-at2`). On a piece's page it sends that piece first. It's gone from the headers,
  the piece's page and the closet's list, and it isn't in the report's picture.
- **One photo button, "Studio photo"**: draws now if the free AI is there; if it isn't, or the drawing isn't good, the piece waits for
  the next night. A second tap takes it off the list. "Bad photo" is gone.
- **A clock instead of the red dot** (`photoWaits`): every piece whose photo is on its way, never made or made and not good.
- **Labels come in through "Add photos"**: the new photos are looked at together (`newPhotosRead`, `/closet` "quick"), only the labels
  are read. With the free AI used up they wait (`newPh`), and aren't drawn from meanwhile.
- **Less text**: two lines about the piece, the rest under "More"; "Find it online" only while the piece hasn't been found.

### The night run (since 1.34, server 1.16)

New studio photos are made at night, with the app closed. When Drape is open it leaves the photos of the pieces that wait with your AI server (KV, `PUT /night`): first the ones you marked with **Bad photo** on the piece's page (a red dot in the closet until the new photo is in; the old one stays meanwhile), then the ones with no photo, then the ones with only a cut-out. `.github/workflows/night.yml` starts three times a night (and three more in the day, for a night when the free AI wasn't back yet) and has the server draw and check them one by one (`POST /night/run`), at most 5 a night so some of the free AI is left for the day. The next time Drape opens it takes the photos in and puts their colour right on the phone. A drawing that doesn't pass is tried on three nights in all, then the piece says so. Undoing the mark takes the piece back from the server. If no night has run for two days, the app draws by itself while it's open, as before.

### A studio photo in the piece's real colour and cloth (since 1.33, server 1.15)

Before a piece is drawn, `POST /piece-look` (Gemma 4) reads your photos of it: the exact shade in words, the cloth (weave, weight, sheen) and where it lies flat; the phone measures the colour there (`pieceLook`, kept on the piece as `look`, once per set of photos). The drawing is asked for that shade and cloth first of all, with a close-up of the cloth cropped from your photo. Then, for a piece of one colour, the phone brings the drawn cloth to the measured colour (`studioColour`): folds, shadows, logo, buttons and background stay as drawn. The check that follows also refuses a different shade or a different material. A piece refused for its colour before 1.33 gets one more go.

In Claude's update, `"redo_studio":"keep"` asks for a new studio photo while the old one stays (its colour put right at once) until a better one passes. `"look":{"hex","colour","fabric","solid","box"}` (1.33.1) is Claude's own reading of the piece's colour from its photo: the studio photo is brought to it at once, without the AI. The report shows Claude the studio photo of the pieces it sends (`studio_photo`). `only=colour` runs this alone in the live test (one drawing).

### Status bar and closer photos (since 1.32)

While photos are being made, a bar at the top of every screen says how many are done, about how long is left (from the phone's own pace) and to keep Drape open; the phone's screen stays on meanwhile. When it stops it says "Done. You can close Drape", with what goes on by itself later and what needs you. The top of the closet says the same when nothing is running.

A piece's catalogue photo (shop, studio, cut-out) fills its frame: the empty background around the piece is cut away, never the piece, and evened out to white, which melts into the page. It's worked out once on the phone, without the AI, and kept beside the photo (`...|t2` in IndexedDB); the original stays. A photo with a busy background is left as it is.

Since 1.32.1 there's no frame around the piece at all: the picture takes the piece's own shape instead of a fixed 3:4 box, so trousers are tall and shoes are wide, each as big as its column (the closet's two columns fill like a mosaic). A look lays its pieces out by their shapes, trying every split into two columns for the biggest pieces (`packLook`).

Since 1.32.2 the closet shows the pieces that have a photo first, then the ones still without one; within each, the order stays as it was. "Zoom in" on a piece's photo opens it full screen.

The live test keeps the AI answers that came back right (`live-results/ai`) and gives them again while the code behind them is the same, so the free AI is only used for what changed (`tests/ai-record.mjs`; `ai=all` asks everything again, `ai=none` nothing).

### What's still to fill in (since 1.31)

The bottom of the closet lists every piece that still misses something and why (waiting for Claude, for the free AI to be back, for tomorrow's drawings, or for a clearer photo), and a day-by-day log of what was filled in and how many were left when the day's free AI ran out. The list is read from the pieces themselves, so nothing drops off until it's done; the work goes on from there each time the app opens. A piece whose studio photos failed twice is tried again after a week. The Drape report carries the list and the log.

1.31.1: Cloudflare's allowance doesn't always come back at 00:00 UTC: it can stay blocked for hours, by reports up to a day after the last use. One refusal just after midnight used to make the app wait for the *next* midnight, so a whole day was lost. Now it tries again every hour and goes on as soon as it's back.

1.31.2: cut-outs are made three at a time, and a piece that fails no longer holds up the ones after it (they waited for the next visit, and then again). Opening the app and then the closet no longer starts two runs side by side. The cloud backup goes up packed (gzip; older backups still open), a dropped upload is tried again by itself, and a big one isn't started as you leave the app, when the phone cuts it off.

1.31.3: a photo already found not good enough for a cut-out is remembered at once, so closing the app halfway through a piece doesn't make it start over.

Server 1.14.1: a studio photo of a pair of shoes is accepted (the check refused two shoes as "more than one piece"); three shoes, or a person, still aren't.

### A photo for every piece, and whole ones only (since 1.30; server 1.14)

- **Cut-outs**: a piece with no shop photo and no studio photo yet shows itself, cut out of your own photo of it (`POST /cutout`: Cloudflare Images takes the background away, 5,000 a month free, none of the AI allowance, never charged). The phone keeps the piece only when it's whole; Gemma 4 then checks it's the piece alone (no person, no furniture, not a label close-up). A shop photo or a studio photo takes its place when there is one. The cut-out isn't in the backup: it's made again.
- **Nothing to wear without a photo**: today's look, Looks, trips, the look editor and *your version* of an inspiration use only pieces that have a photo. *What's missing* still counts every piece.
- **Never cropped**: looks, the Home tiles and the closet show the whole photo (jeans were cut in the middle to fill their box).
- **A stricter check of studio photos**: the phone measures whether the piece runs into the edge of the photo, and the server goes by the model's own count (three shoes) and "cut off", whatever its verdict. Shoes are drawn as one shoe from the side, as shops do. Every studio photo made before 1.30 is checked again once.
- **The report carries every piece waiting for Claude** (was ten). An update can say `"redo_studio":true` for a piece whose studio photo is bad, and `"match":{"id":"…"}`.

### Photos up close (since 1.29)

- **Hold a photo to see it big**: in *Edit the look*, and on a look's own plate (Home, your looks), a long press on a piece pops its photo up large with its name, and it stays until you tap. A plain tap still picks or opens the piece, and scrolling never counts as a hold. A one-line hint shows until the first time you use it.
- **Bigger shoes**: a shop's photo of shoes is mostly empty background, so in a look they're cut to the shoes themselves (on the phone, only for showing; the kept photo doesn't change), they get more of the plate, and a wider tile in the edit screen. A photo without a plain background stays as it is.

### Clothes only, never a model (since 1.28)

Every photo of a garment in Drape shows the garment alone: no model, no person, no face, hands, legs or feet.

- **Find something new (the catalog)**: each day, after the stores are read, every store photo is looked at by two free models on GitHub's machines (`scripts/people-check.py`; no key, none of the AI allowance): a person detector (YOLO11s) for a model seen whole, and CLIP (ViT-B-16, DFN-2B) for close-ups (a chest, a hand, legs and feet in the shoes). A photo either one sees a person in is left out; a piece with no photo of itself alone is left out of the catalog. On 288 store photos checked by eye, every one with a person was caught (about 1 in 10 photos of the clothes alone is left out too). What was seen is kept in the Actions cache, so each day only the new photos are looked at; `stores.json` says how many were kept (`people`).
- **The closet**: a shop photo that isn't known to show the piece alone (from before 1.20, or sent without `"packshots":true`) is never shown: not as the main photo, not on the piece's page, not under *More photos from the web*. Such a piece gets a studio photo instead, or shows its name until it has one.
- **Find it online** on a piece's page: the catalog's results keep their (checked) photo; the stores' own search results come without one.

### Studio photos you can trust (since 1.27; server 1.12)

A real photo first: a piece gets an AI studio photo only once Claude has looked for the shop's own photo of it alone and found none (the piece's page says so, and **Ask Claude again** sends it back with the next Drape report). The studio photos are drawn by FLUX.2 klein **9B** (sharper and truer than 4B, about 1,500 of the 10,000 free neurons, so at most 4 drawings a day by themselves; the rest wait for the next days). Each one is checked by Gemma 4 (vision, `POST /studio-check`) next to your own photo of the piece before it's kept: one piece (one pair of shoes), whole, no person, the same piece, nothing garbled. A bad one is drawn once more; if that one is bad too, none is kept and the page says why (*three shoes*). The studio photos made before 1.27 are checked once and a bad one is taken out (and drawn again, checked). When the free AI is used up, the page says it's made by itself once it's back.

1.27.2: **Send to Claude** on top of a piece's page sends the Drape report right there, with that piece first in Claude's task. The report has an *AI USE* section: every call to the AI server that runs a model, by kind and hour, today and yesterday, and when the day's free AI was used up (to see what spends it).

1.27.1: a tap on **New studio photo** always answers on the piece's page: *Making a studio photo of it, then checking it… up to a minute*, or that today's free AI is used up and when it's back (the server isn't even asked), or that another piece's photo is being made. Toasts now show above an open sheet (they were hidden behind it).

### Your say on today's look (since 1.26)

Under today's look on Home: **Love it** saves it to your looks and teaches the looks that come next (tap again to take it back); **Not for me** notes it (it isn't suggested again, and the AI hears it) and shows another look; **Edit** opens the look's pieces by kind (jacket, top, trousers, suit, shoes): tap a piece to put it in or take it out, a knit can go over a shirt or tee, and **Done** keeps the look as you made it, also once you're wearing it. A look needs a top and trousers, or a suit.

### Add now, read later (since 1.25)

When today's free AI allowance is used up, adding a piece doesn't stop: **Done** adds it straight away with all its photos, no form to fill, and the closet shows it as *A new piece, read at 02:00* (the time the allowance resets, in your time). The app remembers until when the AI is out, so the next pieces aren't even sent; when it's back, the waiting pieces are read by themselves (when the app is open or next opened) and filled in: name, type, colour, brand, size, the best photo, the labels. Another kind of failure (no connection, a server error) also adds the piece, to be tried again in about half an hour. A review stuck with an error has **Add it now, read it later**. Today's look doesn't ask the AI while it's out (the rules put it together).

1.25.1–1.25.2: the server's long note about the used-up AI (Cloudflare's upgrade text, "summer time") is never shown: every place says just *Today's free AI is used up: it's back at 02:03*. A review left from 1.24 with that error shows the same plain line with **Add it now, read it later** right under it. Studio photos wait for the AI the same way: none is tried while it's out, and the ones that failed because it was out are made once it's back.

Server 1.11.2: a quick read also sends back the words it can read on the labels, and when the model gives no size the server takes it from those words ("S P CH" is S, "M M M" is M, "W32 L30" is 32/30, "EUR 40" is EU 40).

### Adding a piece: its photos first (since 1.24)

1.24.2: photos of any size work: what goes to the AI (the contact sheet, the studio photo's reference) is made to fit what the server takes, by lowering the quality and then the size, so "the photo is too big" never comes back. After an error, **Read the photos again**. And Claude's update can fill in the piece you're adding (`"match": {"or": [{"adding": true}, {"brand": "…", "types": ["…"]}]}`): the form fills itself, you check it and add it, and the rest of the update (model, about it, links) goes on the piece.

1.24.1: when that read of an older piece fails (the day's free AI allowance used up, no connection), it's tried again six hours later instead of never.

**A piece** now asks for all its photos before anything is read: add the front, the back, the label, the size tag (in one go or a few at a time, removing any with ×), then tap **Done**. The photos go to the AI together as one numbered contact sheet (`/closet` with `mode:"quick"`, server 1.11.0; 1.11.1 reads a size label that's only letters, like "S P CH"), which reads just the basics: what it is, the colour, the brand, the size, which photo shows the piece best (it becomes the main one) and which are labels (marked as labels, so they're never the main photo or drawn from for the studio photo). The deep reading is left for later: Claude, the studio photo. A label alone is no longer "no clothes found". The piece being added is kept on the phone until it's added or cancelled, so an app update or a closed app doesn't lose it.

- The sheet has the button that sends the screen to Claude; a report sent from it carries the photos of the piece being added.
- Pieces added before with little known (no name or type, or no brand and size though there are photos) are read once the same way from their own photos, and only what's empty is filled in.
- Claude's update can name a piece by what it is instead of its id (`"match": {"brand": "nike", "types": ["Jackets"], "words": ["windrunner"]}`): it waits on the phone (up to 30 days) until a piece fits, the newest if several do.

### Packing (since 1.23)

1.23.1: a T-shirt or polo marked for summer still counts on a cool day (under a knit or a jacket), for Today's look and for packing; not on a cold one.

**Packing** (on Home's index): a city, the dates and what it's for (City, Work, Evening, Beach). The weather there comes from Open-Meteo: the forecast when the trip is within 16 days, otherwise last year's weather on the same dates (its free archive), and the page says which.

From it, a small capsule from your closet: the trousers that go with the most tops, tops that go with them in different colours (a knit when a day is cool), shoes (a dressier pair for work or an evening), a jacket when a day is cool or wet, a coat when it's cold, a blazer for work or an evening. Then **In the suitcase**, the pieces as catalogue photos you tick off as you pack, and the basics (underwear and socks for the nights, an umbrella when it rains, sun things for heat or a beach); **Day by day**, a look for each day from what's packed, for that day's weather, not the same top two days running; and **Missing for this trip** (no jacket for the rain, no coat for the cold, no swim shorts for a beach), with Find it. Home's index shows the next trip. Trips go into the cloud backup.

### Inspiration (since 1.22)

**Inspiration** (on Home's index): add a look you like, a screenshot from Instagram or Pinterest, a lookbook page, a street photo. The AI reads its pieces (`/closet` with `mode:"inspo"`, server 1.10.0, which also names the look and gives three style words and its palette) and each is matched to your closest piece: **Yours** (same kind, a colour in common), **Closest of yours** (same kind, or the same role in a colour in common), or **Not in your closet**, with **Find it** to look for it. The look and your version sit side by side; **Wear my version today** puts yours on Home.

The looks you keep teach the rest: their missing pieces lead **What's missing** ("In a look you saved"), and the AI stylist hears about them (and their style words) when it puts Today's look and Looks together. They go into the cloud backup with their photos.

### Home is today; what's missing (since 1.21)

Home opens on today: the date, the day's weather in one line, and **one look from your closet for it**, laid out like a catalogue plate (the pieces' own catalogue photos on a warm ground). **Wear this** marks it worn today (the piece's page then says when you last wore it); **Another look** shows the next. Under it, the rest of Drape as a short index: Closet, Looks, What's missing, Find something new, Saved.

- **The weather**: from [Open-Meteo](https://open-meteo.com/) (free, no key, no sign-up; data under CC BY 4.0, credited at the foot of Home). The place is a city you type or where you are (asked once), kept on this phone. Without it, looks still come, just not for a weather.
- **The look**: pieces that don't suit the day are left out first (hot: no knits, jackets, coats, wool or boots; cool or cold: no shorts, linen or sandals; rain: no suede), then the AI stylist (`/outfits`, server 1.9.0, which now takes the weather, how many looks, and what you wore this week so it isn't repeated) puts three together. Without the AI, the rules do it and ask for a layer or a knit on cool days, a jacket or coat on cold ones. A knit can now go over a shirt or tee (Looks too).
- **What's missing**: from a list of menswear staples, the ones your closet doesn't have, ranked by what they'd do: how many new looks each makes with your pieces, and what's missing for the days ahead (no coat for the cold, nothing light for the heat, no shoes, nothing dressy). **Find it** opens Find something new already set to it; **Not for me** hides it.
- What you wore and what you hid go into the cloud backup with your looks.

### Catalogue main photos and ivory paper (since 1.20)

The closet's main photo for a piece is always the piece on its own, like a catalogue: never you, never a model.

1. **A photo you made the main one**: a shop or studio photo, or one of your own picked since 1.20 (own photos picked before 1.20 no longer count).
2. **A shop photo Claude sent as the piece alone**: the task now asks for flat lays, ghost mannequins or the piece on a plain background only, never a person, and to send none rather than a photo with a model. Such an update says `"packshots":true`; its photos are marked (`pack`) and up to four are kept even when older shop photos already fill the piece.
3. **The studio photo.** Every piece without a shop photo of it alone gets one, including pieces with shop photos from before 1.20 (those may show a model, so they come after it). Up to 20 a visit, so the whole closet at once.
4. **A shop photo from before 1.20.**
5. **Otherwise no photo yet**: the closet shows the piece's name in italics and *Studio photo on its way*. Your own photos stay on the piece's page, after the photos of the piece alone.

The report lists, for each piece, its id, how it was added, what its main photo is (`pack`, `studio`, `shop`, `mine`, `none`), the studio photo's state and the shop photos' addresses.

The look: a warm ivory page (`#F7F2E9`, softer than eggshell) instead of pure white; names and headings in **Libre Bodoni** (the Bodoni cut for reading sizes, firmer hairlines than Bodoni Moda) at 500; Jost a step heavier (450) and the greys darker, so small text reads easily.

### Studio photos (since 1.19)

The closet should look like a shop, so every piece gets a shop-style main photo:

1. **A shop photo Claude found** (the exact model, from the store) comes first.
2. **Otherwise a studio photo**: the AI server (`/studio`, FLUX.2 klein) draws the piece alone, from your own photos of it (worn, hung, folded or cut off; not the label), on a ghost mannequin (tops), laid flat (trousers) or as a pair (shoes), on an almost-white warm grey. They're made by themselves, one at a time, when the closet opens (up to 8 a visit), and the closet says so; a piece's page marks the photo *AI studio photo* and has **New studio photo**.
3. **Otherwise your own photo.**

Your choice always wins: tap any photo and **Make it the main photo**. Remove a studio photo and it isn't made again by itself. If the AI doesn't answer, the piece waits six hours before the next try. Studio photos aren't sent to Claude (only your own photos and labels are).

Also in 1.19: darker greys, bigger small text, and Bodoni heavier and cut for its size, so everything reads easily on white.

### The 1.18 look

- **Maison design**: white, black and a warm Montaigne grey; Bodoni Moda for names and titles, Jost for everything else; square edges, hairlines instead of boxes, one black button per screen. Empty picture tiles carry a quilted *cannage* pattern.
- **Home**: Drape centred like a fashion house; your closet as a large picture (its best photos), Looks and Find something new side by side, Saved & liked as one line, About you at the foot.
- **Find something new**: two tabs (Find a style, Shop) and four quiet rows: Piece, Mood (the style chips moved into a sheet), Seen (On their own, On me) and Note.
- **The closet as a shop**: the brand above the name, a 3:4 photo, category tabs; Add opens the three ways in; Claude and Backup sit at the foot.
- **The best photo**: each piece shows the photo you chose, else the shop photo Claude kept, else your own. On a piece, tap any photo (yours or one from the web) and **Make it the main photo**; a web photo is kept on the phone first.
- **More photos while adding**: after the first photo of a new piece, **Another photo of it** adds the next one (camera or library), as many as you like.
- **A piece**: photos first (the main one first), then the brand, the name in Bodoni, the model, Claude's notes and the details; four actions (Add photos, Photo of its label, Find it online, See it on you or Looks with it); the fields are under **Edit the details**.

### Looks (since 1.18)

A fourth way in from Home. Looks are put together from your own clothes for an occasion (Any day, Work, Evening, Weekend, Travel) by the AI stylist on your server (`/outfits`), as a collage of each piece's main photo, a title and one line on why it works.

- **Love it** keeps the look in *Your looks*; **Not for me** takes it away. Both are remembered (per person, backed up) and sent with the next request, so the next looks lean your way; a look you turned down doesn't come back.
- **Looks with it**, on a piece, puts looks together around that piece.
- Without the AI (or when it doesn't answer) the app puts looks together itself, by colour (quiet neutrals, at most one stronger colour) and dress level, and says so.
- Every look has one top and one bottom (or a suit), at most one layer and one pair of shoes; anything else from the AI is dropped.

### Several photos of a piece (since 1.17)

- **A piece** takes several photos at once (front, back, label): they make one piece. The first is read as the piece; the others are kept with it and go to Claude.
- On a piece: **Add photos** (one or more: the back, a detail, on you) and **Photo of its label** (read: brand, size, fabric and care fill in). Only a photo you say is a label is read: the live test showed the AI inventing a brand when asked to read the back of a shirt. The server also says when a photo has no label (`seen: false`, since 1.6.2) and then nothing changes.
- New photos send the piece back to Claude in the next report (up to three more photos per piece).
- Tap one of your photos: **Make it the main photo** (the closet card and try-ons use it) or **Remove this photo**.
- Fixed: on a long piece page the photo strip could shrink to nothing.

### Doubles (since 1.16)

- A photo of what you're wearing often shows clothes already in your closet. Pieces that look like one you have (same type, a colour in common) start unticked, with "Already in your closet? Looks like your …"; tick one to add it anyway.
- A pair of shoes is one piece, not two.
- Claude's update can say a piece is one you already have (`"same_as": "<id>"`; the report lists the rest of the closet with ids). The closet then shows "Already in your closet?" with Remove or Keep for each.
- A new label photo on a piece Claude has done sends it back to Claude in the next report, label included.

### Home: three ways in (since 1.15)

The app opens on Home and asks one thing: what would you like to do?

- **My closet** — see your clothes and add more (count, groups and a few of your photos on the tile).
- **Find something new** — the search: Find a style or Shop, On me or On their own, then the cards. If a search is under way the tile says "Carry on" and goes straight back to the cards.
- **Saved & liked** — the pieces you kept.

Each one has its own screen and its back arrow returns to Home. The person (and Add a person) and the About you line sit on Home; the header keeps only Claude ✦ and About you (and Saved while swiping).

### Claude's updates come in by themselves (since 1.14)

The workflow can also take back an update that hasn't reached the app yet (input `drop` = its key) and lists what's still waiting.

Since 1.15.2 an update can set every field you can type in yourself (name, brand, model, colour, fabric, kind, pattern, fit, size, details, and the type and formality when they're valid), never your notes.

Since 1.15.1 the report also carries each piece's other photos (up to two, 768 px, about 1.5 MB in all) so Claude can read a label's brand and model or article number.

- **No copying**: Claude sends its update straight to your AI server's inbox by running the repo's `claude-inbox` workflow (inputs `person` and `update`, the JSON gzipped then base64; it's read from the event file and never printed). The workflow signs in with GitHub's short-lived token for that workflow on main (audience `drape-claude-inbox`), which only people who can write to the repo can run; the worker puts it in that owner's inbox in KV (`PUT /inbox`, kept 30 days).
- **The app** looks in the inbox (`GET /inbox`) when it opens, when it comes back to the front and when the closet opens; it applies each update (what you typed, like the size, stays), takes it out (`DELETE /inbox`), and says which pieces changed. *Paste it* is still there for a block.

### Claude improves a piece; the closet in the cloud (since 1.13)

- **Claude improves every piece, by itself** (since 1.13.1): every piece Claude hasn't done yet goes in the report you send (the ✦ button), ten at a time, with nothing to mark; the closet says how many are waiting. A piece it has done goes again only when you ask (*Improve again with Claude* in the piece). Send the report to Claude and ask it to improve your closet pieces. The report carries a CLAUDE TASK: each piece's fields and a small photo; a piece Claude can't identify comes back marked as tried, so it isn't sent again. Claude (in the chat, with its own web search, no AI allowance of yours) finds the exact model, what it's made of and other facts, and 2–4 photos of it, and answers with a block (`"kind":"drape-closet-update"`) you copy. **Paste Claude's update** in the closet reads it from the clipboard (or a box to paste into, or a file), shows what changes (old → new) and the photos, and **Use it** applies it: the fields, a few lines about the piece, links, and the photos, which come in through your AI server (`/img`), are made smaller and kept with the piece. Your own fields (the size you typed) stay unless the update names them.
- **See it on you** (in a piece of your closet, when you have a photo of yourself): the try-on with the piece's own photos, the store's first (`/tryon` takes them as files).
- **Backup in the cloud**: the closet with its photos, your photos, the stylist's reading, taste, saved and liked pieces and About you go to Cloudflare Workers KV through your AI server (`PUT /backup`), one file per person, under a hash of your access code. It goes up by itself about 20 seconds after a change (at most every few minutes) and when you leave the app; the first backup each day is also kept as that day's copy for 30 days. **Bring one back** lists them (`/backups`) and brings one in: missing pieces with their photos, and the rest wherever this phone has none yet. The file backup is still there. Free plan: 1 GB, 1,000 writes a day, 24 MB a backup (a few hundred pieces).

### Your closet (since 1.12)

- **The closet** (the hanger at the top of the start screen): the clothes you own, per person. Add them three ways: **A piece** (a photo of it, flat, on a hanger or worn, label showing or not), **What I'm wearing** (a photo of you; every piece in it is found and cut out of the photo), or **Type it in** (with a photo if you like).
- **The AI reads each photo** (`/closet`, Gemma 4 with vision) into the fields: name, type (the app's 16), kind, colour, pattern, fabric, brand (only when a label or logo is readable), fit, details, formality (1–5), seasons, and where in the photo each piece is. Nothing is added before you see it: a review sheet shows every piece found, with its fields to fix and a tick to leave one out.
- **Each piece** opens to its photos and fields (edit any, add notes). **Photo of its label** reads brand, size, composition, where it was made and care, and fills them in. **Find it online** looks for it in the catalog (brand, kind, colour, fabric and the name's words, across about 60,000 pieces) and in the stores' own search (`/find`: the brand's store if it's one we know, else stores of its kind; sold-out pieces too, since yours may be gone). **This is it** links the piece to that store page; the closet shows it "Linked".
- **Where it's kept**: the list in localStorage (`clothes:closet`, per person), the photos in IndexedDB (`drape` → `img`, much more room than localStorage). **Make a backup** writes the whole closet with its photos to one file (save it to Files or iCloud); **Bring one back** reads it in (pieces already there are skipped). A phone can clear a web app's storage, so a backup now and then is worth it.
- **Next, on top of it**: what's missing from the closet, and outfits from what you have.

### On me (since 1.11)

- **See the pieces: On me / On their own** on the start screen. *On me* draws every card on your photo (FLUX.2 klein, through `/tryon`): the card on screen and the next two are drawn ahead, two at a time, so most cards are ready when you reach them; until then the card shows the store's photo and "Putting it on you…". The store's photos stay behind it (tap the sides). Saving an On-me card keeps its picture as a look. *On their own* is the search as before, with *See it on you* for one piece.
- **Photos** can be added right there (On me without a photo opens the picker); the outlined one is the one pieces are drawn on (tap another to switch). They're made smaller on the phone (448 px, about 15–50 KB; photos from 1.10 are made smaller once).
- **The stylist reads the photos by itself** whenever the set changes; there's no button. Its reading is under *Photos and stylist* in the taste screen and steers searches as before. If it fails, it says why there, with *Try again*.
- **"No connection to the AI server"** (a report with three 80 KB photos): the worker now hands the photos to the model as they came instead of decoding and re-encoding them, gives the stylist 50 seconds in all (phones give up on a request after about a minute), and the app waits 55 seconds and then says so.
- **"Couldn't put it on Nadav: No connection to the AI server"** (1.11.0, phone photos of about 47 KB): the free plan gives the worker 10 ms of CPU per request, and a worker that has just started runs plain JavaScript slowly; decoding the photo and the picture byte by byte took about 15 ms there (measured), so Cloudflare cut the request off without an answer the phone could read. Since 1.11.1 the app sends the photo as a file in a form (parsed natively), the store's photos stay blobs, and the picture comes back as the model gave it (base64 in JSON) for the phone to turn into an image: no byte-by-byte work in the worker at all. A dropped connection is tried once more.
- **Cost**: each picture is one FLUX.2 klein call in the free daily allowance; an On-me session draws the cards you reach plus two.

### Photos, the stylist and try-on (since 1.10)

- **Photos of you** (taste screen → *Stylist*): up to 3 per person, made smaller than 512 px on the phone and kept only there (`clothes:photos`). They go to your Drape AI server only to answer the stylist or a try-on, and the server doesn't keep them.
- **The stylist** reads them the way a stylist would at a first fitting: undertone and the contrast between hair, skin and eyes (which colours, and how much contrast near the face), proportions (lengths, rise, how close a cut), and the face (collars, lapels). No beauty standard and no guesses about anything personal; it's an AI's eye by stylists' rules. The answer (best colours, colours to wear less, cuts, words to look for and avoid, patterns, tips) is kept per person and steers every search: its colours count most near the face, its words (cropped, spread collar, high rise...) count for a piece, and cards say so ("Your stylist: navy suits you"). It replaces the general skin rules where it has an opinion. The tailor's brief adds its proportions.
- **See it on you** (under a card, and on *My style*): your photo and the store's photo go to FLUX.2 klein, which draws you wearing the piece, in 10–30 seconds. *Save this look* saves the piece and keeps the picture on the phone (in the browser cache `drape-looks`, kept across app updates); Saved shows it "On you". The picture is a guess at fit and length, not a measurement. About 100–200 neurons each.

### People on this phone (since 1.9)

- **More than one person**: "Someone else? Add a person" at the top of the start screen (later, the name there) opens *Who is this for?*: everyone on this phone, with their About you, votes and saved pieces, and a name field to add someone. A new person starts fresh and lands on *About them* to set height, build, fit, skin and sizes.
- **Each person has their own** About you, sizes, budget, taste, votes, saved and liked pieces, picks and last search; pieces one person answered don't hide them from another. The AI connection and the catalog are shared. Switching reloads the app as that person; the start screen, the card's header ("Dan · Suits"), the taste screen and the report say who it is.
- **Rename or remove** in the taste screen (*People on this phone*). Removing someone deletes only their data. Up to 8 people. The first person keeps the storage keys from before 1.9 (`clothes:taste`...), so nothing moves; others are `clothes:<id>:taste`...

### Find a style (since 1.8)

- **Find a style or Shop** (the switch at the top of the start screen). *Find a style* (the default) is for ideas to have made by a tailor: every piece, sold out too, from every store, whatever it costs or wherever it ships, and your size doesn't count against a piece. *Shop* keeps the old rules: in stock, ships to Israel (if that's on), in your budget, your size first.
- **My style** (the button under a card when finding a style) saves the piece and opens a **brief for your tailor**: the piece, its cloth (colour, fabrics, mill and weight when the store names them), its details (lapels, buttons, vents, pockets, shoulder, pleats, collar...), how to cut it for you (About you, or your words in this search) and the link to its photos. Copy it or share it.
- **A piece you've answered never comes back**: not in the next search, not in another colour. A left swipe means no. Only when a category runs out do pieces you passed on return (oldest first, with a note); pieces you hearted or hated never do. Before 1.8 a new search could start with pieces from the last one (22 of 33 in one report).
- **Your words about you**, for one search: "184 cm / 95 kg", "5'7", "fair skin", "I'm the groom's brother" are read as height, build, skin and the occasion (a wedding: dinner suits, waistcoats, silk and mohair; no denim, chore or fleece), on top of About you, which stays as it is. The card says what it read.
- **Skin** (About you): fair skin is set. Near the face (shirts, knitwear, jackets, suits, scarves, ties), deep and cool colours (navy, charcoal, burgundy, bottle green, cobalt, light blue, pink) count for a piece and pale warm ones (beige, sand, khaki, mustard, camel) against it; never against a colour style you picked. The card says why ("Navy suits fair skin").
- **104 stores, about 60,000 pieces and 310,000 photos**: 60 more stores, among them Savile Row and other tailors (Huntsman, Richard James, Anglo-Italian, P Johnson, Saman Amel, Husbands), shirt makers (Turnbull & Asser, Budd, Emma Willis, Ascot Chang, Gitman), American prep, European makers, denim and shoes, and two made for shorter men (Ash & Erie, Peter Manning). Sold-out pieces from the last four years stay, marked.
- **The catalog has its own branch**, `catalog-data`, replaced each day by one commit, so the repository stops growing by the catalog's size every day; the app reads it from `raw.githubusercontent.com` (gzip, CORS), and falls back to the copy next to the app (frozen at 1.7's catalog). The builder reads six stores at a time, up to 20 pages each.

- **Catalog** (`catalog/`, rebuilt daily by `.github/workflows/catalog.yml` → `scripts/build-catalog.mjs`): the current menswear of about 18 Shopify stores (Rowing Blazers, Alex Mill, Todd Snyder, Drake's, Aimé Leon Dore, Taylor Stitch, Noah, Percival, Portuguese Flannel, Oliver Spencer, Universal Works, Kith, Corridor, Outerknown and more), from each store's public `/products.json`. Women's and kids' pieces are left out (sold-out ones stay since 1.8, marked); each piece gets a type (Shirts, Knitwear...), colour and fabric. About 19,000 pieces from 44 stores, one JSON file per type (the first 3 photos of each; photos 4–8 come with the details), served by GitHub Pages with the app.
- **Searching** happens on the phone: the stores that fit the brief (each store has style tags; chips, brands and words in your text map to them), words from your text, your swipes, and a little per-search randomness. Never the same store or kind of piece twice in a row, and never the same piece twice in a search. Instant, and the stores never see a burst of requests (live searches from the worker got rate-limited by Shopify).
- **AI** (Gemma, `POST /keywords`): reads the brief, and each heart, as words to look for (e.g. "oxford", "madras", "rugby stripe") and the stores that fit. A heart also puts the closest pieces right after the next card.
- Settings in the pick sheet still apply: "Only stores that ship to Israel" (from each store's settings) and the budget.

### Categories and styles (since 1.7)

- **What kind of piece** is one choice from a list (on the iPhone, a wheel): Tops (T-shirts, polos & rugbys, shirts, overshirts, knitwear, sweatshirts & hoodies), Tailoring (suits, blazers & sport coats), Outerwear (jackets, coats), Bottoms (trousers & chinos, jeans, shorts, swimwear), Shoes (all, sneakers, boots, loafers & smart shoes, sandals & slides), Accessories (all, hats & caps, bags, belts & braces, scarves & gloves, ties & pocket squares, socks, sunglasses, wallets), or Anything. The catalog has a file per type (`FILES`); Sneakers, Boots, Hats... are kinds within Shoes and Accessories (`CAT_DEF`).
- **The catalog's types**: the word that ends last in a name decides ("Bandana Print Camp Shirt" is a shirt, "Belt Bag" a bag), ignoring a colour ending ("Manuel Blazer - Peacoat"); a store's type that's a narrower kind of what the name says wins ("Dylan Jacket" filed as Blazers is a blazer); shoes trust the store's type.
- **Styles** are any number of tags in two groups: Look (relaxed, minimal, smart-casual, classic, tailored, preppy, Ivy & Americana, quiet luxury, streetwear, vintage, workwear, rugged, outdoor, sporty, coastal, Scandinavian, Japanese) and Colours & patterns (neutrals, earth tones, blues & navy, black, pastels, bold colour, stripes, checks & plaids, prints). Each is read like a brand in your words (`STYLE_READS`): store styles, stores, words to look for and avoid (whole words: "red" isn't in "tailored"). The card says which: "Preppy: oxford, button-down".

### About you (since 1.6)

In the taste profile (or "Add your height and build" on the start screen): height (under 170 / 170–182 / over 182 cm), build (slim, average, athletic, broad), the fit you like, your size and shoe size. They change what comes first: for a short build, fewer long coats (overcoats, topcoats, trench, longline: from the title and the store's description, read by the catalog as "ct") and wide trousers, more cropped jackets (bomber, Harrington, trucker...) and shorter shorts (inseam "is"); for a slim build, fewer oversized/boxy pieces and more slim, tapered and tailored cuts; letter sizes in stock without yours come last. The card says why ("Cropped, good for your height") or warns ("Long for your height"), and the AI's reading of your brief gets it too.

### The card (since 1.5)

- **A clean photo**: on the photo there's only the photo and thin bars for its other photos. Swipe it (← not now, → getting closer), tap its sides for the other photos and its middle for full screen. Name, store, price and the reason are under it; Back (↶), Save and "This is it" below them; scroll down for every photo, colour, fabric, sizes in stock, the store's description and "Find similar in other stores".
- **Back (↶)** returns to the previous piece and takes back the answer you gave it, as many steps as you like.
- **No repeats of one model**: the same model in another colour, or at another store, counts as one piece (shared name words, or the same maker's model number like 991/990). A search also moves between makers (New Balance, Allen Edmonds...) and, for shoes, between 16 kinds (loafers, chukkas, Chelsea boots, court and running sneakers, derbies, oxfords, monk straps, boat shoes, espadrilles...).

### Your words, your taste and your pieces (since 1.3)

- **Brands in your own words** count at once, on the phone, without waiting for the AI: Ralph Lauren, Club Monaco, J.Crew, Brooks Brothers, J.Press, Banana Republic, Todd Snyder, Aimé Leon Dore, COS/Uniqlo, Massimo Dutti and "quiet luxury" are each read as store styles to favour and avoid, words to look for (oxford, button-down, polo, rugby, poplin, linen...) and words to avoid (western, snap, graphic...), plus the stores closest to them (`BRAND_READS` in `index.html`). A store you name that's in the catalog (Club Monaco, Drake's...) is favoured too. Each card's blue line says what it matched: "Like Ralph Lauren: oxford, button-down".
- **Long-term taste is fair to what you see most**: something counts for you when you liked pieces with it more often than you like pieces in general (smoothed). Before 1.3 every "not now" pushed against everything in the piece, so the most common things (cotton, relaxed fit, even the smart-casual you asked for) piled up against you.
- **Your pieces** (the bookmark at the top): **Saved** and **Liked** (every piece you swiped right on). Liked pieces from before 1.3 are found again from your votes.
- **More stores** that fit classic briefs and ship to Israel: Club Monaco (its men's collection), J.Press, Grayers, Kamakura Shirts, Sunspel, Private White V.C. and Colhay's. The catalog also stopped dropping cream, printed, patch-pocket and tie-dye pieces and men's "dress" trousers and shirts, and now types sweatshirts, hoodies, outerwear and jeans. `stores.json` reports how many pieces each store had and why the rest were left out.

### Photos and details (since 1.2)

- **On the card**: bars at the top show how many photos a piece has (up to 8). Tap the right or left side of the photo for the next or previous one, like Tinder. A tap never votes; only a swipe does.
- **Details**: tap the text under the photo, the ⓘ button, or swipe up. All the photos (swipe through them or tap a thumbnail), price (with the full price when it's on sale), colour, fabric, fit, sizes in stock and sold out (your size is marked), the other colours it comes in, and the store's own description. ✕ / Save / ♥ at the bottom answer for the card, the same as a swipe. "View at …" opens it in the store.
- **Full screen**: tap the middle of the photo on the card (or its magnifier button), or any photo in the details. It opens filling the screen (up to twice the fitted size); pinch out to see all of it, double-tap to go closer and again to come back, flick sideways for the next photo. Pinch or double-tap to zoom (up to 5×), drag to look around, swipe sideways for the next photo, swipe down or ✕ to close. It loads a 2000px copy from the store. The phone's back gesture closes it, then the details.
- **Saved**: the bookmark at the top (with a count) opens a grid of saved pieces; each opens the same details view.
- **Catalog format 2**: each store's photo folder is in `stores.json` (`ip`) and each photo is saved without it or a size; the app asks the store's image server for the size it needs (200 for lists, 900 for cards, 2000 for zoom). Longer details (description, sold-out sizes, colours, maker) are in `catalog/details/000.json`–`127.json`, chosen by a hash of the piece's id, and loaded only when a piece is opened (about 30–50 KB each). `catalog.yml` can also be run with `target: preview` to build into the `catalog-preview` branch without publishing.

Ralph Lauren and J.Crew themselves don't publish their products this way, so they stay as search links on "Find similar in other stores".

## Live test

`.github/workflows/live-test.yml` runs the real app against the real worker (Actions → live test → Run workflow). It signs in with a short-lived GitHub token for this repo (no stored secret), swipes through eight cards with a fixed brief, then flips through a card's photos, opens its details and the full-screen photo (double-tap zoom), saves it and opens Saved; it saves timings, errors, screenshots and the AI photos to the `live-results` branch. One run uses roughly 1,000–1,500 of the 10,000 daily neurons.
