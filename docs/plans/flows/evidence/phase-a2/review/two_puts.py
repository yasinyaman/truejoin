"""Two administrators put two different boxes on one cell at once: does the 422 hold?  (serve_own.py --port 8871)"""
import json, threading, http.client
def ask(m, body=None):
    c = http.client.HTTPConnection("127.0.0.1", 8871); c.request(m, "/api/v1/flows/own/layout?database=own", body and json.dumps(body), {"X-API-Key": "sample-screen-admin"}); a = c.getresponse(); return a.status, json.loads(a.read())
both = 0
for _ in range(20):
    ask("DELETE"); got = {}
    ts = [threading.Thread(target=lambda n=n: got.__setitem__(n, ask("PUT", {"positions": {n: [0, 900]}})[0])) for n in ("approved", "received")]
    [t.start() for t in ts]; [t.join() for t in ts]
    p = ask("PUT", {"positions": {"sent_back": [5000, 0]}})[1]["positions"]
    if p["approved"] == p["received"]: both += 1; last = got, p["approved"], p["received"]
print("one after the other:", ask("DELETE")[0], ask("PUT", {"positions": {"approved": [0, 900]}})[0], ask("PUT", {"positions": {"received": [0, 900]}}))
print(f"at once: {both} of 20 times both were 200 and lie over each other", last if both else "")
ask("DELETE")
