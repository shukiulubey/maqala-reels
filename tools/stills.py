"""Render a few still frames of a reel (fast check before a full render).

usage: python tools/stills.py work/<job>/data.json 0.8 4 12 ...
"""
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
data_path = Path(sys.argv[1])
times = [float(x) for x in sys.argv[2:]] or [1.0]
data = json.loads(data_path.read_text(encoding="utf-8"))

with sync_playwright() as p:
    b = p.chromium.launch(args=["--allow-file-access-from-files"])
    page = b.new_page(viewport={"width": 1080, "height": 1920})
    page.goto((ROOT / "template" / "reel.html").as_uri())
    page.evaluate("d => window.init(d)", data)
    for t in times:
        page.evaluate("t => window.renderAt(t)", t)
        out = data_path.with_name(f"still_{t:05.2f}.jpg")
        page.screenshot(path=str(out), type="jpeg", quality=85)
        print(out)
    b.close()
