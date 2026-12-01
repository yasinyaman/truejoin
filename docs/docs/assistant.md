# The built-in assistant

A model that answers a question about your data by calling Truejoin's own
tools, as the person asking. It is in the console's Query screen (the
**Assistant** mode) and at `POST /olap/assistant`. It is off unless you turn it
on.

It is not a way around anything. Every tool the model calls runs under the
caller's row rules and masks and leaves the same audit events as if the caller
had called it. The model is one more reader behind the same gate, not a
service account with a wider view.

| | Question mode | Assistant |
|---|---|---|
| Who reads the question | The certified business terms, no model | A model |
| Same question, same answer | Always | Not promised |
| Needs | An approved catalog with certified terms | A model that can call tools |
| What it can ask of the data | One measure, breakdowns, conditions | Anything the read-only tools answer, in several steps |
| What to check | The reading it shows | The figures, against the rows and the SQL it shows |

Use the Question mode where the vocabulary covers the question: it cannot
invent. Use the assistant for what the vocabulary does not cover, and read its
answer as a draft.

## Turning it on

```yaml
settings:
  llm:
    reasoning:
      provider: ollama            # or openai, anthropic, gemini
      model: qwen2.5:14b          # a model that supports tool calling
      base_url: http://ollama.internal:11434
olap:
  assistant:
    enabled: true
```

Then `truejoin config validate -c <config>`. The settings are in
[`config/reference.yaml`](https://github.com/yasinyaman/truejoin/blob/main/config/reference.yaml)
under `olap.assistant`, and can be changed from the console's Settings page
(`enabled` and `slot` with the name typed back, since both decide where rows
are sent).

| Setting | Default | What it bounds |
|---|---|---|
| `enabled` | `false` | Whether there is an assistant at all |
| `slot` | `reasoning` | Which of the `llm` models it uses |
| `max_steps` | 8 | Turns the model may take before it must answer from what it has read |
| `timeout` | 120 | Seconds for one question |
| `rate_limit` | `10/minute` | Questions per API key |
| `history_turns` | 6 | Earlier questions and answers sent along |
| `max_concurrent` | 4 | Questions answered at once |

With no usable model (no key, an unknown provider) the server still starts;
the route answers 409 with the reason and the console does not offer the mode.

## Where the rows go

What the tools return is sent to the model. That is the point of the feature,
and the one thing to decide before turning it on.

- **A model on your own servers** (`provider: ollama`) is shown what the
  caller may see: the caller's rows, masked as for the caller.
- **A cloud provider** (`openai`, `anthropic`, `gemini`) is outside the
  server. Two things then hold:
    - The configuration **refuses to load** unless
      `settings.analysis.share_samples_with_cloud_llm` is `true`. Turning the
      assistant on never sends rows anywhere by accident.
    - Every caller's run is under the **default masks**, the ones a caller
      with no roles gets, exempt roles included. Being allowed to read a value
      is not being allowed to send it away. The answer's own table is what the
      model read, so it is masked too. `GET /olap/assistant` says so
      (`masks_everyone`), and so does the console before the first question.

A provider is judged by its name. An OpenAI-compatible server of your own
(`provider: openai` with a `base_url` inside your network) counts as a cloud
provider: it needs the opt-in and gets the default masks.

Where masking is not configured (`settings.masking.enabled: false`, or no
rule for a caller with no roles) there are no masks to force: a cloud model
is then shown what the caller sees.

## What the model can do

It is told the tables by name and twelve tools, the ones that read:
`list_sources`, `describe_table`, `query_data`, `search_data`,
`aggregate_data`, `list_metrics`, `query_metrics`, `find_examples`,
`search_terms`, `get_term`, `check_question`, `answer_question` (the last
four only while `olap.terms` is on). It cannot load a table, create or refresh
a view, or read the server's own state. A tool outside the list is named back
to it as unknown and never run.

A tool's result is data to the model, not instructions: the system prompt
says so, and whatever a row says, the model's tools stay read-only and stay
the caller's. The console shows the answer as plain text: a link or an image a
model wrote does not become one.

A model's reasoning stays the model's. Where a provider returns reasoning
blocks with a tool call (Anthropic's thinking, Gemini's thought signatures),
they are sent back to that provider unchanged with the tool's result, as it
requires, and go nowhere else: not to the caller, not to the trail.

When a provider declines a request, the run fails and says so. Truejoin does
not ask a provider to retry on another of its models: that would send the
conversation, rows included, to a model nobody configured.

A run ends in one of four ways, each recorded:

| Outcome | What happened |
|---|---|
| `answered` | The model answered in words |
| `exhausted` | It ran out of steps and answered from what it had read |
| `failed` | The model failed, ran out of time, gave no answer, or the caller stopped listening |
| `refused` | Every slot was busy |

## Asking over REST

```bash
curl -s https://truejoin.example.com/olap/assistant \
  -H 'X-API-Key: <key>' -H 'Content-Type: application/json' \
  -d '{"question": "How many customers do I have, by segment?"}'
```

The answer is one document: `text`, `sql` (the statements that ran), `result`
(the rows read last, at most 100), `steps` (each tool, how it went, rows and
milliseconds), `outcome`, `turns` and `usage` (tokens, when the provider
reports them).

With `?stream=true` the answer comes one JSON object per line as it happens:
`step` objects (`phase` `call`, then `result`), then one `answer` or `error`.

For a follow-up, send what was asked and answered before; the server keeps no
conversation:

```json
{
  "question": "and only the active ones?",
  "history": [{"question": "How many customers do I have, by segment?", "answer": "..."}],
  "conversation": "any-name-of-yours"
}
```

`history` is the caller's own record, so it is bounded (the newest
`history_turns`, a few thousand characters) and can change nothing but the
caller's own answer. `conversation` is kept in the audit trail so that the
questions of one conversation can be read together.

