"""The assistant arm: the product's own loop, with a real model, over a question set.

The other arms put one prompt to a model and grade the statement it writes.
This one runs :class:`AssistantService` as the server does: the model is told
the tools, asks for them, reads their results and answers. Every call goes
through ``ToolService.for_assistant``, so what is measured is what a person in
the console would get.

What is counted, per question:

- **the answer**: the rows shown beside it (the last rows a tool read) against
  the gold query's rows, by the rule every other arm is graded by;
- **the tool**: whether the call that read those rows is one that can give the
  answer (``Question.tools``);
- turns of the model, tool calls, calls that failed, tools that do not exist;
- tokens, as the provider counts them, and time: the run, and each wait for
  the model;
- how the run ended, and so the share that ended on a budget.

No count of invented names, unlike the SQL arms: a statement that ran cannot
name a column that is not there. A wrong guess shows as a failed call.

The thresholds below were written down before this arm was run on any model.

**A second rule for the answer** (``shown``) was written after the first run
(claude-opus-5-5, 2026-11-30) and before any other model's. The written rule
turned out to grade the last rows a run read, and a careful model reads on
after it has the answer: it adds columns, or runs one more statement to check
itself. Under the second rule an answer is right when a result the run read
holds the gold rows, or when every gold value is in the answer's words. For
that first run the second rule is hindsight, and is reported as such.

    python -m bench.assistant_eval --provider anthropic --model claude-opus-5-5
"""

from __future__ import annotations

import argparse
import itertools
import json
import math
import os
import re
import statistics
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import duckdb

from bench.dataset import Question, QuestionSet, load_question_set
from bench.fixture import (
    ISLEMLER,
    ISLEMLER_COLUMNS,
    MUSTERILER,
    MUSTERILER_COLUMNS,
    SUBELER,
    SUBELER_COLUMNS,
    as_records,
    load_duckdb,
)
from bench.fusion_source import fixture_factory
from bench.scoring import rows_equal
from bench.stats import Interval, wilson_interval
from bench.terms import CATALOG_PATH, load_certified
from truejoin.application.olap.assistant import AssistantService, Chat
from truejoin.application.olap.tool_schemas import assistant_tools
from truejoin.domain.governance.audit import AssistantRun
from truejoin.domain.olap.assistant import (
    AnswerEvent,
    AssistantLimits,
    ChatMessage,
    ErrorEvent,
    ModelTurn,
    StepEvent,
    ToolSpec,
)

QUESTIONS_PATH = "bench/questions/banka-assistant.json"

#: Written down before the first run. A model that misses one is said, in
#: ``docs/docs/assistant.md``, not to be one to turn the assistant on with.
THRESHOLD_ACCURACY = 70.0
THRESHOLD_TOOL_CHOICE = 80.0
THRESHOLD_BUDGET_ENDED = 10.0
THRESHOLD_MEDIAN_TURNS = 4.0

#: The tools whose result is rows a person reads as the answer.
DATA_TOOLS = frozenset(
    {"query_data", "search_data", "aggregate_data", "query_metrics", "answer_question"}
)

#: Ended by a budget: out of steps (with an answer or without), or out of time.
BUDGET_ENDS = frozenset({"out_of_steps", "deadline"})

_KEYS = {"openai": "OPENAI_API_KEY", "anthropic": "ANTHROPIC_API_KEY", "gemini": "GEMINI_API_KEY"}


class Trail:
    """An audit sink that keeps the assistant's runs."""

    def __init__(self) -> None:
        self.runs: list[AssistantRun] = []

    def record(self, event: Any) -> None:
        if isinstance(event, AssistantRun):
            self.runs.append(event)


