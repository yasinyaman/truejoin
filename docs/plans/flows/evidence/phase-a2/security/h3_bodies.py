"""Points 4 and 6: bodies of PUT .../layout: at and over the limits, deep, odd numbers and names, slow.
Each: the status, how long, how many events it left, and what the answer says.
    .venv/bin/python h3_bodies.py 8881 > h3.txt"""
import json, socket, sys, threading, time
from pathlib import Path
import httpx
PORT = int(sys.argv[1]); U = f"http://127.0.0.1:{PORT}/api/v1/flows/supply-chain"; Q = {"database": "supply"}
H = {"X-API-Key": "sample-sec-a2-admin"}; TRAIL = Path(f"/tmp/sec-a2/{PORT}/audit.jsonl")
lines = lambda: len(TRAIL.read_text().splitlines())
c = httpx.Client(timeout=60)
def put(label, body, headers=None):
    n, t = lines(), time.time()
    try: r = c.put(U + "/layout", params=Q, content=body, headers={**H, **(headers or {})}); code, text = r.status_code, r.text
    except Exception as e: code, text = type(e).__name__, str(e)
    print(f"{label:34} {len(body) if isinstance(body,(bytes,str)) else '-':>8} bytes  {code}  {1000*(time.time()-t):6.0f} ms  events {lines()-n:+d}  {text[:210]}")
ok = '{"positions":{"requested":[0,600]}}'
put("one position", ok)
put("exactly 65,536 bytes", ok[:-1] + " " * (65536 - len(ok)) + "}")
put("65,537 bytes", ok[:-1] + " " * (65537 - len(ok)) + "}")
put("10 MB", b"{" + b" " * 10_000_000)
def chunks():
    for _ in range(200): yield b" " * 1_000_000
put("200 MB in chunks", chunks())
put("empty", ""); put("null", "null"); put("nothing said", "{}"); put("a list", "[]")
for d in (100, 1000, 30000): put(f"{d} nested lists", '{"positions":{"requested":' + "[" * d + "]" * d + "}}")
put("30000 nested objects", '{"positions":' + '{"a":' * 10000 + "1" + "}" * 10000 + "}")
for n in ("1e999", "-1e999", "NaN", "Infinity", "1e400", "9" * 5000, "100000.0000001", "-0", "1e-400", "true", '"1"', "null"):
    put(f"x = {n[:20]}", '{"positions":{"requested":[%s,600]}}' % n)
put("three numbers", '{"positions":{"requested":[1,2,3]}}'); put("one key twice", '{"positions":{"requested":[0,600],"requested":[0,720]}}')
put("1000 names", json.dumps({"positions": {f"n{i}": [0, i] for i in range(1000)}})); put("1001 names", json.dumps({"positions": {f"n{i}": [0, i] for i in range(1001)}}))
SECRET = "GIZLI-9f3a SELECT * FROM x"
put("a name with words of mine", json.dumps({"positions": {SECRET: [0, 1]}})); put("a key with words of mine", json.dumps({SECRET: 1}))
put("a 60,000 letter name", json.dumps({"positions": {"q" * 60000: [0, 1]}}))
put("a lone surrogate as a name", '{"positions":{"\\ud800":[0,1]}}'); put("a lone surrogate as a key", '{"\\ud800":1}'); put("bytes that are no UTF-8", b'{"positions":{"\xff\xfe":[0,1]}}')
put("NUL and newline in a name", '{"positions":{"a\\u0000b\\nINFO forged line":[0,1]}}'); put("__proto__", '{"__proto__":{"admin":true},"positions":{"__proto__":[0,1]}}')
put("UTF-16", ok.encode("utf-16")); put("gzip said", ok, {"Content-Encoding": "gzip"}); put("text/plain", ok, {"Content-Type": "text/plain"})
c.delete(U + "/layout", params=Q, headers=H)
print("\n== slow bodies: 60 PUTs that send one byte and wait, and what others get meanwhile")
def ms(path, **p):
    t = time.time(); r = c.get(U + path, params={**Q, **p}, headers=H); return r.status_code, round(1000 * (time.time() - t))
W = {"from": "2026-11-24T00:00:00", "to": "2026-12-25T00:00:00"}
print("before: look", ms(""), "metrics", ms("/metrics", **W))
socks = []
for _ in range(60):
    s = socket.create_connection(("127.0.0.1", PORT)); s.sendall(f"PUT /api/v1/flows/supply-chain/layout?database=supply HTTP/1.1\r\nHost: x\r\nX-API-Key: sample-sec-a2-admin\r\nContent-Length: 1000\r\n\r\n{{".encode()); socks.append(s)
time.sleep(1); print("while they wait: look", ms(""), "metrics", ms("/metrics", **W)); n = lines(); time.sleep(20)
closed = 0
for s in socks:
    s.setblocking(False)
    try: closed += s.recv(10) in (b"", None) or 1
    except BlockingIOError: pass
print("after 21 s the server had answered or closed", closed, "of 60")
for s in socks: s.close()
time.sleep(1); print("let go: events they left", lines() - n, "| look", ms(""))