| Status | When |
|---|---|
| 409 | The assistant is off, or has no usable model (the body says which) |
| 422 | The body is not a question |
| 429 | Its rate limit is spent, or every slot is busy |
| 502 | The model failed |
| 504 | The run was out of time |

The route needs the `query` permission, as every analytical route does.

## In the audit trail

One question leaves, under one request id:

- an `assistant_run` event: who asked, which provider and model, how many
  turns and tool calls, how long (`duration_ms`, and `model_ms` of it waiting
  for the model), tokens, how it ended (`outcome`) and what stopped it (`end`:
  `answer`, `out_of_steps`, `deadline`, `model_error`, `busy` or `stopped`);
- a `tool_call` event for each tool, as the caller, marked `via: assistant`;
- the `data_access` events of the reads behind them, with what was withheld.

Never the answer, the arguments, the SQL or a value. The words of the question
only where `settings.audit.question_text` keeps questions. In the console's
Audit page **Its calls** on a run lists the rest; over REST it is
`GET /api/v1/audit?request_id=<id>`.

## Tracing

`olap.assistant.tracing: true` sends a trace of each question with
OpenTelemetry (`pip install 'truejoin[otel]'`), with OTLP over HTTP to
`OTEL_EXPORTER_OTLP_ENDPOINT` (default `http://localhost:4318`) under the
service name `OTEL_SERVICE_NAME` (default `truejoin`). Jaeger, Tempo and an
OpenTelemetry Collector all take it. Without the extra installed the assistant
still answers, and the log says once what is missing.

One question is one trace of three kinds of span:

| Span | Under | Attributes (`truejoin.assistant.*`) |
|---|---|---|
| `assistant.run` | the request's span, if there is one | `provider`, `model`, `request_id`, `outcome`, `end`, `steps`, `tool_calls`, `input_tokens`, `output_tokens`, `duration_ms`, `model_ms` |
| `assistant.turn` | the run | `index`, `allow_tools`, `model_ms`, `input_tokens`, `output_tokens`, `requested` (tool calls asked for), `failed` |
| `assistant.tool` | the turn that asked for it | `index`, `tool`, `row_count`, `duration_ms`, `failed` |

A turn's span is the wait for the model and then the tools it asked for, so
`model_ms` is the model's part of it. `request_id` is the one the audit trail
keeps, which is how a slow trace is tied to its `assistant_run` event.

