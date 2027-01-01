# Drape — notes for Claude

Drape is a personal menswear app (a PWA on the owner's phone): a closet of his own clothes from photos,
looks from that closet, and a swipe search through real products from real stores to find a style.

- App: https://israeltoledano.github.io/Clothes/ (GitHub Pages, this repo, branch `main`)
- AI server: https://clothes.srul7022.workers.dev (Cloudflare Worker in `worker/`, deployed by Cloudflare's GitHub build on push)
- History of what each version added: `README.md` (newest sections first under "Real products").

## Rules from the owner

- **100% free.** No API keys, no credit card, no paid plans. Use what's already here: Workers AI (free daily
  allowance, about 10,000 neurons), Workers KV (free tier), GitHub Pages and Actions, and keyless public APIs
  (e.g. Open-Meteo for weather, free for non-commercial use, needs attribution).
- **Full test before saying it works**: the local suite (`tests/local`) and the live test on GitHub Actions,
  results read. Only then report it as done.
- **Privacy.** The repo and its `live-results` branch are public. Never commit personal photos, report files,
  or closet contents. Tests use drawn images only (`tests/local/mkimg.py`). Backups of the closet live in
  Cloudflare KV, not in git.
- **Replies in Hebrew, right to left** (wrap in `<div dir="rtl" align="right">`), short. He's a product manager:
  give the outcome, not a recap of steps.
- **Design**: the "Maison" look (1.18, warmed in 1.20) — a warm ivory page (`#F7F2E9`), near-black ink, warm
  greys, Libre Bodoni (names, headings) + Jost (text), square edges, a lot of air. Clean, prestigious, minimal (Dior, Chanel, Vogue), never utilitarian or crowded. Text must
  be easy to read. Since 1.43: text and icons on the page's 20px margin, `--ink` and never pure black, nothing to press under the
  round Claude button or a message (`run60` checks).
- **A piece's page stays short** (1.35): one photo button ("Studio photo"), "Add photos" (labels too), little text. Send to Claude is only
  the round button over every screen (`askFabInit`). A photo on its way shows a clock (`photoWaits`), never a red dot; a refused one its own mark (`photoRefused`, 1.36). His words on a studio photo (`fix`, then `told`) go with every drawing.
- **True colour and cloth.** An AI photo of a piece must match the owner's own photo of it in shade and fabric, before
  anything else (since 1.33: `/piece-look` + `studioColour`). Never draw from a colour word alone; never whiter, cleaner or smoother.
