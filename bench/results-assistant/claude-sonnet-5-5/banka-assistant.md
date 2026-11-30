# The assistant arm: banka-assistant with anthropic/claude-sonnet-5-5

40 questions, 2026-11-30, at `12f5973`. Limits: 8 steps, 120.0 seconds.

| Measure | Value |
|---|---|
| Answers right, written rule (95% CI) | 30.0% [18.1%, 45.4%] |
| Answers right, second rule | 92.5% [80.1%, 97.4%] |
| Right tool, of 36 judged (95% CI) | 97.2% [85.8%, 99.5%] |
| Runs ended on a budget | 0.0% [0.0%, 8.8%] |
| Turns of the model | median 3, p95 4 |
| Tool calls | median 4, p95 6; 2 failed, 0 to a tool that does not exist |
| Tokens in / out | 648,403 / 17,379 |
| Tokens per question, in / out | 16,210 / 434 |
| Run latency | p50 4,454 ms, p95 6,708 ms |
| Model turn latency | p50 1,008 ms, p95 2,950 ms |

How the runs ended: answer 40

## Gate

FAIL: anthropic/claude-sonnet-5-5: answers right 30.0% (needs 70%). Not a model to turn the assistant on with.

By the second rule: PASS: anthropic/claude-sonnet-5-5: answers right 92.5%, right tool 97.2%, 0.0% ended on a budget, median 3 turns.

## By kind of question

| Tag | Written rule | Second rule |
|---|---|---|
| aggregate | 6/16 | 16/16 |
| bridge | 0/4 | 3/4 |
| date | 1/2 | 2/2 |
| filter | 1/8 | 8/8 |
| group | 3/6 | 6/6 |
| join | 4/14 | 13/14 |
| multi-step | 4/14 | 13/14 |
| null | 0/2 | 2/2 |
| ratio | 0/2 | 2/2 |
| refuse | 2/4 | 2/4 |
| rows | 0/6 | 6/6 |
| top | 0/4 | 4/4 |

## Not right

| Question | Second rule | Ended | Tools called | Why |
|---|---|---|---|---|
| a01-tr | right | answer | list_sources, answer_question, describe_table, query_data | other rows |
| a01-en | right | answer | answer_question, list_sources, describe_table, query_data | other rows |
| a03-tr | right | answer | answer_question, list_sources, describe_table, query_data | other rows |
| a03-en | right | answer | answer_question, list_sources, describe_table, query_data | other rows |
| a04-tr | right | answer | answer_question, list_sources, describe_table, query_data | other rows |
| a05-tr | right | answer | answer_question, list_sources, describe_table, aggregate_data, query_data | other rows |
| a05-en | right | answer | answer_question, list_sources, describe_table, query_data | other rows |
| a07-tr | right | answer | list_sources, describe_table, query_data | other rows |
| a07-en | right | answer | describe_table, list_sources, query_data | other rows |
| a08-tr | right | answer | list_sources, answer_question, describe_table, describe_table, describe_table, query_data | other rows |
| a08-en | wrong | answer | list_sources, answer_question, describe_table, describe_table, describe_table, query_data | other rows |
| a10-tr | right | answer | answer_question, list_sources, describe_table, query_data | other rows |
| a10-en | right | answer | list_sources, answer_question, describe_table, query_data | other rows |
| a12-tr | right | answer | describe_table, list_sources, query_data | other rows |
| a12-en | right | answer | describe_table, list_sources, query_data | other rows |
| a13-tr | right | answer | describe_table, list_sources, query_data | other rows |
| a13-en | right | answer | describe_table, list_sources, query_data | other rows |
| a14-tr | right | answer | list_sources, describe_table, describe_table, query_data | other rows |
| a14-en | right | answer | list_sources, describe_table, describe_table, query_data | other rows |
| a15-tr | right | answer | list_sources, describe_table, query_data | other rows |
| a16-tr | right | answer | list_sources, describe_table, query_data, search_terms | other rows |
| a16-en | right | answer | list_sources, describe_table, aggregate_data, search_terms | other rows |
| a17-tr | right | answer | list_sources, check_question, describe_table, describe_table, query_data | other rows |
| a17-en | right | answer | list_sources, answer_question, describe_table, describe_table, query_data | other rows |
| a18-tr | right | answer | list_sources, describe_table, describe_table, query_data, query_data | other rows |
| a18-en | right | answer | list_sources, describe_table, describe_table, query_data, search_terms, query_data | other rows |
| a19-tr | wrong | answer | answer_question, list_sources, describe_table, query_data, describe_table, describe_table | other rows |
| a19-en | wrong | answer | answer_question, list_sources, describe_table, query_data | other rows |
