# 1.38: pictures stop at their share of the free AI (in any 24 hours) while text calls, FitBite's food log among them, go on.
import json, os, subprocess, urllib.request, urllib.error
HERE = os.path.dirname(os.path.abspath(__file__)); OUT = HERE + "/out/"; os.makedirs(OUT, exist_ok=True)
from PIL import Image
Image.new("RGB", (64, 64), (200, 200, 200)).save(OUT + "s.jpg")
W = "http://127.0.0.1:8792"
def call(path, body=None):
    r = urllib.request.Request(W + path, data=body, headers={"Origin": "http://localhost:8000", "X-Drape-Code": "x"})
    try: x = urllib.request.urlopen(r); return x.status, x.read()
    except urllib.error.HTTPError as e: return e.code, e.read()
def setm(**k): call("/__set", json.dumps(k).encode())
def draws(): return sum("draw" in x for x in json.loads(call("/__log")[1])["log"])
srv = subprocess.Popen(["node", HERE + "/worker_server.mjs", "8792", OUT + "s.jpg"], stdout=subprocess.PIPE); srv.stdout.readline()
try:
    img = lambda n: call("/image?code=x&q=fast&p=shirt+" + str(n))
    setm(share=300)
    a = [img(n)[0] for n in range(2)]; s, b = img(3); print("1.", a, s, b.decode()[:120])
    assert a == [200, 200] and s == 429 and "Drape's share" in b.decode() and not any(x in b.decode() for x in ("allowance", "neurons")) and draws() == 2
    setm(days=2); assert img(4)[0] == 200, "a day later there is room again"
    setm(mode="out"); s, b = img(5); assert s == 429 and "allowance" in b.decode(); setm(mode="")
    assert img(6)[0] == 200, "a call that drew nothing gives its share back"
    print("OK")
finally: srv.kill()
