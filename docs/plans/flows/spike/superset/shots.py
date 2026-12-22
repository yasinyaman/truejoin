"""Screenshots of the trial, taken from the running Superset and Truejoin."""
import sys
from playwright.sync_api import sync_playwright

OUT = sys.argv[1]
with sync_playwright() as p:
    browser = p.chromium.launch(executable_path="/usr/bin/google-chrome", headless=True, args=["--no-sandbox"])
    for user in ("ayse", "burak"):
        context = browser.new_context(viewport={"width": 760, "height": 420}, locale="tr-TR")
        r = context.request.post("http://127.0.0.1:8088/login/", form={"username": user, "password": f"pw-{user}-trial"})
        print(user, "login", r.status)
        for slice_id, name in ((1, "total"), (2, "by-state")):
            page = context.new_page()
            page.goto(f"http://127.0.0.1:8088/explore/?slice_id={slice_id}&standalone=1", wait_until="networkidle", timeout=90000)
            page.wait_for_timeout(2500)
            page.screenshot(path=f"{OUT}/superset-{name}-as-{user}.png")
            print(user, name, page.title(), (page.inner_text("body")[:120]).replace("\n", " | "))
            page.close()
        context.close()
    browser.close()
