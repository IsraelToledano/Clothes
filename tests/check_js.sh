#!/bin/sh
# Syntax check of the app's main script (the biggest <script> in index.html) and the worker.
cd "$(dirname "$0")/.."
python3 - <<'PY'
import re
s = open("index.html").read()
blocks = re.findall(r"<script(?![^>]*src)[^>]*>(.*?)</script>", s, re.S)
open("/tmp/drape-app.js", "w").write(max(blocks, key=len))
PY
node --check /tmp/drape-app.js && node --check worker/worker.js && echo "js ok"
