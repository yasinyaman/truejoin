"""Open the console in headless Chrome as a signed-in caller and take pictures of what it shows.

Chrome's own remote protocol, no library beyond `websockets` (already in the project's
environment). Usage: shots.py <base url> <api key> <out dir>
"""
import asyncio, base64, json, subprocess, sys, time, urllib.request
import websockets

BASE, KEY, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
PAGES = [
    ("en", "#admin/settings", "settings-en"),
    ("tr", "#admin/settings", "settings-tr"),
    ("en", "#query", "query-en"),
    ("en", "#catalog", "catalog-en"),
    ("en", "#admin/audit", "audit-en"),
    ("en", "#docs", "docs-en"),
]


async def main() -> None:
    chrome = subprocess.Popen(
        ["/usr/bin/google-chrome", "--headless=new", "--no-sandbox", "--disable-gpu", "--remote-debugging-port=9333",
         "--window-size=1440,1000", "--user-data-dir=/tmp/phase-a1/sys/chrome", "about:blank"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(40):
            try:
                tabs = json.load(urllib.request.urlopen("http://127.0.0.1:9333/json"))
                break
            except Exception:
                time.sleep(0.25)
        ws_url = next(t["webSocketDebuggerUrl"] for t in tabs if t["type"] == "page")
        async with websockets.connect(ws_url, max_size=None) as ws:
            n = 0
            problems: list[str] = []

            async def call(method: str, **params):
                nonlocal n
                n += 1
                await ws.send(json.dumps({"id": n, "method": method, "params": params}))
                while True:
                    msg = json.loads(await ws.recv())
                    if msg.get("id") == n:
                        return msg.get("result", {})
                    m = msg.get("method")
                    if m == "Runtime.exceptionThrown":
                        problems.append("exception: " + msg["params"]["exceptionDetails"].get("text", "")[:160])
                    elif m == "Log.entryAdded" and msg["params"]["entry"]["level"] in ("error", "warning"):
                        problems.append(f'{msg["params"]["entry"]["level"]}: {msg["params"]["entry"]["text"][:200]}')

            for domain in ("Page", "Runtime", "Log"):
                await call(f"{domain}.enable")
            for lang, where, name in PAGES:
                problems.clear()
                await call("Page.navigate", url=f"{BASE}/ui/")
                await asyncio.sleep(1.0)
                await call("Runtime.evaluate", expression=f"sessionStorage.setItem('truejoin-console-key', {json.dumps(KEY)}); localStorage.setItem('truejoin-console-lang', '{lang}');")
                await call("Page.navigate", url=f"{BASE}/ui/{where}")
                await call("Page.reload")
                await asyncio.sleep(3.5)
                text = (await call("Runtime.evaluate", expression="document.body.innerText"))["result"].get("value", "")
                shot = await call("Page.captureScreenshot", format="png")
                open(f"{OUT}/console-{name}.png", "wb").write(base64.b64decode(shot["data"]))
                flows = [line.strip() for line in text.splitlines() if "flow" in line.lower() or "akış" in line.lower()][:6]
                print(json.dumps({"page": name, "chars": len(text), "problems": problems[:5], "lines about flows": flows}, ensure_ascii=False))
    finally:
        chrome.terminate()


asyncio.run(main())
