"""The server findings of phase A2, before and after their fix, on serve.py's server.

    PYTHONPATH=. .venv/bin/python fix_positions.py <port> <folder of serve.py>/<port> <its log>

Made-up sample keys of serve.py. Prints `right` or `WRONG` for each look.
"""

import json
import socket
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import httpx
import yaml

port, folder, log = int(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
B, KEY = f"http://127.0.0.1:{port}/api/v1/flows", {"X-API-Key": "sample-screen-admin"}
wrong = 0


def said(ok, what):
    global wrong
    wrong += not ok
    print(f"{'right' if ok else 'WRONG'}  {what}")


def events():
    file = folder / "audit.jsonl"
    return [json.loads(x) for x in file.read_text().splitlines() if x.strip()]


def updates():
    return [e for e in events() if e.get("action") == "update"]


with httpx.Client(headers=KEY, trust_env=False, timeout=60) as c:
    lay = f"{B}/lead-to-payment/layout"
    at = {"database": "customer"}
    both = over = 0
    for n in range(12):
        c.delete(lay, params=at)
        names = list(c.get(f"{B}/lead-to-payment", params=at).json()["place_positions"])
        spot = [720.0 + 240 * n, 840.0]
        with ThreadPoolExecutor(3) as pool:
            got = sorted(r.status_code for r in pool.map(lambda x: c.put(lay, params=at, json={"place_positions": {x: spot}}), names[:3]))
        now = c.get(f"{B}/lead-to-payment", params=at).json()["place_positions"]
        over += sum(p == spot for p in now.values()) > 1
        both += got.count(200) > 1
    said(over == 0 and both == 0, f"three places put on one cell at once, 12 times: boxes over one another {over} times, more than one 200 {both} times; last answers {got}")
    c.delete(lay, params=at)

    before = len(updates())
    long = "x" * 64
    r = c.put(lay, params={"database": long}, json={})
    d = c.delete(lay, params={"database": long})
    time.sleep(0.5)
    new = updates()[before:]
    said((r.status_code, d.status_code) == (422, 422) and len(new) == 2 and long not in json.dumps(new), f"a database name of 64: {r.status_code}, {d.status_code}; {len(new)} events, the name in them: {long in json.dumps(new)}")

    before, marks = len(updates()), len(log.read_text())
    s = socket.create_connection(("127.0.0.1", port))
    s.sendall(f"PUT /api/v1/flows/lead-to-payment/layout?database=customer HTTP/1.1\r\nHost: x\r\nX-API-Key: sample-screen-admin\r\nContent-Type: application/json\r\nContent-Length: 500\r\n\r\n{{\"pos".encode())
    time.sleep(1)
    s.close()
    time.sleep(2)
    new, told = updates()[before:], log.read_text()[marks:]
    said(len(new) == 1 and "Traceback" not in told, f"a caller gone in the middle of the body: {len(new)} event {[e.get('status_code') for e in new]}, tracebacks {told.count('Traceback')}, log lines {told.count(chr(10))}")

base = yaml.safe_load((folder / "supply-0.yaml").read_text())


def check(change, *more):
    raw = json.loads(json.dumps(base))
    change(raw)
    file = folder / "odd.yaml"
    file.write_text(yaml.safe_dump(raw, sort_keys=False))
    done = subprocess.run([str(Path(".venv/bin/truejoin").resolve()), "flow", "-c", "config.yaml", "check", "-d", "supply", "-f", str(file)], cwd=folder, capture_output=True, text=True, env={**__import__("os").environ, "PYTHONPATH": str(Path.cwd()), "APP_ENV": "development", "TRUEJOIN_SECRET_KEY": "sample-secret-for-the-screen-only-0000"})
    return done.returncode, done.stdout + done.stderr


def lay_(part, name, spot):
    return lambda raw: raw["layout"].setdefault(part, {}).update({name: spot})


for spot in ([240.0, 1e13], [200000.0, 0.0], [float("nan"), 0.0]):
    file_change = lay_("place_positions", "warehouse", spot)
    code, told = check(file_change)
    said(code != 0 and "warehouse" in told, f"flow check of a place at {spot}: exit {code}: {[x for x in told.splitlines() if 'position' in x][:1]}")
code, told = check(lambda raw: raw["stages"][0].update(place="vendor\n"))
said(code != 0, f"flow check of the place 'vendor' with a line break: exit {code}")
code, told = check(lambda raw: raw.update(goal="stored"))
said(any("goal" in x and "certified" in x for x in told.splitlines()), f"flow check of another goal than the certified: {[x.strip() for x in told.splitlines() if 'goal' in x]}")
code, told = check(lambda raw: None)
said(code == 0 and not any("goal" in x and "not that" in x for x in told.splitlines()), f"flow check of the certified definition itself: exit {code}, nothing said of its goal but {[x.strip() for x in told.splitlines() if 'goal' in x]}")
print(f"{wrong} wrong")