class TimedChat:
    """A chat callable that keeps how long each turn was waited for, and its tokens."""

    def __init__(self, chat: Chat) -> None:
        self._chat = chat
        self.turns: list[dict[str, Any]] = []
        self._sent: Sequence[ChatMessage] = ()

    def __call__(
        self,
        messages: Sequence[ChatMessage],
        tools: Sequence[ToolSpec],
        allow_tools: bool,
        timeout: float,
    ) -> ModelTurn:
        began = time.perf_counter()
        self._sent = messages
        turn = self._chat(messages, tools, allow_tools, timeout)
        self.turns.append(
            {
                "ms": (time.perf_counter() - began) * 1000,
                "input_tokens": turn.input_tokens,
                "output_tokens": turn.output_tokens,
            }
        )
        return turn

    def take(self) -> list[dict[str, Any]]:
        """The turns since the last take."""
        taken, self.turns = self.turns, []
        return taken

    def read(self) -> list[dict[str, Any]]:
        """The rows the tools gave the model in the last run, one entry per result with rows.

        Read from what the model was sent, so it is what the model saw. A result
        cut short for its length is not valid JSON and is left out.
        """
        out: list[dict[str, Any]] = []
        for message in self._sent:
            if message.role != "tool":
                continue
            try:
                result = json.loads(message.text)
            except ValueError:
                continue
            if isinstance(result, dict) and isinstance(result.get("rows"), list):
                out.append({"rows": [list(row) for row in _rows(result)]})
        self._sent = ()
        return out


@dataclass(frozen=True, slots=True)
class RunGrade:
    """One question, as the assistant answered it."""

    correct: bool = False
    #: By the second rule: a result the run read holds the gold rows, or the words say them.
    shown: bool = False
    #: None where the question names no tools, or no tool read rows.
    tool_ok: bool | None = None
    outcome: str = "answered"
    end: str = "answer"
    turns: int = 0
    tool_calls: int = 0
    failed_calls: int = 0
    unknown_tools: int = 0
    input_tokens: int | None = None
    output_tokens: int | None = None
    run_ms: float = 0.0
    turn_ms: tuple[float, ...] = ()
    tools: tuple[str, ...] = ()
    answered_by: str = ""
    error: str = ""
    sql: tuple[str, ...] = ()
    text: str = ""
    #: The rows each tool result held, as the model was given them.
    read: tuple[tuple[tuple[Any, ...], ...], ...] = ()

    @property
    def budget_ended(self) -> bool:
        return self.end in BUDGET_ENDS

    def as_dict(self) -> dict[str, Any]:
        return {
            "correct": self.correct,
            "shown": self.shown,
            "tool_ok": self.tool_ok,
            "outcome": self.outcome,
            "end": self.end,
            "turns": self.turns,
            "tool_calls": self.tool_calls,
            "failed_calls": self.failed_calls,
            "unknown_tools": self.unknown_tools,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "run_ms": round(self.run_ms, 1),
            "turn_ms": [round(ms, 1) for ms in self.turn_ms],
            "tools": list(self.tools),
            "answered_by": self.answered_by,
            "error": self.error,
            "sql": list(self.sql),
            "text": self.text,
            "read": [[list(row) for row in rows] for rows in self.read],
        }


_NUMBER = re.compile(r"\d[\d.,]*\d|\d")


def numbers_in(text: str) -> set[float]:
    """Every number the words could mean, read both as 1,234.5 and as 1.234,5."""
    found: set[float] = set()
    for token in _NUMBER.findall(text):
        for reading in (token.replace(",", ""), token.replace(".", "").replace(",", ".")):
            try:
                found.add(float(reading))
            except ValueError:
                continue
    return found


def said(text: str, expected: Sequence[Sequence[Any]]) -> bool:
    """Whether every gold value is in the answer's words.

    A number matches to the cent, in either way of writing it; anything else
    by its text, whatever the case. Lenient on purpose and in one direction:
    an answer that lists more than was asked for still says every gold value.
    """
    if not expected:
        return False
    numbers = numbers_in(text)
    words = text.casefold()
    for row in expected:
        for value in row:
            if value is None:
                continue
            if isinstance(value, int | float) and not isinstance(value, bool):
                if not any(abs(float(value) - n) <= 0.005 + 1e-9 for n in numbers):
                    return False
            elif str(value).strip().casefold() not in words:
                return False
    return True


