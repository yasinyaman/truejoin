"""The held-out questions on both schemas, in one report.

Sixteen questions on one schema left every interval wide. This puts the bank
set (16) and the retail set (64) side by side and pooled, for the arm that
needs no model (``terms``: the product's ``answer_question``) and, when a
model is named, the two SQL arms it is compared with (``raw``, ``catalog``).

    python -m bench.heldout_report
    python -m bench.heldout_report --provider anthropic --model claude-opus-5-5
    python -m bench.heldout_report --provider ollama --model qwen2.5-coder:7b

Neither set was used to tune the planner. The two catalogs were written by
different models (the bank's by qwen2.5-coder:7b, the retail one by
claude-opus-5-5); each file says which.
"""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import duckdb

from bench.arms import TextToSqlArm
from bench.dataset import load_question_set
from bench.models import ClientModel, DuckDBExecutor, OllamaModel
from bench.run_duckdb import CATALOG_CONTEXT, term_arms
from bench.runner import ArmResult, run_arm
from bench.schemas import BANKA, PERAKENDE, BenchSchema
from bench.stats import mcnemar_exact, wilson_interval

SCHEMAS = (BANKA, PERAKENDE)


def run_schema(schema: BenchSchema, model: Any = None) -> tuple[list[str], list[ArmResult]]:
    """The arms over one schema's held-out questions; the SQL arms only with a model."""
    questions = load_question_set(schema.heldout_path)
    executor = DuckDBExecutor(schema.load_duckdb(duckdb.connect()))
    gold = {q.id: executor.run(q.gold_for("duckdb")) for q in questions}
    arms: list[Any] = []
    if model is not None:
        # The bank's context is the one its earlier runs were given, word for word.
        context = CATALOG_CONTEXT if schema is BANKA else schema.context()
        arms += [
            TextToSqlArm("raw", model, executor, questions.schema_sql, "DuckDB"),
            TextToSqlArm("catalog", model, executor, context, "DuckDB"),
        ]
    arms += term_arms(None, schema.records(), schema.names, schema.catalog_path, schema)[:1]
    results = [
        run_arm(arm, tuple(questions), gold, "duckdb", questions.identifiers) for arm in arms
    ]
    return [q.id for q in questions], results


def build(model: Any = None, label: str = "") -> dict[str, Any]:
    """Per schema and pooled: right answers with their interval, answers that did not run, pairs."""
    per: dict[str, dict[str, dict[str, bool]]] = {}
    invented: dict[str, dict[str, int]] = {}
    sizes: dict[str, int] = {}
    for schema in SCHEMAS:
        ids, results = run_schema(schema, model)
        sizes[schema.source] = len(ids)
        for result in results:
            grades = result.grades
            per.setdefault(result.name, {})[schema.source] = {
                qid: grades[qid].correct for qid in ids
            }
            # Not the count of invented names: read out of SQL, it takes a table's
            # short name or a function for one. A statement that ran named nothing
            # that is not there, so what is counted is what did not run.
            invented.setdefault(result.name, {})[schema.source] = sum(
                bool(grades[qid].error) for qid in ids
            )
    arms: dict[str, Any] = {}
    for name, by_schema in per.items():
        row: dict[str, Any] = {}
        pooled: list[bool] = []
        for source, right in by_schema.items():
            values = list(right.values())
            pooled += values
            row[source] = {
                "right": sum(values),
                "of": len(values),
                "interval": wilson_interval(sum(values), len(values)).as_dict(),
                "failed": invented[name][source],
            }
        row["pooled"] = {
            "right": sum(pooled),
            "of": len(pooled),
            "interval": wilson_interval(sum(pooled), len(pooled)).as_dict(),
            "failed": sum(invented[name].values()),
        }
        arms[name] = row
    pairs = []
    names = list(per)
    for i, first in enumerate(names):
        for second in names[i + 1 :]:
            a = [ok for source in per[first] for ok in per[first][source].values()]
            b = [ok for source in per[second] for ok in per[second][source].values()]
            result = mcnemar_exact(a, b)
            pairs.append(
                {
                    "first": first,
                    "second": second,
                    "only_first": result.only_first,
                    "only_second": result.only_second,
                    "p_value": result.p_value,
                }
            )
    return {
        "model": label,
        "questions": sizes,
        "arms": arms,
        "pairs": pairs,
        "grades": per,
    }


def _cell(entry: dict[str, Any]) -> str:
    low, high = entry["interval"]["low"] * 100, entry["interval"]["high"] * 100
    return f"{entry['right']}/{entry['of']} [{low:.0f}%, {high:.0f}%]"


def to_markdown(report: dict[str, Any]) -> str:
    sizes = report["questions"]
    total = sum(sizes.values())
    lines = [
        "# The held-out questions, on two schemas",
        "",
        ("Model for the SQL arms: `" + report["model"] + "`." if report["model"] else "No model."),
        "",
        "| Arm | "
        + " | ".join(f"{source} ({n})" for source, n in sizes.items())
        + f" | pooled ({total}) | Did not run |",
        "|---|" + "---|" * (len(sizes) + 2),
    ]
    for name, row in report["arms"].items():
        cells = " | ".join(_cell(row[source]) for source in sizes)
        lines.append(f"| {name} | {cells} | {_cell(row['pooled'])} | {row['pooled']['failed']} |")
    if report["pairs"]:
        lines += [
            "",
            f"## Paired over the {total} (McNemar exact)",
            "",
            "| First | Second | Only first right | Only second right | p |",
            "|---|---|---|---|---|",
        ]
        lines += [
            f"| {p['first']} | {p['second']} | {p['only_first']} | {p['only_second']} "
            f"| {p['p_value']:.3f} |"
            for p in report["pairs"]
        ]
    return "\n".join(lines) + "\n"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m bench.heldout_report")
    parser.add_argument("--provider", default="")
    parser.add_argument("--model", default="")
    parser.add_argument("--base-url", default="")
    parser.add_argument("--out", default="bench/results-heldout")
    args = parser.parse_args(argv)
    model: Any = None
    if args.model:
        model = (
            OllamaModel(model=args.model)
            if args.provider == "ollama"
            else ClientModel(args.provider, args.model, args.base_url)
        )
    try:
        report = build(model, args.model)
    finally:
        if isinstance(model, ClientModel):
            model.close()
    folder = Path(args.out) / (args.model.replace("/", "_").replace(":", "-") or "no-model")
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "heldout.json").write_text(json.dumps(report, indent=2) + "\n", "utf-8")
    (folder / "heldout.md").write_text(to_markdown(report), "utf-8")
    print(to_markdown(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
