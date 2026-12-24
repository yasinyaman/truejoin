"""Parameters and bodies at and past their limits, over HTTP (serve_own.py --port 8871 --extra).  .venv/bin/python <this> [port]"""
import http.client, json, sys
P = int(sys.argv[1]) if len(sys.argv) > 1 else 8871
def ask(method, path, body=None, key="sample-screen-admin", ct="application/json"):
    c = http.client.HTTPConnection("127.0.0.1", P, timeout=60)
    h = {"Content-Type": ct}
    if key: h["X-API-Key"] = key
    c.request(method, "/api/v1/flows" + path, body=body, headers=h); a = c.getresponse(); t = a.read().decode()
    return a.status, t
def say(what, *a, **k):
    s, t = ask(*a, **k)
    try: j = json.loads(t); t = json.dumps(j["detail"]) if "detail" in j else ("positions " + json.dumps({k: j.get(k) for k in ("positions", "place_positions")}) if "positions" in j else f"moments {len(j['moments'])} every {j['every']} first {j['moments'][0]['from']}" if "moments" in j else t[:120])
    except Exception: pass
    print(s, what, "->", t[:330])
H = "/own/history?database=own"
for q in ("", "&count=1", "&count=53", "&count=54", "&count=0", "&every=92", "&every=93", "&every=0", "&every=-1", "&every=1.5", "&unit=months&every=3", "&unit=months&every=4", "&unit=weeks", "&unit=months&unit=days", "&unit=",
          "&to=2026-07-01T00:00:00Z", "&to=2026-07-01", "&to=0", "&to=", "&to=0001-01-20", "&to=0001-02-01&unit=months", "&to=9999-12-31T23:59:59.999999", "&to=x", "&by=places", "&by=place&by=stage", "&to=2026-07-01T00:00:00%2B03:00", "&count=53&every=92&to=0014-01-01"):
    say("history" + q, "GET", H + q)
M = "/own/metrics?database=own"
for q in ("", "&from=2026-06-01&to=2026-06-01", "&from=2026-06-02&to=2026-06-01", "&from=0001-01-01&to=9999-12-31T23:59:59", "&from=0&to=1", "&from=2026-06-01&to=2026-07-01&by=PLACE"): say("metrics" + q, "GET", M + q)
L = "/own/layout?database=own"
say("DELETE first", "DELETE", L)
for b in (b"", b"[]", b"null", b"{}", b'{"positions":{}}', b"not json", b'{"positions":{"approved":[1]}}', b'{"positions":{"approved":[1,2,3]}}', b'{"positions":{"approved":["1","2"]}}', b'{"positions":{"approved":[true,false]}}',
          b'{"positions":{"approved":[NaN,0]}}', b'{"positions":{"approved":[1e999,0]}}', b'{"positions":{"approved":[100000,100000]}}', b'{"positions":{"approved":[100000.1,0]}}', b'{"positions":{"nope":[0,0]}}', b'{"positions":{"vendor":[9000,0]}}', b'{"place_positions":{"requested":[9000,0]}}',
          b'{"positions":{"<script>alert(1)</script>":[0,0]}}', b'{"positions":[["approved",[0,0]]]}', b'{"positions":null}', b'{"positions":{"approved":[0,0]},"digest":"x"}', b'{"positions":{"approved":[0,0]}}', b'{"positions":{"approved":{"x":0,"y":0}}}', b'{"positions":{"approved":[1' + b"0" * 5000 + b',0]}}', b"[" * 60000, b'{"positions":{"approved":[0,900]}}' + b" " * 65600,
          b"\xff\xfe", '{"positions":{"approved":[0,900]}}'.encode("utf-16"), b'\xef\xbb\xbf{"positions":{"approved":[0,900]}}', b'{"positions":{"approved":[-0.0,-1e-320]}}', b'{"positions":{"approved":[0,120]}}'):
    say("PUT " + repr(b[:70]), "PUT", L, b)
say("PUT text/plain", "PUT", L, b'{"positions":{"approved":[0,900]}}', ct="text/plain")
say("PUT reader", "PUT", L, b'{"positions":{"approved":[0,900]}}', key="sample-screen-reader")
say("PUT no key", "PUT", L, b'{"positions":{"approved":[0,900]}}', key=None)
say("PUT places on a flow without", "PUT", "/no%20places/layout?database=own", b'{"place_positions":{"approved":[0,900]}}')
say("PUT no such flow", "PUT", "/x/layout?database=own", b"{}"); say("PUT no such db", "PUT", "/own/layout?database=zz", b"{}"); say("PUT no db", "PUT", "/own/layout", b"{}")
say("PUT %2F", "PUT", "/a%2Fb/layout?database=own", b"{}"); say("GET ..", "GET", "/%2e%2e?database=own"); say("GET long", "GET", "/" + "a" * 5000 + "?database=own")
say("ruled metrics", "GET", M + "&from=2026-06-01&to=2026-07-01", key="sample-screen-ruled"); say("ruled history", "GET", H, key="sample-screen-ruled")
say("DELETE", "DELETE", L); say("DELETE again", "DELETE", L); say("DELETE reader", "DELETE", L, key="sample-screen-reader")
