#!/bin/sh
# Runs every local test against the app served from the repo root on http://localhost:8000.
# Usage: tests/local/run_all.sh            (all)      tests/local/run_all.sh run34 run35   (some)
cd "$(dirname "$0")"
ROOT=$(cd ../.. && pwd)
if ! curl -s -o /dev/null http://localhost:8000/index.html; then
  (cd "$ROOT" && nohup python3 -m http.server 8000 --bind 127.0.0.1 >/dev/null 2>&1 &) ; sleep 1
fi
LIST=${*:-$(ls run*.py | sed 's/\.py$//')}
pass=0; fail=0; failed=""
for t in $LIST; do
  if timeout 300 python3 "$t.py" > "out/$t.log" 2>&1; then pass=$((pass+1)); echo "ok    $t"
  else fail=$((fail+1)); failed="$failed $t"; echo "FAIL  $t  (see tests/local/out/$t.log)"; tail -5 "out/$t.log" | cut -c1-300; fi
done
echo "passed $pass, failed $fail$failed"
[ $fail -eq 0 ]
