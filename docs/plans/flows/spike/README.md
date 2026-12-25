# spike: the console's policy, tried with candidate libraries

Working reference for `../ANALIZ.md` §3. Not product code; nothing here is in the package.

What it does: serves one page with the console's Content-Security-Policy copied word for
word (`truejoin/adapters/inbound/http/console/__init__.py`), loads each candidate from the
same origin, and reports policy violations and timings from headless Chrome.

```bash
mkdir pkgs && cd pkgs
npm pack cytoscape@3.35.1 elkjs@0.12.2 echarts@6.1.0 d3@7.9.2 @dagrejs/dagre@3.1.5
for t in *.tgz; do d="${t%.tgz}"; mkdir -p "$d" && tar -xzf "$t" -C "$d"; done
cd ..
python3 layout_proto.py graphs.json          # the plain layered layout; writes the graphs ELK is given
python3 server.py "$PWD" "$PWD/pkgs" &       # :8811 the page, :8812 another origin to frame
python3 run.py                               # every trial; or: python3 run.py elk_cross stream
```

`run.py` needs Playwright for Python and a Chrome at `/usr/bin/google-chrome`.

- `results.jsonl`: one line a trial, as run on 2026-12-22 (Chrome for Testing 159, headless,
  two cores, no GPU, 1200x800). Frame times were drawn in software: measure again on a real
  machine before holding anything to them.
- `layout_proto.jsonl`: edge crossings of the plain layout on the six graphs; the `elk_cross`
  line of `results.jsonl` has ELK's on the same graphs.
