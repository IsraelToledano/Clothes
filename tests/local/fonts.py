# Serve the app's fonts (Libre Bodoni since 1.20, Jost) to the page from local files: the sandbox can't reach Google Fonts.
import os
# Fonts come from npm (see setup.sh); without them the page falls back to system fonts and tests still run.
NM = os.environ.get("DRAPE_FONTS", os.path.dirname(os.path.abspath(__file__)) + "/.fonts/node_modules/")
LB = NM + "@fontsource/libre-bodoni/files/libre-bodoni-latin-"
CSS = "".join("@font-face{font-family:'Libre Bodoni';font-style:%s;font-weight:%d;font-display:block;src:url(https://fonts.local/lb-%d-%s.woff2) format('woff2')}\n" % (st, w, w, st) for w in (400, 500, 600) for st in ("normal", "italic"))
CSS += "@font-face{font-family:'Jost';font-style:normal;font-weight:100 900;font-display:block;src:url(https://fonts.local/jost.woff2) format('woff2')}\n"
FILES = {"lb-%d-%s.woff2" % (w, st): LB + "%d-%s.woff2" % (w, st) for w in (400, 500, 600) for st in ("normal", "italic")}
FILES["jost.woff2"] = NM + "@fontsource-variable/jost/files/jost-latin-wght-normal.woff2"
async def use_fonts(page):
    if not os.path.isdir(NM): return
    await page.route("**/fonts.googleapis.com/**", lambda r: r.fulfill(status=200, headers={"Content-Type": "text/css", "Access-Control-Allow-Origin": "*"}, body=CSS))
    async def f(route):
        name = route.request.url.rsplit("/", 1)[-1]
        await route.fulfill(status=200, headers={"Content-Type": "font/woff2", "Access-Control-Allow-Origin": "*"}, body=open(FILES[name], "rb").read())
    await page.route("https://fonts.local/**", f)
