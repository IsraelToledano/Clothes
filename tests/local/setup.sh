#!/bin/sh
# One-time setup for the local tests: Playwright + Chromium, and the two fonts for screenshots.
set -e
cd "$(dirname "$0")"
pip install playwright --break-system-packages -q 2>/dev/null || pip install playwright -q
python3 -m playwright install chromium
mkdir -p .fonts && npm i --prefix .fonts --silent @fontsource-variable/bodoni-moda @fontsource-variable/jost || echo "fonts skipped: screenshots use system fonts"
python3 mkimg.py