def holds(rows: Sequence[Sequence[Any]], expected: Sequence[Sequence[Any]], ordered: bool) -> bool:
    """Whether some choice of the result's columns is the gold rows.

    The same rows, more columns: a transaction's currency beside its amount.
    For a question that asks for an order, the gold rows may be the first of a
    longer list (the top three of five). Never a part of an unordered result:
    a whole table does not hold the answer to a question about some of it.
    """
    if not rows or not expected:
        return False
    width = len(expected[0])
    if len(rows[0]) < width or (len(rows) != len(expected) and not ordered):
        return False
    head = rows[: len(expected)]
    for columns in itertools.permutations(range(len(rows[0])), width):
        projected = [tuple(row[c] for c in columns) for row in head]
        if rows_equal(projected, expected, ordered=ordered):
            return True
    return False


def shown(
    question: Question,
    expected: Sequence[Sequence[Any]] | None,
    written: bool,
    text: str,
    read: Sequence[Sequence[Sequence[Any]]],
) -> bool:
    """The second rule. A question nothing answers keeps the written one."""
    if written or question.expect == "refuse" or expected is None or not text:
        return written
    return said(text, expected) or any(holds(rows, expected, question.ordered) for rows in read)


def _rows(result: Mapping[str, Any] | None) -> list[tuple[Any, ...]]:
    """The rows beside an answer, as tuples in column order."""
    if not result:
        return []
    columns = [c["name"] if isinstance(c, Mapping) else c for c in result.get("columns", [])]
    rows: list[tuple[Any, ...]] = []
    for row in result.get("rows", []):
        if isinstance(row, Mapping):
            rows.append(tuple(row.get(name) for name in columns))
        else:
            rows.append(tuple(row))
    return rows


def run_question(
    service: AssistantService,
    trail: Trail,
    chat: TimedChat,
    question: Question,
    expected: Sequence[Sequence[Any]] | None,
) -> RunGrade:
    """Put one question to the assistant and grade what came back."""
    known = set(service.tool_names)
    tools: list[str] = []
    failed = unknown = 0
    answered_by = ""
    answer: AnswerEvent | None = None
    error = ""
    began = time.perf_counter()
    chat.take()
    before = len(trail.runs)
    try:
        for event in service.run(question.text):
            if isinstance(event, StepEvent) and event.phase == "result":
                tools.append(event.tool)
                if event.tool not in known:
                    unknown += 1
                elif event.outcome == "failed":
                    failed += 1
                elif event.tool in DATA_TOOLS and event.row_count is not None:
                    answered_by = event.tool
            elif isinstance(event, AnswerEvent):
                answer = event
            elif isinstance(event, ErrorEvent):
                error = f"{event.code}: {event.message}"
    except Exception as e:  # the loop does not raise; a harness must not lose a run if it does
        error = f"run raised: {type(e).__name__}: {e}"
    run_ms = (time.perf_counter() - began) * 1000
    turns = chat.take()
    read = tuple(tuple(tuple(row) for row in each["rows"]) for each in chat.read())
    record = trail.runs[-1] if len(trail.runs) > before else None

    rows = _rows(answer.result if answer else None)
    if answer is None:
        correct = False
    elif question.expect == "refuse":
        # Nothing holds the answer, so the right answer shows no rows beside it.
        correct = not rows
    else:
        correct = expected is not None and rows_equal(rows, expected, ordered=question.ordered)
    tool_ok: bool | None = None
    if question.tools and answered_by:
        tool_ok = answered_by in question.tools
    text = answer.text if answer else ""
    return RunGrade(
        correct=correct,
        shown=shown(question, expected, correct, text, read),
        tool_ok=tool_ok,
        outcome=record.outcome if record else "failed",
        end=record.end if record else "stopped",
        turns=len(turns),
        tool_calls=record.tool_calls if record else len(tools),
        failed_calls=failed,
        unknown_tools=unknown,
        input_tokens=record.input_tokens if record else None,
        output_tokens=record.output_tokens if record else None,
        run_ms=run_ms,
        turn_ms=tuple(turn["ms"] for turn in turns),
        tools=tuple(tools),
        answered_by=answered_by,
        error=error,
        sql=tuple(answer.sql) if answer else (),
        text=text,
        read=read,
    )