- **Clothes only in photos, never a model.** Every photo of a garment the app shows (the closet, its pieces'
  pages, looks, the swipe search's store products, search results) shows the garment alone: no model, no person,
  no face, hands, legs or feet. Best: the official shop's packshot (flat lay, ghost mannequin, plain background);
  else an AI-drawn studio photo of the garment alone; else the garment cut out of his own photo (since 1.30); else no photo
  (the name) rather than one with a model. A piece with no photo is never offered in a look, and a piece is never cropped (since 1.32 the empty background around it is; since 1.32.1 the picture has the piece's own shape, on the page's own colour: no box, no white frame, the piece as big as possible). The
  catalog build drops store photos with a person in them (`scripts/people-check.py`, since 1.28). Only his own
  photos (try-on, inspiration, his photos of a piece on its page) may show a person.

## Map

- `index.html` — the whole app (HTML, CSS, JS in one file). `APP_VERSION`, `SERVER_EXPECTED` near the top of the
  script. Screens are `render*` functions (`renderHub`, `renderCloset`, `renderClosetItem`, `renderLooks`,
  `renderStart`, `renderExplore`...), actions are in the `ACTIONS` table (`data-act="..."`), `render()` redraws.
- Storage: `localStorage` keys `clothes:*`; per-person keys through `keyOf` (`PER_PERSON` list); `load(k, d)` /
  `save(k, v)`. Closet photos in IndexedDB, key `${person}|${itemId}|${n}`. A closet item has `photos` (count),
  `web` / `webSrc` (shop photos kept), `cover` (chosen main), `studio` (drawn studio photo), `labels`, `sameAs`,
  `claude` ("" | "asked" | "done"), and the text fields (name, brand, model, colour, fabric, kind, pattern, fit,
  size, type, formality 1-5, details[], info, links[]).
- `sw.js` — service worker; its cache name is `drape-vX.Y.Z` and must change with every app version.
- `worker/worker.js` — the AI server (`SERVER_VERSION`). Routes are listed in README ("AI server"): ideas and
  photos, `/outfits` (looks from the closet, Gemma 4 with Llama as backup), `/studio` (FLUX.2 klein studio photos),
  try-on, label reading, `/backup`, `/inbox`...
- `tests/live.mjs` + `.github/workflows/live-test.yml` — the live test: the real app against the real worker.
- `tests/local/` — Playwright tests against a mocked worker (see its README).
- `.github/workflows/claude-inbox.yml` — sends Claude's closet updates into the app.
- `.github/workflows/night.yml` — the night run (since 1.34): the server makes the photos the app left with it (marked = `studioRedo`,
  then missing). Its log is public: counts only. `nightSync` / `nightMark` in the app; `tests/local/run50.py` runs the real worker.
- `catalog/`, `scripts/build-catalog.mjs`, `catalog.yml`, `store-probe.yml` — the product catalog from stores.

## Ship a change

1. Bump `APP_VERSION` and the cache name in `sw.js` (and `SERVER_VERSION` in the worker if it changed; raise
   `SERVER_EXPECTED` only if the app needs the new server). Add a README section for the version.
2. `tests/check_js.sh` (syntax of the app's script and the worker).
3. `tests/local/run_all.sh` — everything passes. Add a test for the new feature (`runNN.py`, next number).
4. Commit with the usual footer, `git push origin main`.
5. Wait for the check runs `deploy` (Pages) and `Workers Builds: clothes` to complete:
   `gh api repos/IsraelToledano/Clothes/commits/$(git rev-parse HEAD)/check-runs --jq '.check_runs[] | [.name, .status, .conclusion] | @tsv'`
6. Start the live test (GraphQL isn't available here, so `gh workflow run` fails: use the REST API):
   `gh api -X POST repos/IsraelToledano/Clothes/actions/workflows/live-test.yml/dispatches -f ref=main`, wait
   (`gh api "repos/IsraelToledano/Clothes/actions/workflows/live-test.yml/runs?per_page=1" --jq '.workflow_runs[0] | [.status, .conclusion] | @tsv'`),
   then `git fetch origin live-results && git show origin/live-results:live-results/summary.md`
   (screenshots are in the same folder). Check the deployed version shown there is the new one.
   It asks the real AI only for calls whose code changed or that never passed (the owner's rule: no AI on tests already
   done); the summary's `AI:` line says which. `-f "inputs[ai]=all"` repeats everything: only if he asks. `ai=none`: no AI.
   With the day's free AI used up, `-f "inputs[only]=cutout"` tests the cut-outs alone (no AI allowance); `only=colour`: a studio photo's colour (one drawing); `only=fix`: a photo corrected by his words (one drawing); `only=looks`: the AI stylist's looks on a made-up closet (two text calls).
7. Then tell the owner, in Hebrew.

## "Drape report"

The owner shares two files from the app: a screenshot and `drape-data-*.txt`. When the closet has pieces waiting
for Claude, the data holds a `CLAUDE TASK` with `PIECES` (each with its fields, `photo` and `more_photos` as data
URLs, often labels) and the rest of the closet (ids) for spotting doubles.

For each piece: read the labels, find the exact model online (brand, model name, colourway, article number), what
it's made of, and shop photos of the piece **alone** (flat lay, ghost mannequin, plain background; never a person
or a model; send none rather than one with a model), as direct `https://` image URLs. Don't guess a model from a
photo with no label: say what's unsure in `info`. Then send one update (`"packshots":true` tells the app the photos
show the piece alone, so one can be the main photo):

```json
{"kind":"drape-closet-update","packshots":true,"person":"Me","items":[{"id":"<piece id>",
  "set":{"name":"…","brand":"…","model":"…","colour":"…","fabric":"…","kind":"…","pattern":"…","fit":"…","size":"…","type":"<one of the app's types>","formality":3,"details":["…"]},
  "info":"2-3 sentences","links":[{"title":"…","url":"https://…"}],"photos":["https://…"],"same_as":"<id, only if it's a double>"}]}
```

```sh
gh api -X POST repos/IsraelToledano/Clothes/actions/workflows/claude-inbox.yml/dispatches -f ref=main \
  -f "inputs[person]=Me" -f "inputs[update]=$(gzip -c update.json | base64 -w0)"
# take one back before the app picks it up:  -f "inputs[drop]=<key>"   (the run's log prints "Waiting: <key> (n pieces)")
```

A studio photo in the wrong colour: read the shade off the owner's photo yourself (a flat, lit patch) and send
`"look":{"hex":"#…","colour":"light cool grey…","fabric":"thin cotton jersey, matte","solid":true,"box":[y1,x1,y2,x2 in 0-1000]}`:
the photo is recoloured on the phone at once, no AI (1.33.1); add `"redo_studio":"keep"` for a new drawing as well.

The app picks it up the next time it opens. Work on report files outside the repo and never commit them.
When you don't have a piece's id (e.g. it's still being added), put `"match": {"brand": "…", "types": ["…"], "words": ["…"]}`
in the item instead of `"id"`: the update waits on the phone until a piece fits (since 1.24). A report sent while a piece
is being added carries its photos in `META.adding`; to fill that piece in, match it with
`{"or": [{"adding": true}, {"brand": "…", "types": ["…"]}]}` (1.24.2): the form fills itself, or the saved piece gets it.

## Working here

- Other chats may have pushed: `git pull --rebase origin main` before starting, and read the newest README section.

- Local server: `python3 -m http.server 8000 --bind 127.0.0.1` from the repo root (`run_all.sh` starts it).
- The sandbox's network is limited: Google Fonts can't load, so `tests/local/setup.sh` installs the two fonts from
  npm for screenshots. Look at screenshots of anything visual before shipping.
- Studio photos are made by themselves when the closet opens; tests switch that off with
  `localStorage['clothes:studio-auto'] = '"off"'`.
