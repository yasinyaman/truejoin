"""The two figures of the screen that only a machine can give, read on the machine it runs on.

    PYTHONPATH=. uv run --frozen python docs/plans/flows/spike/screen/serve.py     (in one terminal)
    PYTHONPATH=. uv run --frozen python docs/plans/flows/spike/screen/owner.py     (in another)

How long the flow of fifty stages takes from its address to its first figures, and the time
between frames while its 1,000 dots move, against bench/flows/thresholds.yaml. Chrome is
opened in a window, as a person sees it; `--headless` opens none. It needs what the lock
gives and a Chrome or Chromium (`TRUEJOIN_CHROME` names one; on a Mac the application is
found where it is installed). Nothing is installed and nothing leaves the machine.

Exits 0 when both held, 1 when one did not, 2 when the sample server is not running, 3 when
there is no browser. The key is a made-up sample of serve.py.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import subprocess
import sys
from pathlib import Path

import httpx
import yaml

from tests.flows import browser as driving
from tests.flows.browser import Browser, chrome

KEY = "sample-screen-reader"
INSTALLED = (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
)
LIMITS = Path(__file__).parents[5] / "bench/flows/thresholds.yaml"
#: As measure.mjs has it: signed in, and the moment every box has its number and a tile is there.
FIRST = f"""
sessionStorage.setItem('truejoin-console-key', {json.dumps(KEY)});
const look = () => {{
  const drawn = document.querySelectorAll('.flow-place .flow-stock');
  if (drawn.length && document.querySelector('.flow-tile .big')?.textContent && !window.drawnAt) window.drawnAt = performance.now();
  if (!window.drawnAt) requestAnimationFrame(look);
}};
requestAnimationFrame(look);
"""
FRAMES = """
(async () => {
  const all = [...document.querySelectorAll('.flow-map .flow-dot')], at = () => all.map((d) => `${d.getAttribute('cx')} ${d.getAttribute('cy')}`);
  const before = at(), times = [];
  let last = null;
  await new Promise((done) => {
    const start = performance.now();
    const step = (now) => {
      if (last !== null) times.push(now - last);
      last = now;
      if (now - start < 10000) requestAnimationFrame(step);
      else done();
    };
    requestAnimationFrame(step);
  });
  const after = at();
  return { times, dots: all.length, moved: after.filter((a, i) => a !== before[i]).length };
})()
"""


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("site", nargs="?", default="http://127.0.0.1:8811")
    parser.add_argument("--headless", action="store_true")
    asked = parser.parse_args()
    binary = chrome() or next((one for one in INSTALLED if Path(one).is_file()), None)
    if "TRUEJOIN_CHROME" in os.environ:
        binary = chrome()
    if binary is None:
        print("no browser: no Chrome or Chromium was found (TRUEJOIN_CHROME names one)")
        return 3
    try:
        httpx.get(f"{asked.site}/health", trust_env=False).raise_for_status()
    except httpx.HTTPError:
        print(
            f"the sample server does not answer at {asked.site}; start it in another terminal:\n"
            "  PYTHONPATH=. uv run --frozen python docs/plans/flows/spike/screen/serve.py"
        )
        return 2
    if not asked.headless:
        driving.FLAGS = tuple(
            f for f in driving.FLAGS if f not in ("--headless=new", "--disable-gpu")
        )
        driving.FLAGS += ("--window-size=1336,1100",)
    limits = yaml.safe_load(LIMITS.read_text(encoding="utf-8"))["screen"]
    version = subprocess.run([binary, "--version"], capture_output=True, text=True).stdout.strip()
    how = "headless, no GPU asked for" if asked.headless else "in a window"
    print(
        f"{version}, {how}, 1336 x 960; {platform.system()} {platform.machine()}, {os.cpu_count()} cores"
    )
    kept = True

    def said(name: str, value: float, what: str) -> None:
        nonlocal kept
        held = value <= limits[name]["most"]
        kept &= held
        print(
            f"{'held    ' if held else 'NOT HELD'} {name}: {value} (at most {limits[name]['most']}) {what}"
        )

    address = f"{asked.site}/ui#flows/fifty-steps"
    with Browser(binary) as browser:
        browser.call(
            "Emulation.setDeviceMetricsOverride",
            width=1336,
            height=960,
            deviceScaleFactor=1,
            mobile=False,
        )
        browser.call("Page.addScriptToEvaluateOnNewDocument", source=FIRST)
        browser.call("Network.enable")
        took = []
        for _ in range(7):
            browser.call("Page.navigate", url="about:blank")
            browser.call("Network.clearBrowserCache")
            browser.call("Page.navigate", url=address)
            browser.until("!!window.drawnAt", seconds=60)
            took.append(browser.read("window.drawnAt") / 1000)
            if browser.read("document.querySelectorAll('.flow-place').length") != 50:
                raise RuntimeError("not fifty boxes")
        said(
            "first_figures_seconds",
            round(max(took), 2),
            f"the slowest of {len(took)}, each with an empty cache: {' '.join(f'{t:.2f}' for t in took)}",
        )
        browser.until("!!document.querySelector('.flow-weeks table')", seconds=60)
        browser.read("new Promise((done) => setTimeout(done, 1000))")
        got = browser.read(FRAMES)
        times = sorted(got["times"])
        part = lambda p: round(times[min(len(times) - 1, int(len(times) * p))], 1)  # noqa: E731
        said(
            "frame_ms_p95",
            part(0.95),
            f"{len(times)} frames in 10 s, median {part(0.5)}, longest {part(1)}; {got['dots']} dots drawn, {got['moved']} of them moved",
        )
        if got["dots"] < 1000 or got["moved"] < 1000:
            kept = False
            print("NOT HELD fewer than 1,000 dots moved")
    left = browser.left()
    print(
        f"left behind: {len(left)} Chrome processes, profile folder {'there' if browser.folder.exists() else 'gone'}"
    )
    return 0 if kept else 1


if __name__ == "__main__":
    sys.exit(main())
