# The assistant arm: banka-assistant with anthropic/claude-haiku-5-5

40 questions, 2026-11-30, at `dfc2000`. Limits: 8 steps, 120.0 seconds.

| Measure | Value |
|---|---|
| Answers right, written rule (95% CI) | 40.0% [26.3%, 55.4%] |
| Answers right, second rule | 92.5% [80.1%, 97.4%] |
| Right tool, of 36 judged (95% CI) | 100.0% [90.4%, 100.0%] |
| Runs ended on a budget | 0.0% [0.0%, 8.8%] |
| Turns of the model | median 3, p95 4 |
| Tool calls | median 3, p95 5; 2 failed, 0 to a tool that does not exist |
| Tokens in / out | 554,872 / 21,671 |
| Tokens per question, in / out | 13,872 / 542 |
| Run latency | p50 3,735 ms, p95 5,462 ms |
| Model turn latency | p50 1,126 ms, p95 2,106 ms |

How the runs ended: answer 40

## Gate

FAIL: anthropic/claude-haiku-5-5: answers right 40.0% (needs 70%). Not a model to turn the assistant on with.

By the second rule: PASS: anthropic/claude-haiku-5-5: answers right 92.5%, right tool 100.0%, 0.0% ended on a budget, median 3 turns.

## By kind of question

| Tag | Written rule | Second rule |
|---|---|---|
| aggregate | 10/16 | 16/16 |
| bridge | 1/4 | 3/4 |
| date | 1/2 | 2/2 |
| filter | 4/8 | 8/8 |
| group | 5/6 | 6/6 |
| join | 3/14 | 13/14 |
| multi-step | 3/14 | 13/14 |
| null | 0/2 | 2/2 |
| ratio | 0/2 | 2/2 |
| refuse | 2/4 | 2/4 |
| rows | 1/6 | 6/6 |
| top | 1/4 | 4/4 |

## Not right

| Question | Second rule | Ended | Tools called | Why |
|---|---|---|---|---|
| a01-tr | right | answer | answer_question, describe_table, query_data | other rows |
| a03-en | right | answer | answer_question, describe_table, query_data | other rows |
| a05-en | right | answer | answer_question, describe_table, query_data | other rows |
| a07-tr | right | answer | describe_table, query_data | other rows |
| a07-en | right | answer | describe_table, query_data | other rows |
| a08-tr | wrong | answer | describe_table, describe_table, describe_table, query_data | other rows |
| a08-en | right | answer | answer_question, describe_table, describe_table, describe_table, query_data | other rows |
| a09-tr | right | answer | describe_table, describe_table, query_data | other rows |
| a09-en | right | answer | describe_table, describe_table, query_data | other rows |
| a10-en | right | answer | answer_question, describe_table, query_data | other rows |
| a12-tr | right | answer | describe_table, query_data | other rows |
| a12-en | right | answer | describe_table, query_data | other rows |
| a13-tr | right | answer | describe_table, query_data | other rows |
| a14-tr | right | answer | describe_table, describe_table, query_data | other rows |
| a14-en | right | answer | describe_table, describe_table, answer_question, query_data | other rows |
| a15-tr | right | answer | answer_question, describe_table, describe_table, query_data, query_data | other rows |
| a16-tr | right | answer | describe_table, query_data | other rows |
| a16-en | right | answer | describe_table, query_data, find_examples | other rows |
| a17-tr | right | answer | answer_question, describe_table, describe_table, query_data | other rows |
| a17-en | right | answer | answer_question, describe_table, describe_table, query_data | other rows |
| a18-tr | right | answer | describe_table, describe_table, query_data | other rows |
| a18-en | right | answer | describe_table, describe_table, query_data | other rows |
| a19-tr | wrong | answer | answer_question, list_sources, describe_table, query_data, describe_table, describe_table | other rows |
| a19-en | wrong | answer | answer_question, describe_table, query_data, list_sources, describe_table, describe_table | other rows |