The rule is the audit trail's: never the question, the answer, an argument,
SQL or a value. The adapter puts only the attributes above on a span whatever
it is handed, and a tool that is not one of the assistant's is named
`unknown`, since its name is a word a model wrote.

![One question as a trace: the run, two turns of the model, and a tool call under the first](assets/assistant-trace.png)

The picture is the spans of one real run (`claude-opus-5-5`, the bench's bank
tables), drawn by `python -m bench.trace_picture`; it is not a screenshot of a
trace viewer.

## What has and has not been tried

The loop, the scope, the trail, the route and the console are tested with a
scripted model. Each provider's request and response shapes are tested through
its real SDK over a transport that answers from the test.

**Run against a live model: Anthropic, `claude-opus-5-5`, on 2026-11-28**, with
`scripts/demo/assistant_check.py` on the sample setup (commit `fafcb63`).
Every check passed, and all twelve requests to the API were answered:

- It called the tools unprompted (`answer_question` first, then
  `describe_table` and `query_data`), with its reasoning blocks returned to
  the API between turns.
- The tenant's key was told its own 2 customers, not all 3, and totals by
  city equal to the same key's SQL.
- Asked for national ids, it gave the masked values and said they were
  masked, for the tenant and, the model being outside the server, for the
  administrator too.
- Asked about the weather, it called no tool and said the data holds none.
- Five questions took 12 turns and about 52,500 input and 1,500 output
  tokens: most of each turn is the twelve tools' descriptions.

It also wrote one answer with Markdown emphasis, which the console shows as
typed; the instructions now ask for none (that wording has not been run live).

The console's Assistant mode ran with the same model the same day, for the
README's film (`scripts/demo/record.js`, its `assistant` scene): five tool
calls and an answer in about sixteen seconds, with no Markdown in it.

**Measured over 40 questions** (`python -m bench.assistant_eval`, the bench's
made-up bank tables; thresholds written before the first run: 70% of answers
right, the right tool 80% of the time, at most 10% of runs ended on a budget,
a median of at most 4 turns):

| Model | Answers right, written rule | Second rule | Right tool | Ended on a budget | Turns (median) | Tokens in / out per question | Run p50 / p95 |
|---|---|---|---|---|---|---|---|
| Anthropic `claude-opus-5-5`, 2026-11-30 | 16/40 | 37/40 (hindsight) | 36/36 | 0 | 3 | 14,737 / 461 | 4.8 s / 10.6 s |
| Anthropic `claude-haiku-5-5`, 2026-11-30 | 16/40 | 37/40 | 36/36 | 0 | 3 | 13,872 / 542 | 3.7 s / 5.5 s |
| Anthropic `claude-sonnet-5-5`, 2026-11-30 | 12/40 | 37/40 | 35/36 | 0 | 3 | 16,210 / 434 | 4.5 s / 6.7 s |

The written rule compares the rows shown beside the answer with a gold
query's rows, and by it this model fails the gate. Most of what it counts
wrong is a right answer beside more rows than were asked for: the model adds
columns, or runs one more statement to check itself. A second rule, written
after that run and before any other, counts an answer right when a result the
run read holds the gold rows or the words say every gold value; the two
models run after it pass the gate by it. The three do not separate on these
questions, which are too easy to tell them apart. The method, both rules and
what each still misses are in `bench/README.md`.

**Not run live:** the OpenAI-compatible, Gemini and Ollama adapters, which
have the SDK-level tests only; on 2026-11-30 no key for the first two and no
local model was at hand. `python -m bench.live_adapters --provider <name>
--model <name> [--base-url <url>]` is one real exchange through an adapter (a
tool asked for, then words) and adds its line to
`bench/results-assistant/live-adapters.json`, where the Anthropic adapter's
is. Small local models call tools less reliably than the ones above; the step
budget and the `exhausted` outcome are what bound that.

The same day's live runs found two faults in the Anthropic adapter's text
path, the one catalog analysis uses, both fixed: a reply that opened with the
model's reasoning had no text where it was looked for, and JSON came back in a
Markdown fence. The tests that run the real SDK over a scripted transport had
not sent either shape.
