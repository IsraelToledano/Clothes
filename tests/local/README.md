# Local tests

Playwright (Python) against the app served from the repo root, with the AI server mocked at
`http://drape-ai.test`. Every picture they use is drawn (`mkimg.py`): this repo is public, so no real photos.

```sh
tests/local/setup.sh          # once: Playwright + Chromium, fonts for screenshots, the drawn images
tests/local/run_all.sh        # all tests (starts the local server on :8000 if needed)
tests/local/run_all.sh run34  # some
```

Screenshots and logs go to `tests/local/out/` (not in git). Look at the screenshots of anything visual.

| test | what it covers |
|---|---|
| run22 | Closet basics: add a piece from its photo and from a photo of you wearing it, find it in stores, read a label, export and import, people |
| run23 | Cloud backup and restore, an update from Claude by paste, shop photos, On me from the closet |
| run24 | A closet from 1.12 (never backed up) goes up by itself after the app opens |
| run25 | The image model's safety filter stops a try-on once: the app tries once more by itself |
| run26 | Claude's update in the inbox is applied when the app opens and taken out of the inbox |
| run27 | Home and its ways in; each comes back to Home |
| run28 | Claude's task carries each piece's other photos (labels) big enough to read, within a budget |
| run29 | Claude's update can set size, type and formality |
| run30 | Doubles: a pair of shoes is one piece; pieces you already have start unticked; same_as from Claude |
| run31 | Several photos of one piece: front + back + label, main photo, remove a photo, labels fill in fields |
| run32 | The 1.18 look: Home, the closet as a shop, a piece, Looks, Find something new (screenshots) |
| run33 | The other screens: cards, details, Saved, About you, people, adding a piece, the lightbox (screenshots) |
| run34 | Looks: AI looks (bad ids dropped), the fallback, love / not for me, occasions, looks with one piece |
| run35 | Studio photos: made by themselves one at a time, a shop photo wins, errors wait, off means none |
| run41 | Today's look: Love it (saved, again to undo), Not for me (another look), Edit (swap pieces, a top is needed, kept after a reload and once worn) |
| run42 | Studio photos (1.27): Claude first, every one checked (a bad one drawn again, then left out), old ones checked, 4 a day, Ask Claude again |
| run53 | 1.36: the mark of a refused photo, and saying what to change in a studio photo (real worker code, made-up AI) |
| run54 | 1.37: every look has shoes (and a layer on a cool day) |
| run56 | 1.39: layers in a look: Edit has a row per layer, a shirt goes open over a tee, suggested looks do it too |
| run57 | 1.40: Edit on the Looks screen: a suggested look, a kept one, one shown in both places |
| run58 | 1.41: nice photos first, in the closet and in the rows of Edit the look |
| run59 | 1.42: looks lean to pieces with a nice photo (the app's own, the AI stylist's with the real worker's prompt, Packing) |
| run60 | 1.43: the design pass: nothing under the round button or a message, the chosen tab's line, rows that fit narrow phones, a sheet comes up once |