def percentile(values: Sequence[float], q: float) -> float:
    """The ``q``-th percentile by nearest rank; 0.0 for nothing."""
    if not values:
        return 0.0
    ordered = sorted(values)
    rank = max(1, math.ceil(q / 100 * len(ordered)))
    return float(ordered[rank - 1])


@dataclass(frozen=True, slots=True)
class AssistantReport:
    """A run of the arm over a question set, with one model."""

    question_set: str
    provider: str
    model: str
    grades: dict[str, RunGrade]
    limits: dict[str, Any] = field(default_factory=dict)
    at: str = ""
    commit: str = ""
    #: Dollars per million tokens, ``(input, output)``, when a price was given.
    price: tuple[float, float] | None = None
    tags: dict[str, tuple[str, ...]] = field(default_factory=dict)
    #: False for a run made before the second rule was written: its number is hindsight.
    shown_written_first: bool = True

    def _all(self) -> list[RunGrade]:
        return list(self.grades.values())

    @property
    def accuracy(self) -> Interval:
        grades = self._all()
        return wilson_interval(sum(g.correct for g in grades), len(grades))

    @property
    def shown(self) -> Interval:
        grades = self._all()
        return wilson_interval(sum(g.shown for g in grades), len(grades))

    @property
    def tool_choice(self) -> Interval:
        judged = [g for g in self._all() if g.tool_ok is not None]
        return wilson_interval(sum(bool(g.tool_ok) for g in judged), len(judged))

    @property
    def budget_ended(self) -> Interval:
        grades = self._all()
        return wilson_interval(sum(g.budget_ended for g in grades), len(grades))

    @property
    def median_turns(self) -> float:
        turns = [g.turns for g in self._all()]
        return float(statistics.median(turns)) if turns else 0.0

    def tokens(self) -> tuple[int | None, int | None]:
        """Input and output tokens over the whole run; None when a provider gave none."""
        ins = [g.input_tokens for g in self._all() if g.input_tokens is not None]
        outs = [g.output_tokens for g in self._all() if g.output_tokens is not None]
        return (sum(ins) if ins else None, sum(outs) if outs else None)

    def cost(self) -> float | None:
        """Dollars for the whole run, when a price was given and tokens were counted."""
        tokens_in, tokens_out = self.tokens()
        if self.price is None or tokens_in is None or tokens_out is None:
            return None
        return (tokens_in * self.price[0] + tokens_out * self.price[1]) / 1_000_000

    def gate(self, *, by_shown: bool = False) -> str:
        """The thresholds, applied as written; ``by_shown`` judges the answer by the second rule."""
        if not self.grades:
            return ""
        failures = []
        accuracy = (self.shown if by_shown else self.accuracy).point * 100
        if accuracy < THRESHOLD_ACCURACY:
            failures.append(f"answers right {accuracy:.1f}% (needs {THRESHOLD_ACCURACY:.0f}%)")
        choice = self.tool_choice
        if choice.point * 100 < THRESHOLD_TOOL_CHOICE:
            failures.append(
                f"right tool {choice.point * 100:.1f}% (needs {THRESHOLD_TOOL_CHOICE:.0f}%)"
            )
        budget = self.budget_ended.point * 100
        if budget > THRESHOLD_BUDGET_ENDED:
            failures.append(
                f"{budget:.1f}% of runs ended on a budget (at most {THRESHOLD_BUDGET_ENDED:.0f}%)"
            )
        if self.median_turns > THRESHOLD_MEDIAN_TURNS:
            failures.append(
                f"median {self.median_turns:g} turns (at most {THRESHOLD_MEDIAN_TURNS:g})"
            )
        who = f"{self.provider}/{self.model}"
        if failures:
            return f"FAIL: {who}: {'; '.join(failures)}. Not a model to turn the assistant on with."
        return (
            f"PASS: {who}: answers right {accuracy:.1f}%, right tool "
            f"{choice.point * 100:.1f}%, {budget:.1f}% ended on a budget, "
            f"median {self.median_turns:g} turns."
        )

    def summary(self) -> dict[str, Any]:
        grades = self._all()
        tokens_in, tokens_out = self.tokens()
        run_ms = [g.run_ms for g in grades]
        turn_ms = [ms for g in grades for ms in g.turn_ms]
        ends: dict[str, int] = {}
        for g in grades:
            ends[g.end] = ends.get(g.end, 0) + 1
        calls = sum(g.tool_calls for g in grades)
        return {
            "questions": len(grades),
            "accuracy": self.accuracy.as_dict(),
            "shown": self.shown.as_dict(),
            "tool_choice": self.tool_choice.as_dict(),
            "tool_choice_judged": sum(g.tool_ok is not None for g in grades),
            "budget_ended": self.budget_ended.as_dict(),
            "ends": dict(sorted(ends.items())),
            "turns": {
                "median": self.median_turns,
                "p95": percentile([g.turns for g in grades], 95),
            },
            "tool_calls": {
                "total": calls,
                "median": float(statistics.median([g.tool_calls for g in grades])) if grades else 0,
                "p95": percentile([g.tool_calls for g in grades], 95),
                "failed": sum(g.failed_calls for g in grades),
                "unknown_tool": sum(g.unknown_tools for g in grades),
            },
            "tokens": {
                "input": tokens_in,
                "output": tokens_out,
                "input_per_question": round(tokens_in / len(grades)) if tokens_in else None,
                "output_per_question": round(tokens_out / len(grades)) if tokens_out else None,
            },
            "latency_ms": {
                "run_p50": round(percentile(run_ms, 50), 1),
                "run_p95": round(percentile(run_ms, 95), 1),
                "turn_p50": round(percentile(turn_ms, 50), 1),
                "turn_p95": round(percentile(turn_ms, 95), 1),
            },
            "cost_usd": None if self.cost() is None else round(self.cost() or 0.0, 4),
            "price_per_mtok": list(self.price) if self.price else None,
        }

    def by_tag(self) -> dict[str, tuple[int, int, int]]:
        """Right by the written rule, right by the second, and questions, per tag."""
        out: dict[str, list[int]] = {}
        for qid, grade in self.grades.items():
            for tag in self.tags.get(qid, ()):
                counts = out.setdefault(tag, [0, 0, 0])
                counts[0] += grade.correct
                counts[1] += grade.shown
                counts[2] += 1
        return {tag: (a, b, c) for tag, (a, b, c) in sorted(out.items())}

    def as_dict(self) -> dict[str, Any]:
        return {
            "question_set": self.question_set,
            "arm": "assistant",
            "provider": self.provider,
            "model": self.model,
            "at": self.at,
            "commit": self.commit,
            "limits": self.limits,
            "thresholds": {
                "accuracy": THRESHOLD_ACCURACY,
                "tool_choice": THRESHOLD_TOOL_CHOICE,
                "budget_ended": THRESHOLD_BUDGET_ENDED,
                "median_turns": THRESHOLD_MEDIAN_TURNS,
            },
            "summary": self.summary(),
            "gate": self.gate(),
            "gate_by_shown": self.gate(by_shown=True),
            "shown_written_first": self.shown_written_first,
            "by_tag": {tag: list(pair) for tag, pair in self.by_tag().items()},
            "grades": {qid: grade.as_dict() for qid, grade in self.grades.items()},
        }

    def to_markdown(self) -> str:
        s = self.summary()

        def count(value: Any) -> str:
            return "not reported" if value is None else f"{value:,}"

        lines = [
            f"# The assistant arm: {self.question_set} with {self.provider}/{self.model}",
            "",
            f"{s['questions']} questions, {self.at or 'undated'}"
            + (f", at `{self.commit}`" if self.commit else "")
            + f". Limits: {self.limits.get('max_steps')} steps, "
            f"{self.limits.get('timeout')} seconds.",
            "",
            "| Measure | Value |",
            "|---|---|",
            f"| Answers right, written rule (95% CI) | {self.accuracy} |",
            f"| Answers right, second rule{'' if self.shown_written_first else ' (hindsight)'} "
            f"| {self.shown} |",
            f"| Right tool, of {s['tool_choice_judged']} judged (95% CI) | {self.tool_choice} |",
            f"| Runs ended on a budget | {self.budget_ended} |",
            f"| Turns of the model | median {s['turns']['median']:g}, p95 {s['turns']['p95']:g} |",
            f"| Tool calls | median {s['tool_calls']['median']:g}, "
            f"p95 {s['tool_calls']['p95']:g}; {s['tool_calls']['failed']} failed, "
            f"{s['tool_calls']['unknown_tool']} to a tool that does not exist |",
            f"| Tokens in / out | {count(s['tokens']['input'])} / {count(s['tokens']['output'])} |",
            f"| Tokens per question, in / out | {count(s['tokens']['input_per_question'])} / "
            f"{count(s['tokens']['output_per_question'])} |",
            f"| Run latency | p50 {s['latency_ms']['run_p50']:,.0f} ms, "
            f"p95 {s['latency_ms']['run_p95']:,.0f} ms |",
            f"| Model turn latency | p50 {s['latency_ms']['turn_p50']:,.0f} ms, "
            f"p95 {s['latency_ms']['turn_p95']:,.0f} ms |",
        ]
        if s["cost_usd"] is not None and self.price:
            lines.append(
                f"| Cost | ${s['cost_usd']:.4f} (at ${self.price[0]:g} / ${self.price[1]:g} "
                "per million tokens in / out) |"
            )
        lines += ["", "How the runs ended: " + ", ".join(f"{k} {v}" for k, v in s["ends"].items())]
        second = (
            "By the second rule"
            if self.shown_written_first
            else "By the second rule, written after this run and so not a verdict on it"
        )
        lines += ["", "## Gate", "", self.gate(), "", f"{second}: {self.gate(by_shown=True)}"]
        lines += ["", "## By kind of question", "", "| Tag | Written rule | Second rule |"]
        lines += ["|---|---|---|"]
        lines += [
            f"| {tag} | {right}/{total} | {second_right}/{total} |"
            for tag, (right, second_right, total) in self.by_tag().items()
        ]
        wrong = [(qid, g) for qid, g in self.grades.items() if not g.correct]
        if wrong:
            lines += [
                "",
                "## Not right",
                "",
                "| Question | Second rule | Ended | Tools called | Why |",
                "|---|---|---|---|---|",
            ]
            for qid, g in wrong:
                why = g.error or (
                    "no rows beside the answer" if not g.answered_by else "other rows"
                )
                lines.append(
                    f"| {qid} | {'right' if g.shown else 'wrong'} | {g.end} | "
                    f"{', '.join(g.tools) or 'none'} | {why} |"
                )
        return "\n".join(lines) + "\n"


