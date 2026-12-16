# Serve Bodoni Moda and Jost to the page from local files (the sandbox can't reach Google Fonts).
import os
# Fonts come from npm (see setup.sh); without them the page falls back to system fonts and tests still run.
F = os.environ.get("DRAPE_FONTS", os.path.dirname(os.path.abspath(__file__)) + "/.fonts/node_modules/@fontsource-variable/")
CSS = """
@font-face{font-family:'Bodoni Moda';font-style:normal;font-weight:400 900;font-display:block;src:url(https://fonts.local/bodoni-n.woff2) format('woff2')}
@font-face{font-family:'Bodoni Moda';font-style:italic;font-weight:400 900;font-display:block;src:url(https://fonts.local/bodoni-i.woff2) format('woff2')}
@font-face{font-family:'Jost';font-style:normal;font-weight:100 900;font-display:block;src:url(https://fonts.local/jost.woff2) format('woff2')}
"""
FILES = {"bodoni-n.woff2": F + "bodoni-moda/files/bodoni-moda-latin-standard-normal.woff2", "bodoni-i.woff2": F + "bodoni-moda/files/bodoni-moda-latin-standard-italic.woff2", "jost.woff2": F + "jost/files/jost-latin-wght-normal.woff2"}
async def use_fonts(page):
    if not os.path.isdir(F): return
    await page.route("**/fonts.googleapis.com/**", lambda r: r.fulfill(status=200, headers={"Content-Type": "text/css", "Access-Control-Allow-Origin": "*"}, body=CSS))
    async def f(route):
        name = route.request.url.rsplit("/", 1)[-1]
        await route.fulfill(status=200, headers={"Content-Type": "font/woff2", "Access-Control-Allow-Origin": "*"}, body=open(FILES[name], "rb").read())
    await page.route("https://fonts.local/**", f)
