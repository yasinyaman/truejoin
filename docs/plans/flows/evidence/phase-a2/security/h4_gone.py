"""Point 4: a caller who goes away in the middle of a body: the layout route, and beside it a route whose
body the framework reads. The server's log is /tmp/sec-a2/s8881.log.   .venv/bin/python h4_gone.py > h4.txt"""
import re, socket, time
from pathlib import Path
LOG, TRAIL = Path("/tmp/sec-a2/s8881.log"), Path("/tmp/sec-a2/8881/audit.jsonl")
for what, line in (("the layout route", "PUT /api/v1/flows/supply-chain/layout?database=supply"), ("POST /olap/sql, read by the framework", "POST /olap/sql")):
    log, trail = len(LOG.read_text()), len(TRAIL.read_text().splitlines())
    for _ in range(5):
        s = socket.create_connection(("127.0.0.1", 8881)); s.sendall(f"{line} HTTP/1.1\r\nHost: x\r\nX-API-Key: sample-sec-a2-all\r\nContent-Type: application/json\r\nContent-Length: 1000\r\n\r\n{{".encode()); time.sleep(0.8); s.close()
    time.sleep(3); new = re.sub(r"\x1b\[[0-9;]*m", "", LOG.read_text()[log:])
    print(f"{what}: 5 went away; {new.count('Traceback')} tracebacks, {len(new.splitlines())} log lines, {len(TRAIL.read_text().splitlines()) - trail} events")
    print("   ", "\n    ".join(sorted({l[22:] for l in new.splitlines() if " - ERROR" in l or "ClientDisconnect" in l})[:4]))
