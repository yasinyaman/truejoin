"""The flow screen driven from Python over Chrome's own protocol: the trial of A2.6.

    PYTHONPATH=. uv run --frozen python docs/plans/flows/spike/screen/serve.py --port 8851 &
    uv run --frozen python docs/plans/flows/spike/smoke/trial.py http://127.0.0.1:8851

Needs what the lock gives (`websockets`, `httpx`) and a Chrome or Chromium: `TRUEJOIN_CHROME`
names one, otherwise the usual names are looked for. Exits 0 when every threshold of
THRESHOLDS.md that it reads held, 1 when one did not, 3 when there is no browser.
The key is a made-up sample of serve.py.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from itertools import count
from pathlib import Path

import httpx
from websockets.sync.client import connect

KEY = "sample-screen-reader"
NAMES = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome")
FIRST = """
sessionStorage.setItem('truejoin-console-key', %s);
window.violations = [];
document.addEventListener('securitypolicyviolation', (e) =>
  window.violations.push(e.violatedDirective + ' ' + e.blockedURI));
"""
FRAMES = """
new Promise((done) => {
  const at = [];
  const one = (now) => { at.push(now); now - at[0] < 2000 ? requestAnimationFrame(one) : done(JSON.stringify(at)); };
  requestAnimationFrame(one);
})
"""


def chrome() -> str | None:
    said = os.environ.get("TRUEJOIN_CHROME")
    if said is not None:
        return said if Path(said).is_file() else None
    return next((found for name in NAMES if (found := shutil.which(name))), None)


class Browser:
    """One Chrome, one page, spoken to over the protocol; closed and cleaned when left."""

    def __init__(self, binary: str) -> None:
        self.folder = tempfile.mkdtemp(prefix="truejoin-smoke-")
        flags = ["--headless=new", "--remote-debugging-port=0", f"--user-data-dir={self.folder}"]
        flags += ["--no-first-run", "--disable-background-networking", "--disable-gpu"]
        # Nothing but this machine: Chrome asks its makers for updates otherwise.
        flags += ["--disable-component-update", "--disable-sync", "--disable-default-apps"]
        flags += ["--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1"]
        if os.geteuid() == 0:
            flags.append("--no-sandbox")  # Chrome refuses to start as root with its sandbox
        self.process = subprocess.Popen(
            [binary, *flags, "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )
        port_file = Path(self.folder) / "DevToolsActivePort"
        until = time.monotonic() + 15
        while not port_file.exists() or len(port_file.read_text().split()) < 2:
            if time.monotonic() > until or self.process.poll() is not None:
                self.close()
                raise RuntimeError("Chrome did not open its protocol port")
            time.sleep(0.05)
        port, path = port_file.read_text().split()
        self.opened = connect(f"ws://127.0.0.1:{port}{path}", max_size=None)
        self.socket = self.opened.__enter__()
        self.ids = count(1)
        self.session: str | None = None
        target = self.call("Target.createTarget", url="about:blank")["targetId"]
        self.session = self.call("Target.attachToTarget", targetId=target, flatten=True)["sessionId"]

    def call(self, method: str, **params: object) -> dict:
        asked = next(self.ids)
        message = {"id": asked, "method": method, "params": params}
        if self.session:
            message["sessionId"] = self.session
        self.socket.send(json.dumps(message))
        while True:
            answer = json.loads(self.socket.recv(timeout=30))
            if answer.get("id") == asked:
                if "error" in answer:
                    raise RuntimeError(f"{method}: {answer['error']['message']}")
                return answer["result"]

    def read(self, expression: str, wait: bool = False) -> object:
        got = self.call("Runtime.evaluate", expression=expression, awaitPromise=wait, returnByValue=True)
        if "exceptionDetails" in got:
            raise RuntimeError(got["exceptionDetails"]["text"])
        return got["result"].get("value")

    def until(self, expression: str, seconds: float = 20) -> None:
        end = time.monotonic() + seconds
        while not self.read(expression):
            if time.monotonic() > end:
                raise TimeoutError(expression)
            time.sleep(0.05)

    def close(self) -> None:
        try:
            if getattr(self, "socket", None):
                self.call("Browser.close")
                self.opened.__exit__(None, None, None)
        except Exception:  # noqa: BLE001 - it is going away either way
            pass
        try:
            self.process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()
        shutil.rmtree(self.folder, ignore_errors=True)


def main(site: str) -> int:
    binary = chrome()
    if binary is None:
        print("no browser: no Chrome or Chromium was found (TRUEJOIN_CHROME names one)")
        return 3
    kept = True

    def said(name: str, held: bool, what: str) -> None:
        nonlocal kept
        kept &= held
        print(f"{'held    ' if held else 'NOT HELD'} {name}: {what}")

    version = subprocess.run([binary, "--version"], capture_output=True, text=True).stdout.strip()
    print(f"{version}, headless, 1336 x 960, {os.cpu_count()} cores; not the owner's machine")
    began = time.monotonic()
    browser = Browser(binary)
    try:
        browser.call("Page.enable")
        browser.call("Emulation.setDeviceMetricsOverride", width=1336, height=960, deviceScaleFactor=1, mobile=False)
        browser.call("Page.addScriptToEvaluateOnNewDocument", source=FIRST % json.dumps(KEY))
        browser.call("Page.navigate", url=f"{site}/ui#flows/supply-chain")
        browser.until("document.querySelectorAll('.flow-place .flow-stock').length > 0 && !!document.querySelector('.flow-tile .big')?.textContent")
        boxes = browser.read("document.querySelectorAll('.flow-place').length")
        tile = browser.read("document.querySelector('.flow-tile .big').textContent")
        browser.until("!!document.querySelector('.flow-weeks table')")
        frames = json.loads(browser.read(FRAMES, wait=True))
        asked = browser.read("performance.getEntriesByType('resource').map((r) => r.name).filter((n) => n.includes('/metrics')).join(' ')").split()
        outside = browser.read("performance.getEntriesByType('resource').map((r) => r.name).filter((n) => !n.startsWith(location.origin)).length")
        seen = browser.read("window.violations.length")
        lines = browser.read("window.violations.join('; ')")
        browser.read("document.body.appendChild(document.createElement('i')).setAttribute('style', 'color: red')")
        time.sleep(0.2)
        planted = browser.read("window.violations.length") - seen
        policy = httpx.get(f"{site}/ui").headers.get("content-security-policy", "")
    finally:
        browser.close()
    took = time.monotonic() - began

    with httpx.Client(base_url=f"{site}/api/v1", headers={"X-API-Key": KEY}) as routes:
        look = routes.get("/flows/supply-chain", params={"database": "supply"}).json()
        figures = routes.get(next(a for a in asked if "by=place" in a)).json()
    places, counted = len(look["places"]), figures["counted"]["value"]
    gaps = sorted(b - a for a, b in zip(frames, frames[1:]))
    p95 = gaps[int(len(gaps) * 0.95) - 1]

    said("D2", boxes == places and str(tile).replace(",", "") == str(counted), f"boxes {boxes}, places by the route {places}; first tile {tile!r}, counted by the route {counted}")
    said("D3", seen == 0 and "style-src 'self'" in policy, f"violations on the product's screen: {seen} {lines}; the policy served: {policy[:60]}...")
    said("D4", planted >= 1, f"a planted style attribute was seen as {planted} violation(s)")
    said("D5", len(frames) >= 30, f"{len(frames)} frames in two seconds; p95 {p95:.1f} ms (read, not a threshold of the test)")
    said("D6", took <= 20, f"browser opened, read and closed in {took:.1f} s")
    said("D9", outside == 0, f"addresses the page asked that are not the server's: {outside} (added after the first run: Chrome itself called an update host; it is now started with every other name unresolvable)")
    left = subprocess.run(["pgrep", "-f", browser.folder], capture_output=True, text=True).stdout.split()
    said("D8", not left and not Path(browser.folder).exists(), f"Chrome processes left: {len(left)}; profile folder left: {Path(browser.folder).exists()}")
    return 0 if kept else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8851"))
