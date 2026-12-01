# The assistant arm: banka-assistant with anthropic/claude-opus-5-5

40 questions, 2026-11-30, at `ac447f7`. Limits: 8 steps, 120.0 seconds.

| Measure | Value |
|---|---|
| Answers right, written rule (95% CI) | 40.0% [26.3%, 55.4%] |
| Answers right, second rule (hindsight) | 92.5% [80.1%, 97.4%] |
| Right tool, of 36 judged (95% CI) | 100.0% [90.4%, 100.0%] |
| Runs ended on a budget | 0.0% [0.0%, 8.8%] |
| Turns of the model | median 3, p95 5 |
| Tool calls | median 2, p95 5; 4 failed, 0 to a tool that does not exist |
| Tokens in / out | 589,495 / 18,437 |
| Tokens per question, in / out | 14,737 / 461 |
| Run latency | p50 4,775 ms, p95 10,557 ms |
| Model turn latency | p50 1,479 ms, p95 3,741 ms |

How the runs ended: answer 40

## Gate

FAIL: anthropic/claude-opus-5-5: answers right 40.0% (needs 70%). Not a model to turn the assistant on with.

By the second rule, written after this run and so not a verdict on it: PASS: anthropic/claude-opus-5-5: answers right 92.5%, right tool 100.0%, 0.0% ended on a budget, median 3 turns.

## By kind of question

| Tag | Written rule | Second rule |
|---|---|---|
| aggregate | 11/16 | 16/16 |
| bridge | 1/4 | 3/4 |
| date | 0/2 | 2/2 |
| filter | 5/8 | 8/8 |
| group | 6/6 | 6/6 |
| join | 3/14 | 13/14 |
| multi-step | 3/14 | 13/14 |
| null | 0/2 | 2/2 |
| ratio | 0/2 | 2/2 |
| refuse | 2/4 | 2/4 |
| rows | 0/6 | 6/6 |
| top | 0/4 | 4/4 |

## Not right

| Question | Second rule | Ended | Tools called | Why |
|---|---|---|---|---|
| a01-en | right | answer | answer_question, describe_table, query_data | other rows |
| a05-tr | right | answer | answer_question, query_data | other rows |
| a07-tr | right | answer | answer_question, describe_table, query_data | other rows |
| a08-tr | wrong | answer | answer_question, describe_table, describe_table, describe_table, query_metrics | other rows |
| a08-en | right | answer | answer_question, describe_table, describe_table, query_metrics, query_data | other rows |
| a09-tr | right | answer | answer_question, query_data | other rows |
| a09-en | right | answer | answer_question, query_data, query_data | other rows |
| a10-en | right | answer | answer_question, query_data | other rows |
| a11-tr | right | answer | answer_question, query_data | other rows |
| a12-tr | right | answer | describe_table, query_data | other rows |
| a12-en | right | answer | describe_table, query_data | other rows |
| a13-tr | right | answer | describe_table, query_data | other rows |
| a13-en | right | answer | describe_table, query_data | other rows |
| a14-tr | right | answer | answer_question, describe_table, describe_table, query_data | other rows |
| a14-en | right | answer | answer_question, query_metrics, describe_table, query_data | other rows |
| a15-tr | right | answer | answer_question, describe_table, query_data, query_data | other rows |
| a15-en | right | answer | answer_question, describe_table, query_data | other rows |
| a16-tr | right | answer | check_question, describe_table, query_data | other rows |
| a16-en | right | answer | answer_question, describe_table, query_data, query_data | other rows |
| a17-en | right | answer | answer_question, query_data | other rows |
| a18-tr | right | answer | describe_table, describe_table, search_terms, query_data, query_data | other rows |
| a18-en | right | answer | describe_table, describe_table, query_data, query_data | other rows |
| a19-tr | wrong | answer | answer_question, describe_table, list_sources, query_data, describe_table, describe_table | other rows |
| a19-en | wrong | answer | answer_question, describe_table, search_terms, query_data, describe_table, describe_table | other rows |