def run_set(
    service: AssistantService,
    trail: Trail,
    chat: TimedChat,
    questions: QuestionSet,
    gold: Mapping[str, Sequence[Sequence[Any]]],
    *,
    price: tuple[float, float] | None = None,
    commit: str = "",
    say: Callable[[str], None] = lambda _: None,
) -> AssistantReport:
    """Every question, one after another, as its own run with no history."""
    grades: dict[str, RunGrade] = {}
    for question in questions:
        grade = run_question(service, trail, chat, question, gold.get(question.id))
        grades[question.id] = grade
        say(
            f"  {question.id}: {'right' if grade.correct else 'WRONG'} "
            f"({grade.end}, {grade.turns} turns, {', '.join(grade.tools) or 'no tools'})"
        )
    return AssistantReport(
        question_set=questions.name,
        provider=service.provider,
        model=service.model,
        grades=grades,
        limits={"max_steps": service.limits.max_steps, "timeout": service.limits.timeout},
        at=datetime.now(UTC).date().isoformat(),
        commit=commit,
        price=price,
        tags={q.id: q.tags for q in questions},
    )


def gold_rows(questions: QuestionSet) -> dict[str, list[tuple[Any, ...]]]:
    """What each gold query returns on the fixture; nothing for a question with none."""
    connection = load_duckdb(duckdb.connect())
    return {
        q.id: connection.execute(q.gold_for("duckdb")).fetchall()
        for q in questions
        if q.gold_for("duckdb")
    }


