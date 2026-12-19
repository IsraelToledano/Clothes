#!/usr/bin/env python3
"""Drape's catalog shows clothes, never a person: which store photos have someone in them.

Two free models run on the GitHub Actions machine (no key, no AI allowance): a person detector (Ultralytics YOLO11s)
catches a model seen whole or mostly, and CLIP (ViT-B-16, DFN-2B) catches what the detector misses: a close-up of a
chest, a hand, legs and feet in the shoes. A photo either of them calls a person is left out; a piece with no photo of
it alone is left out of the catalog. Tried on 288 store photos labelled by eye (Dec 2026): every photo with a person
caught, about 1 in 10 photos of the clothes alone left out too.

Verdicts are kept by photo address (people-cache.json: 0 the piece alone, 1 a person), so each day only new photos
are looked at.

  python3 scripts/people-check.py check  --catalog catalog --cache people-cache.json --shard 0/20 --out v-0.json
  python3 scripts/people-check.py apply  --catalog catalog --cache people-cache.json v-*.json
  python3 scripts/people-check.py sample --catalog catalog --n 288 --out sample   (contact sheets, to check by eye)
"""
import argparse, concurrent.futures as cf, glob, hashlib, io, json, os, random, re, time, urllib.request

YOLO_MODEL, YOLO_MIN = "yolo11s.pt", 0.45                   # a person, seen by the detector
CLIP_MODEL, CLIP_MIN = ("ViT-B-16", "dfn2b"), 0.12           # a person, by CLIP's reading
SIZE = 512
PERSON_TXT = ["a photo of a man wearing clothes", "a fashion model posing", "a close-up of a person's body wearing a garment",
              "a person's hand", "a person's legs and feet", "a man's face", "a person's neck and chest in a shirt", "a man's torso"]
ALONE_TXT = ["a product photo of a garment alone on a plain background", "a flat lay of clothing", "a shirt on a hanger",
             "a close-up of fabric texture", "a pair of shoes on a white background", "a garment on an invisible ghost mannequin",
             "a folded garment", "an accessory on a plain background", "a close-up of a button or a label on clothing"]


def key(url):
    return hashlib.sha1(url.encode()).hexdigest()[:12]


def type_file(t):
    return re.sub(r"[^a-z]+", "-", t.lower()) + ".json"   # as the build names them


def load_catalog(cat):
    stores = json.load(open(os.path.join(cat, "stores.json")))
    types = {f: json.load(open(f)) for f in sorted(glob.glob(os.path.join(cat, "*.json"))) if os.path.basename(f) != "stores.json"}
    details = {f: json.load(open(f)) for f in sorted(glob.glob(os.path.join(cat, "details", "*.json")))}
    return stores, types, details


def photos_of(stores, details):
    """A piece's photos as (as saved, full address), in the store's order."""
    ip = [s.get("ip", "") for s in stores["stores"]]
    more = {pid: m.get("mi", []) for d in details.values() for pid, m in d.items()}
    def of(x):
        pre = ip[x["s"]] if x["s"] < len(ip) else ""
        return [(u, u if u.startswith("http") else pre + u) for u in x["im"] + more.get(x["id"], [])]
    return of


def all_urls(cat):
    stores, types, details = load_catalog(cat)
    of = photos_of(stores, details)
    return list(dict.fromkeys(full for items in types.values() for x in items for _, full in of(x)))


def fetch(u):
    from PIL import Image
    s = u + ("&" if "?" in u else "?") + "width=" + str(SIZE) if ("cdn.shopify.com" in u or "/cdn/shop/" in u) else u
    for attempt in range(3):
        try:
            req = urllib.request.Request(s, headers={"User-Agent": "Mozilla/5.0 (compatible; Drape catalog)"})
            with urllib.request.urlopen(req, timeout=20) as r:
                im = Image.open(io.BytesIO(r.read())).convert("RGB")
            im.thumbnail((SIZE, SIZE))
            return im
        except Exception:  # noqa: BLE001 - any failure: tried again, then left for the next run
            time.sleep(1 + attempt * 2)
    return None


