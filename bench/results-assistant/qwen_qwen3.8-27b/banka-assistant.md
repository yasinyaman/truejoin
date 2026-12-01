# The assistant arm: banka-assistant with openai/qwen/qwen3.8-27b

40 questions, 2026-12-01, at `3665cf7`. Limits: 8 steps, 120.0 seconds.

| Measure | Value |
|---|---|
| Answers right, written rule (95% CI) | 75.0% [59.8%, 85.8%] |
| Answers right, second rule | 95.0% [83.5%, 98.6%] |
| Right tool, of 36 judged (95% CI) | 100.0% [90.4%, 100.0%] |
| Runs ended on a budget | 0.0% [0.0%, 8.8%] |
| Turns of the model | median 3, p95 5 |
| Tool calls | median 2, p95 5; 5 failed, 0 to a tool that does not exist |
| Tokens in / out | 409,371 / 14,765 |
| Tokens per question, in / out | 10,234 / 369 |
| Run latency | p50 16,908 ms, p95 36,288 ms |
| Model turn latency | p50 5,463 ms, p95 12,738 ms |

How the runs ended: answer 40

## Gate

PASS: openai/qwen/qwen3.8-27b: answers right 75.0%, right tool 100.0%, 0.0% ended on a budget, median 3 turns.

By the second rule: PASS: openai/qwen/qwen3.8-27b: answers right 95.0%, right tool 100.0%, 0.0% ended on a budget, median 3 turns.

## By kind of question

| Tag | Written rule | Second rule |
|---|---|---|
| aggregate | 14/16 | 16/16 |
| bridge | 3/4 | 4/4 |
| date | 2/2 | 2/2 |
| filter | 7/8 | 8/8 |
| group | 5/6 | 6/6 |
| join | 11/14 | 14/14 |
| multi-step | 11/14 | 14/14 |
| null | 2/2 | 2/2 |
| ratio | 0/2 | 2/2 |
| refuse | 2/4 | 2/4 |
| rows | 5/6 | 6/6 |
| top | 1/4 | 4/4 |

## Not right

| Question | Second rule | Ended | Tools called | Why |
|---|---|---|---|---|
| a04-en | right | answer | list_sources, describe_table, search_terms, aggregate_data, query_data | other rows |
| a07-en | right | answer | describe_table, answer_question, query_data | other rows |
| a08-en | right | answer | answer_question, describe_table, describe_table, query_data | other rows |
| a13-en | right | answer | describe_table, query_data | other rows |
| a14-tr | right | answer | answer_question, query_metrics, query_metrics, query_metrics | other rows |
| a14-en | right | answer | answer_question, list_sources, list_metrics, query_metrics, query_metrics | other rows |
| a16-tr | right | answer | answer_question, query_data | other rows |
| a16-en | right | answer | check_question, describe_table, query_data | other rows |
| a19-tr | wrong | answer | answer_question, search_terms, describe_table, list_metrics, describe_table, describe_table, query_data, query_data | other rows |
| a19-en | wrong | answer | list_sources, search_terms, describe_table, describe_table, describe_table, query_data, search_terms | other rows |
