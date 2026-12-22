"""Over HTTP: a kept file with a hand-written saved_at, and one with a position that is no number."""
import re, sys, tempfile
from pathlib import Path
sys.path.insert(0, "/home/claude/truejoin")
from tests.flows.test_routes import Site

site = Site(Path(tempfile.mkdtemp(dir="/tmp/review-a1")), least=1)   # certifies supply-chain and work-orders
files = sorted(site.served.folder.glob("*.yaml"))
print("kept files:", [f.name for f in files])
one = next(f for f in files if "purchase" in f.name)
text = one.read_text()
print("before:", [site.get(p).status_code for p in ("/flows", "/flows/supply-chain", "/flows/supply-chain/metrics", "/flows/work-orders")])

one.write_text(re.sub(r"saved_at: .*", "saved_at: 2026-12-22 10:00:00", text))
print("saved_at rewritten without an offset in ONE file:", [site.get(p).status_code for p in ("/flows", "/flows/supply-chain", "/flows/supply-chain/metrics", "/flows/work-orders")])

one.write_text(re.sub(r"(positions:\n\s+\w+:\n\s+- )[-\d.]+", r"\1.nan", text, count=1))
got = site.get("/flows/supply-chain")
print("a position rewritten to .nan (layout is no part of the definition):", got.status_code, got.text[:80])
print("  list / metrics:", site.get("/flows").status_code, site.get("/flows/supply-chain/metrics").status_code)
i = got.text.find('"positions"'); print("  body:", got.text[i:i+90])
