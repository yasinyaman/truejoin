# Unseen worlds

Three worlds for **one** run of discovery with a model (`model_run.py`), on
schemas nobody developing discovery has looked at.

- Written on 2026-12-20 by an agent with a fresh context, in a folder the
  developer did not open, and moved here unread. The agent was told to read
  the worlds' format but not how discovery works, to avoid well-known public
  sample schemas, to declare no foreign keys, to key tables by number, and to
  use naming habits unlike those of the worlds before.
- Each answer sheet (`profile.yaml`, `expected.yaml`) was worked out by hand
  by that agent and is checked against its own data by
  `tests/dashboards/test_discovery_bench.py`; nothing else reads them, and
  discovery's code may not name this folder (the same test).
- They are invented schemas written by a model, not real installations: a
  weaker test than a customer's database, and one a model may find easier.

Run once, then they are spent like `heldout/`:

```bash
uv run --frozen --extra llm python -m bench.discovery.model_run \
    --base-url http://HOST:PORT/v1 --model qwen/qwen3.8-27b \
    --worlds bench/discovery/unseen/alpha bench/discovery/unseen/bravo bench/discovery/unseen/charlie \
    --only --repeat 3 --out bench/discovery/results/unseen-qwen3.8-27b.json
```

Whatever it shows is the result; nothing in discovery is changed between
writing these and running that.
