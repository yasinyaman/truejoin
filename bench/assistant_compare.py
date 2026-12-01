"""The assistant arm's runs side by side: one row per model, and the paired differences.

Reads the reports ``bench.assistant_eval`` wrote and changes none of them.

    python -m bench.assistant_compare [bench/results-assistant] [banka-assistant]
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from bench.stats import mcnemar_exact


def load_reports(folder: str | Path, question_set: str) -> list[dict[str, Any]]:
    """Every stored report for ``question_set``, by date and then by model."""
    reports = [
        json.loads(path.read_text("utf-8"))
        for path in sorted(Path(folder).glob(f"*/{question_set}.json"))
    ]
    return sorted(reports, key=lambda r: (r.get("at", ""), r["model"]))


def _share(interval: dict[str, float], total: int) -> str:
    return f"{round(interval['point'] * total)}/{total}"


def _seconds(ms: float) -> str:
    return f"{ms / 1000:.1f} s"


def to_markdown(reports: list[dict[str, Any]], question_set: str) -> str:
    lines = [
        f"# The assistant arm, by model: {question_set}",
        "",
        "| Model | Run | Written rule | Second rule | Right tool | Ended on a budget "
        "| Turns (median, p95) | Tokens in / out per question | Run p50 / p95 | Cost | Gate |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for report in reports:
        s = report["summary"]
        first = report.get("shown_written_first", True)
        gate = report["gate_by_shown"] if first else report["gate"]
        tokens = s["tokens"]
        per = (
            "not reported"
            if tokens["input_per_question"] is None
            else f"{tokens['input_per_question']:,} / {tokens['output_per_question']:,}"
        )
        lines.append(
            f"| {report['provider']} `{report['model']}` | {report.get('at', '')} "
            f"| {_share(s['accuracy'], s['questions'])} "
            f"| {_share(s['shown'], s['questions'])}{'' if first else ' (hindsight)'} "
            f"| {_share(s['tool_choice'], s['tool_choice_judged'])} "
            f"| {_share(s['budget_ended'], s['questions'])} "
            f"| {s['turns']['median']:g}, {s['turns']['p95']:g} | {per} "
            f"| {_seconds(s['latency_ms']['run_p50'])} / {_seconds(s['latency_ms']['run_p95'])} "
            f"| {'' if s['cost_usd'] is None else f'${s["cost_usd"]:.2f}'} "
            f"| {gate.split(':')[0]}{'' if first else ' (written rule)'} |"
        )
    lines += [
        "",
        "The gate is read by the second rule for a model run after that rule was written, "
        "and by the written rule for the one run before it.",
    ]
    if len(reports) > 1:
        lines += [
            "",
            "## Paired, by the second rule (McNemar exact)",
            "",
            "| First | Second | Only first right | Only second right | p |",
            "|---|---|---|---|---|",
        ]
        for i, first_report in enumerate(reports):
            for second_report in reports[i + 1 :]:
                ids = [q for q in first_report["grades"] if q in second_report["grades"]]
                result = mcnemar_exact(
                    [first_report["grades"][q]["shown"] for q in ids],
                    [second_report["grades"][q]["shown"] for q in ids],
                )
                lines.append(
                    f"| `{first_report['model']}` | `{second_report['model']}` "
                    f"| {result.only_first} | {result.only_second} | {result.p_value:.2f} |"
                )
    return "\n".join(lines) + "\n"


def main(folder: str = "bench/results-assistant", question_set: str = "banka-assistant") -> int:
    reports = load_reports(folder, question_set)
    if not reports:
        print(f"no reports for {question_set} under {folder}")
        return 1
    path = Path(folder) / f"compare-{question_set}.md"
    path.write_text(to_markdown(reports, question_set), "utf-8")
    print(path.read_text("utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(*sys.argv[1:3]))
