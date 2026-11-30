"""The assistant's spans: a run, its turns, their tool calls. Numbers and names, never text."""

import pytest
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from tests.fusion.application import test_assistant
from tests.fusion.fakes import ScriptedChat, ask, say
from truejoin.adapters.outbound.tracing.otel import ALLOWED, OtelTracer, otlp_tracer
from truejoin.application.olap.assistant import AssistantService
from truejoin.application.olap.tool_schemas import assistant_tools
from truejoin.domain.olap.assistant import AnswerEvent, AssistantLimits
from truejoin.ports.tracing import NullTracer

# The engine and the trail the assistant's own tests run on.
app = test_assistant.app
audit = test_assistant.audit

SECRET_SQL = "SELECT 'zeynep-kaya-4471' AS leaked"


@pytest.fixture
def spans():
    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    return OtelTracer(provider), exporter


def service(app, audit, tracer, *turns, **limits):
    return AssistantService(
        app.tools,
        ScriptedChat(*turns),
        assistant_tools(terms=False),
        provider="ollama",
        model="scripted",
        limits=AssistantLimits(**limits),
        audit=audit,
        tracer=tracer,
    )


def attributes(span) -> dict:
    return {
        key.removeprefix("truejoin.assistant."): value for key, value in span.attributes.items()
    }


def test_a_run_is_one_trace_of_the_run_its_turns_and_their_tool_calls(app, audit, spans):
    tracer, exporter = spans
    run = service(
        app,
        audit,
        tracer,
        ask("list_sources"),
        ask("query_data", sql="SELECT 1"),
        say("One.", 40, 3),
    )
    (answer,) = [event for event in run.run("How many?") if isinstance(event, AnswerEvent)]
    finished = {span.name: [] for span in exporter.get_finished_spans()}
    for span in exporter.get_finished_spans():
        finished[span.name].append(span)
    (root,) = finished["assistant.run"]
    assert len(finished["assistant.turn"]) == 3 and len(finished["assistant.tool"]) == 2
    assert len({span.context.trace_id for span in exporter.get_finished_spans()}) == 1
    turns = {span.context.span_id: span for span in finished["assistant.turn"]}
    assert all(span.parent.span_id == root.context.span_id for span in turns.values())
    # A tool call sits under the turn that asked for it.
    by_tool = {attributes(span)["tool"]: span for span in finished["assistant.tool"]}
    asked = {
        name: attributes(turns[span.parent.span_id])["index"] for name, span in by_tool.items()
    }
    assert asked == {"list_sources": 1, "query_data": 2}
    told = attributes(root)
    assert (told["outcome"], told["end"], told["steps"], told["tool_calls"]) == (
        "answered",
        "answer",
        3,
        2,
    )
    assert (told["provider"], told["model"]) == ("ollama", "scripted")
    assert (told["input_tokens"], told["output_tokens"]) == (40, 3)
    assert told["request_id"] and told["duration_ms"] >= told["model_ms"] >= 0
    assert attributes(by_tool["query_data"])["row_count"] == 1
    last = max(finished["assistant.turn"], key=lambda span: attributes(span)["index"])
    assert attributes(last)["requested"] == 0 and attributes(last)["input_tokens"] == 40
    assert answer.text == "One."


def test_no_question_answer_argument_sql_or_value_is_on_a_span(app, audit, spans):
    tracer, exporter = spans
    run = service(
        app,
        audit,
        tracer,
        ask("query_data", sql=SECRET_SQL),
        ask("no_such_tool_with_a_secret_name"),
        say("The answer mentions zeynep-kaya-4471."),
    )
    list(run.run("What is in the question-only-phrase?"))
    for span in exporter.get_finished_spans():
        assert set(attributes(span)) <= ALLOWED, span.name
        said = " ".join(str(value) for value in span.attributes.values()) + span.name
        for text in ("zeynep", "question-only-phrase", "SELECT", "secret_name", "leaked"):
            assert text not in said
        assert not span.events
    tools = [
        attributes(s)["tool"] for s in exporter.get_finished_spans() if s.name == "assistant.tool"
    ]
    assert sorted(tools) == ["query_data", "unknown"]


def test_the_adapter_drops_an_attribute_that_is_not_allowed(spans):
    tracer, exporter = spans
    span = tracer.start("assistant.run", sql="SELECT 1", model="m", question="why")
    span.set(answer="because", steps=2, input_tokens=None)
    span.end()
    span.end()  # twice is harmless
    (finished,) = exporter.get_finished_spans()
    assert attributes(finished) == {"model": "m", "steps": 2}


@pytest.mark.parametrize(
    ("turns", "limits", "end"),
    [
        ((RuntimeError("down"),), {}, "model_error"),
        ((ask("list_sources"),), {"max_steps": 1}, "out_of_steps"),
    ],
)
def test_a_run_that_fails_still_closes_its_spans_and_says_how_it_ended(
    app,
    audit,
    spans,
    turns,
    limits,
    end,
):
    tracer, exporter = spans
    list(service(app, audit, tracer, *turns, **limits).run("q"))
    names = [span.name for span in exporter.get_finished_spans()]
    assert names.count("assistant.run") == 1
    (root,) = [s for s in exporter.get_finished_spans() if s.name == "assistant.run"]
    assert (attributes(root)["outcome"], attributes(root)["end"]) == ("failed", end)


def test_a_caller_that_stops_listening_leaves_no_span_open(app, audit, spans):
    tracer, exporter = spans
    events = service(app, audit, tracer, ask("list_sources"), say("never read")).run("q")
    next(events)
    events.close()
    spans_done = exporter.get_finished_spans()
    assert sorted(span.name for span in spans_done) == ["assistant.run", "assistant.turn"]
    (root,) = [s for s in spans_done if s.name == "assistant.run"]
    assert attributes(root)["end"] == "stopped"


def test_the_current_context_is_left_as_it_was(app, audit, spans):
    from opentelemetry import trace

    tracer, _ = spans
    before = trace.get_current_span()
    events = service(app, audit, tracer, ask("list_sources"), say("done")).run("q")
    next(events)
    assert trace.get_current_span() is before  # a run in progress attaches nothing
    list(events)
    assert trace.get_current_span() is before


def test_with_no_tracer_a_run_is_as_it_was(app, audit):
    run = service(app, audit, NullTracer(), ask("list_sources"), say("done"))
    assert any(isinstance(event, AnswerEvent) for event in run.run("q"))


def test_the_otlp_tracer_is_built_without_reaching_a_collector(monkeypatch):
    monkeypatch.setenv("OTEL_SERVICE_NAME", "truejoin-test")
    monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://127.0.0.1:9")
    tracer = otlp_tracer()
    tracer.start("assistant.run", model="m").end()
    tracer.close()  # nothing listens there; closing must not raise