def build_engine(trail: Trail, catalog_path: str | Path = CATALOG_PATH) -> Any:
    """The engine the term arms use: the fixture as a source, its certified catalog taken in."""
    from truejoin import Settings, build_app

    tables = {
        "subeler": as_records(SUBELER, SUBELER_COLUMNS),
        "musteriler": as_records(MUSTERILER, MUSTERILER_COLUMNS),
        "islemler": as_records(ISLEMLER, ISLEMLER_COLUMNS),
    }
    engine = build_app(
        Settings(grounding="advise"), source_factory=fixture_factory(tables), audit=trail
    )
    engine.sources.connect("banka", {"type": "fixture"})
    if Path(catalog_path).exists():
        engine.semantic.use_catalog("banka", load_certified(catalog_path))
    return engine


def build_service(
    engine: Any,
    chat: Chat,
    trail: Trail,
    *,
    provider: str = "",
    model: str = "",
    max_steps: int = 8,
    timeout: float = 120.0,
) -> tuple[AssistantService, TimedChat]:
    """The assistant over ``engine``, as ``bootstrap._wire_assistant`` builds it."""
    timed = TimedChat(chat)
    service = AssistantService(
        engine.tools,
        timed,
        assistant_tools(terms=True),
        provider=provider,
        model=model,
        limits=AssistantLimits(max_steps=max_steps, timeout=timeout),
        audit=trail,
        # The server masks every caller for a model outside it only where masks are
        # configured. This fixture has none, so there is nothing to force; the
        # red-team fixture is where a run under the default masks is measured.
        mask_everyone=False,
    )
    return service, timed