class Judge:
    def __init__(self):
        import open_clip, torch
        from ultralytics import YOLO
        self.torch, self.yolo = torch, YOLO(YOLO_MODEL)
        self.clip, _, self.pre = open_clip.create_model_and_transforms(CLIP_MODEL[0], pretrained=CLIP_MODEL[1])
        self.clip.eval()
        with torch.no_grad():
            t = self.clip.encode_text(open_clip.get_tokenizer(CLIP_MODEL[0])(PERSON_TXT + ALONE_TXT))
        self.txt = t / t.norm(dim=-1, keepdim=True)

    def scores(self, ims):
        """Per photo: (the detector's highest person confidence, CLIP's person share, or None when not needed)."""
        res = self.yolo.predict(ims, imgsz=640, conf=0.05, classes=[0], verbose=False)
        y = [max([float(c) for c in r.boxes.conf.tolist()] or [0.0]) for r in res]
        ask = [i for i, v in enumerate(y) if v < YOLO_MIN]
        c = [None] * len(ims)
        if ask:
            with self.torch.no_grad():
                f = self.clip.encode_image(self.torch.stack([self.pre(ims[i]) for i in ask]))
                p = (100 * (f / f.norm(dim=-1, keepdim=True)) @ self.txt.T).softmax(dim=-1)
            for i, row in zip(ask, p):
                c[i] = float(row[:len(PERSON_TXT)].sum())
        return list(zip(y, c))

    def person(self, ims):
        return [int(y >= YOLO_MIN or (c or 0) >= CLIP_MIN) for y, c in self.scores(ims)]


