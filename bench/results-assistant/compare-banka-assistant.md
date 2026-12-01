# The assistant arm, by model: banka-assistant

| Model | Run | Written rule | Second rule | Right tool | Ended on a budget | Turns (median, p95) | Tokens in / out per question | Run p50 / p95 | Cost | Gate |
|---|---|---|---|---|---|---|---|---|---|---|
| anthropic `claude-haiku-5-5` | 2026-11-30 | 16/40 | 37/40 | 36/36 | 0/40 | 3, 4 | 13,872 / 542 | 3.7 s / 5.5 s |  | PASS |
| anthropic `claude-opus-5-5` | 2026-11-30 | 16/40 | 37/40 (hindsight) | 36/36 | 0/40 | 3, 5 | 14,737 / 461 | 4.8 s / 10.6 s |  | FAIL (written rule) |
| anthropic `claude-sonnet-5-5` | 2026-11-30 | 12/40 | 37/40 | 35/36 | 0/40 | 3, 4 | 16,210 / 434 | 4.5 s / 6.7 s |  | PASS |
| openai `qwen/qwen3.8-27b` | 2026-12-01 | 30/40 | 38/40 | 36/36 | 0/40 | 3, 5 | 10,234 / 369 | 16.9 s / 36.3 s |  | PASS |

The gate is read by the second rule for a model run after that rule was written, and by the written rule for the one run before it.

## Paired, by the second rule (McNemar exact)

| First | Second | Only first right | Only second right | p |
|---|---|---|---|---|
| `claude-haiku-5-5` | `claude-opus-5-5` | 0 | 0 | 1.00 |
| `claude-haiku-5-5` | `claude-sonnet-5-5` | 1 | 1 | 1.00 |
| `claude-haiku-5-5` | `qwen/qwen3.8-27b` | 0 | 1 | 1.00 |
| `claude-opus-5-5` | `claude-sonnet-5-5` | 1 | 1 | 1.00 |
| `claude-opus-5-5` | `qwen/qwen3.8-27b` | 0 | 1 | 1.00 |
| `claude-sonnet-5-5` | `qwen/qwen3.8-27b` | 0 | 1 | 1.00 |