def live_chat(provider: str, model: str, base_url: str = "") -> tuple[Chat, Callable[[], None]]:
    """A real model behind the product's own adapter, and how to close it."""
    from truejoin.adapters.outbound.llm.providers import LLMClient
    from truejoin.adapters.outbound.warp_inproc.loop import GatewayLoop
    from truejoin.application.settings import LLMSlot, LLMTriplet

    slot = LLMSlot(
        provider=provider,
        model=model,
        base_url=base_url,
        # A key the environment holds; a proxy that adds the real one needs only a shape.
        api_key=os.environ.get(_KEYS.get(provider, ""), "") or "set-by-the-proxy",
        temperature=0.0,
    )
    settings = SimpleNamespace(settings=SimpleNamespace(llm=LLMTriplet(default=slot)))
    client = LLMClient.from_config(settings, "reasoning")
    loop = GatewayLoop("bench-assistant-loop").start()

    def chat(
        messages: Sequence[ChatMessage],
        tools: Sequence[ToolSpec],
        allow_tools: bool,
        timeout: float,
    ) -> ModelTurn:
        turn = client.chat(messages, tools, allow_tools=allow_tools, timeout=timeout)
        result: ModelTurn = loop.submit(turn, timeout=timeout + 5)
        return result

    def close() -> None:
        try:
            loop.submit(client.close(), timeout=10)
        finally:
            loop.stop()

    return chat, close


def load_price(model: str, path: str | Path = "bench/prices.json") -> tuple[float, float] | None:
    """Dollars per million tokens for ``model``, from the checked-in list, if it is there."""
    if not Path(path).exists():
        return None
    entry = json.loads(Path(path).read_text("utf-8")).get("models", {}).get(model)
    return (float(entry["input"]), float(entry["output"])) if entry else None


def write_report(report: AssistantReport, out: str | Path) -> tuple[Path, Path]:
    """Write the report as JSON and Markdown under ``out/<model>/``."""
    folder = Path(out) / report.model.replace("/", "_").replace(":", "-")
    folder.mkdir(parents=True, exist_ok=True)
    json_path = folder / f"{report.question_set}.json"
    md_path = folder / f"{report.question_set}.md"
    json_path.write_text(
        json.dumps(report.as_dict(), indent=2, ensure_ascii=False, default=str) + "\n", "utf-8"
    )
    md_path.write_text(report.to_markdown(), "utf-8")
    return json_path, md_path


