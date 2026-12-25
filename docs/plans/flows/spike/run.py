"""Runs each PoC test on a fresh page in headless Chrome and prints one JSON line a test."""

from __future__ import annotations

import json
import sys

from playwright.sync_api import sync_playwright

RUNS = [
    ("cytoscape", {"stages": 10, "per": 30}),
    ("elk", {"stages": 10, "per": 30}),
    ("elk", {"stages": 10, "per": 100}),
    ("elk_reshape", {}),
    ("elk_reshape", {"interactive": True}),
    ("elk_cross", {}),
    ("dagre", {"stages": 10, "per": 30}),
    ("dagre", {"stages": 10, "per": 100}),
    ("echarts", {"tooltip": True}),
    ("echarts", {"tooltip": False}),
    ("echarts", {"tooltip": "rich"}),
    ("d3_shapes", {}),
    ("tokens_svg", {"n": 200}),
    ("tokens_svg", {"n": 1000}),
    ("tokens_svg", {"n": 5000}),
    ("tokens_canvas", {"n": 200}),
    ("tokens_canvas", {"n": 1000}),
    ("tokens_canvas", {"n": 5000}),
    ("tokens_canvas", {"n": 20000}),
    ("stream", {}),
    ("frame", {}),
]

only = set(sys.argv[1:])
with sync_playwright() as p:
    browser = p.chromium.launch(executable_path="/usr/bin/google-chrome", headless=True, args=["--no-sandbox"])
    for name, args in RUNS:
        if only and name not in only:
            continue
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        errors: list[str] = []
        page.on("console", lambda m, errors=errors: errors.append(m.text[:160]) if m.type == "error" else None)
        page.on("pageerror", lambda e, errors=errors: errors.append(str(e)[:160]))
        page.goto("http://127.0.0.1:8811/")
        out = page.evaluate("([n, a]) => window.run(n, a)", [name, args])
        out["console_errors"] = errors[:4]
        print(json.dumps(out, ensure_ascii=False))
        page.close()
    browser.close()