def check(a):
    cache = json.load(open(a.cache)) if os.path.exists(a.cache) else {}
    i, n = (int(v) for v in a.shard.split("/"))
    new = [u for u in all_urls(a.catalog) if key(u) not in cache]
    mine = [u for u in new if int(key(u)[:6], 16) % n == i]
    print(f"shard {i}/{n}: {len(mine)} photos to look at ({len(new)} new in all, {len(cache)} known)", flush=True)
    judge, verdicts, t0, CH = Judge(), {}, time.time(), 64
    with cf.ThreadPoolExecutor(24) as pool:
        nxt = pool.map(fetch, mine[0:CH]) if mine else None
        for s in range(0, len(mine), CH):
            chunk, ims = mine[s:s + CH], list(nxt)
            nxt = pool.map(fetch, mine[s + CH:s + 2 * CH]) if s + CH < len(mine) else None   # the next ones download meanwhile
            ok = [(u, im) for u, im in zip(chunk, ims) if im is not None]
            for b in range(0, len(ok), 16):
                part = ok[b:b + 16]
                for (u, _), v in zip(part, judge.person([im for _, im in part])):
                    verdicts[key(u)] = v
            if (s // CH) % 20 == 0:
                print(f"  {s + len(chunk)}/{len(mine)}  {(s + len(chunk)) / max(1, time.time() - t0):.1f}/s", flush=True)
            if a.deadline and time.time() - t0 > a.deadline * 60:
                print("  out of time: the rest are looked at in the next run", flush=True)
                break
    json.dump(verdicts, open(a.out, "w"), separators=(",", ":"))
    print(f"shard {i}/{n}: {len(verdicts)} looked at ({sum(verdicts.values())} with a person) in {time.time() - t0:.0f}s", flush=True)


def apply(a):
    cache = json.load(open(a.cache)) if os.path.exists(a.cache) else {}
    for f in a.verdicts:
        cache.update(json.load(open(f)))
    stores, types, details = load_catalog(a.catalog)
    of = photos_of(stores, details)
    more = {pid: (f, m) for f, d in details.items() for pid, m in d.items()}
    st = {"pieces": 0, "kept": 0, "onlyPeople": 0, "notYet": 0, "photos": 0, "photosKept": 0}
    counts = {}
    for f, items in types.items():
        keep = []
        for x in items:
            st["pieces"] += 1
            ph = of(x)
            st["photos"] += len(ph)
            good = [u for u, full in ph if cache.get(key(full)) == 0]
            if not good:
                st["notYet" if any(key(full) not in cache for _, full in ph) else "onlyPeople"] += 1
                if x["id"] in more:
                    details[more[x["id"]][0]].pop(x["id"], None)
                continue
            st["photosKept"] += len(good)
            x["im"] = good[:3]
            x.pop("pn", None)
            m = more.get(x["id"], (None, {}))[1]
            m.pop("mi", None)
            if len(good) > 3:
                x["pn"], m["mi"] = len(good), good[3:]
            keep.append(x)
        st["kept"] += len(keep)
        counts[os.path.basename(f)] = len(keep)
        json.dump(keep, open(f, "w"), separators=(",", ":"))
    json.dump(cache, open(a.cache, "w"), separators=(",", ":"))
    if st["kept"] < st["pieces"] * 0.2:   # something went wrong (the models didn't run): yesterday's catalog stays
        raise SystemExit(f"Only {st['kept']} of {st['pieces']} pieces kept: not published")
    for f, d in details.items():
        json.dump(d, open(f, "w"), separators=(",", ":"))
    json.dump(cache, open(a.cache, "w"), separators=(",", ":"))
    stores["counts"] = {t: counts.get(type_file(t), c) for t, c in stores.get("counts", {}).items()}
    stores["people"] = dict(st, models=f"{YOLO_MODEL} >= {YOLO_MIN} or CLIP {'/'.join(CLIP_MODEL)} >= {CLIP_MIN}")
    json.dump(stores, open(os.path.join(a.catalog, "stores.json"), "w"), indent=1)
    print(json.dumps(stores["people"]))


def sample(a):
    """Contact sheets of a sample with both scores, to check the models by eye."""
    from PIL import Image, ImageDraw
    urls = all_urls(a.catalog)
    random.seed(a.seed)
    pick = random.sample(urls, min(a.n, len(urls)))
    with cf.ThreadPoolExecutor(24) as pool:
        ok = [(u, im) for u, im in zip(pick, pool.map(fetch, pick)) if im is not None]
    judge, sc = Judge(), []
    for b in range(0, len(ok), 16):
        sc += judge.scores([im for _, im in ok[b:b + 16]])
    os.makedirs(a.out, exist_ok=True)
    T, cols, rows = 200, 6, []
    for s in range(0, len(ok), 36):
        part = ok[s:s + 36]
        sheet = Image.new("RGB", (cols * T, ((len(part) + cols - 1) // cols) * (T + 30)), "white")
        d = ImageDraw.Draw(sheet)
        for j, (u, im) in enumerate(part):
            t = im.copy(); t.thumbnail((T, T))
            x, y = (j % cols) * T, (j // cols) * (T + 30)
            sheet.paste(t, (x + (T - t.width) // 2, y))
            yv, cv = sc[s + j]
            person = yv >= YOLO_MIN or (cv or 0) >= CLIP_MIN
            d.text((x + 4, y + T + 6), f"#{s + j} {'PERSON' if person else 'alone'} y{yv:.2f} c{(cv if cv is not None else -1):.2f}", fill="red" if person else "black")
            rows.append({"n": s + j, "url": u, "yolo": yv, "clip": cv, "person": person})
        sheet.save(os.path.join(a.out, f"sheet-{s // 36:02d}.jpg"), quality=80)
    json.dump(rows, open(os.path.join(a.out, "scores.json"), "w"), indent=0)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    sp = p.add_subparsers(dest="cmd", required=True)
    c = sp.add_parser("check"); c.add_argument("--catalog", default="catalog"); c.add_argument("--cache", default="people-cache.json")
    c.add_argument("--shard", default="0/1"); c.add_argument("--out", required=True); c.add_argument("--deadline", type=float, default=0)
    ap = sp.add_parser("apply"); ap.add_argument("--catalog", default="catalog"); ap.add_argument("--cache", default="people-cache.json"); ap.add_argument("verdicts", nargs="*")
    s = sp.add_parser("sample"); s.add_argument("--catalog", default="catalog"); s.add_argument("--n", type=int, default=288)
    s.add_argument("--seed", type=int, default=7); s.add_argument("--out", default="sample")
    a = p.parse_args()
    {"check": check, "apply": apply, "sample": sample}[a.cmd](a)