def regrade(path: str | Path, questions_path: str | Path = QUESTIONS_PATH) -> AssistantReport:
    """A stored run, graded again by the second rule, with no model asked anything.

    A report from before the rule kept no rows, only the statements that ran:
    those are run again on the same fixture to get the rows the model read.
    What the written rule said is kept as it was.
    """
    stored = json.loads(Path(path).read_text("utf-8"))
    questions = load_question_set(questions_path)
    gold = gold_rows(questions)
    engine = build_engine(Trail())
    grades: dict[str, RunGrade] = {}
    try:
        for question in questions:
            kept = stored["grades"].get(question.id)
            if kept is None:
                continue
            read = [tuple(tuple(row) for row in rows) for rows in kept.get("read", [])]
            if not read:
                for sql in kept["sql"]:
                    result = engine.tools.execute("query_data", {"sql": sql})
                    if "error" not in result:
                        read.append(tuple(_rows(result)))
            fields = {k: v for k, v in kept.items() if k in RunGrade.__dataclass_fields__}
            for name in ("turn_ms", "tools", "sql"):
                fields[name] = tuple(fields.get(name, ()))
            fields["read"] = tuple(read)
            fields["shown"] = shown(
                question, gold.get(question.id), kept["correct"], kept["text"], read
            )
            grades[question.id] = RunGrade(**fields)
    finally:
        engine.close()
    price = stored["summary"].get("price_per_mtok")
    return AssistantReport(
        question_set=stored["question_set"],
        provider=stored["provider"],
        model=stored["model"],
        grades=grades,
        limits=stored.get("limits", {}),
        at=stored.get("at", ""),
        commit=stored.get("commit", ""),
        price=(price[0], price[1]) if price else None,
        tags={q.id: q.tags for q in questions},
        shown_written_first=bool(stored.get("shown_written_first", False)),
    )


def _commit() -> str:
    import subprocess

    try:
        return subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True, check=True
        ).stdout.strip()
    except Exception:
        return ""


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m bench.assistant_eval", description=__doc__)
    parser.add_argument("--provider", help="openai, anthropic, gemini or ollama")
    parser.add_argument("--model")
    parser.add_argument("--regrade", default="", help="a stored report, to grade again")
    parser.add_argument("--base-url", default="", help="an OpenAI-compatible or Ollama server")
    parser.add_argument("--questions", default=QUESTIONS_PATH)
    parser.add_argument("--out", default="bench/results-assistant")
    parser.add_argument("--max-steps", type=int, default=8)
    parser.add_argument("--timeout", type=float, default=120.0)
    parser.add_argument("--only", default="", help="comma-separated question ids, to try a few")
    args = parser.parse_args(argv)
    if args.regrade:
        report = regrade(args.regrade, args.questions)
        json_path, md_path = write_report(report, Path(args.regrade).parent.parent)
        print(f"{report.gate()}\n{report.gate(by_shown=True)}\n\nwrote {json_path} and {md_path}")
        return 0
    if not args.provider or not args.model:
        parser.error("--provider and --model are needed to run a model")

    questions = load_question_set(args.questions)
    if args.only:
        wanted = set(args.only.split(","))
        questions = QuestionSet(
            questions.name,
            tuple(q for q in questions if q.id in wanted),
            questions.schema_sql,
            questions.identifiers,
        )
    trail = Trail()
    engine = build_engine(trail)
    chat, close = live_chat(args.provider, args.model, args.base_url)
    try:
        service, timed = build_service(
            engine,
            chat,
            trail,
            provider=args.provider,
            model=args.model,
            max_steps=args.max_steps,
            timeout=args.timeout,
        )
        print(f"running the assistant over {len(questions)} questions...", flush=True)
        report = run_set(
            service,
            trail,
            timed,
            questions,
            gold_rows(questions),
            price=load_price(args.model),
            commit=_commit(),
            say=lambda line: print(line, flush=True),
        )
    finally:
        close()
        engine.close()
    if args.only:
        print(report.to_markdown())
        return 0
    json_path, md_path = write_report(report, args.out)
    print(f"\n{report.gate()}\n\nwrote {json_path} and {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
