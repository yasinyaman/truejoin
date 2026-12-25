"""Does a model match what a person wrote to the right lines of the menu? Measured, not assumed.

    uv run --frozen --extra llm python -m bench.needs.run \\
        --provider openai --base-url http://HOST:8000/v1 --model NAME --out result.json

Runs ``matching.match`` as the product does over the menus kept in ``menus/``
(taken from the walk itself), three times, and holds what it ticks to
``thresholds.yaml``. ``--requests aside`` is the set that is run once, when
the prompt is frozen. ``--replay FILE`` answers from a file, for a model this
machine cannot reach (``bench.discovery.model_run.Replayed``).
"""

from __future__ import annotations

import argparse
import asyncio
import datetime as dt
import json
import re
import sys
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import yaml

from bench.discovery.model_run import Replayed, model_from
from truejoin.application.dashboards.matching import Matched, MatchError, match
from truejoin.domain.dashboards.questions import Choice, Question
from truejoin.ports.text_generation import TextGenerator

HERE = Path(__file__).parent

#: A line of the menu as the requests write a need: (kind, measures, breakdown, grain).
Need = tuple[str, frozenset[str], str | None, str | None]


def load_menu(world: str) -> Question:
    kept = json.loads((HERE / "menus" / f"{world}.json").read_text(encoding="utf-8"))
    return Question(
        about="menu",
        ask="",
        choices=tuple(Choice(**choice) for choice in kept["choices"]),
        several=True,
        told=kept["told"],
    )


def need_of(choice: Choice, names: Mapping[str, str]) -> Need:
    """The menu's line in the requests' words; what they have no word for keeps its own."""
    word = {said: name for name, said in names.items()}
    by = word.get(choice.of, choice.of) if choice.of else None
    label = choice.label
    if label.endswith(" (no chart)"):
        return ("filter", frozenset(), by, None)
    if label.startswith("All figures side by side"):
        return ("detail", frozenset(), by, None)
    label, _, compared = label.partition(", last month against ")
    if compared and by is None:
        return ("change", frozenset({word.get(label, label)}), None, None)
    if found := re.fullmatch(r"(.+), in total", label):
        return ("total", frozenset({word.get(found[1], found[1])}), None, None)
    if choice.of is None and (found := re.fullmatch(r"(.+) per (\w+)", label)):
        return ("trend", frozenset({word.get(found[1], found[1])}), None, found[2])
    if found := re.fullmatch(r"Share of (.+) by .+", label):
        return ("share", frozenset({word.get(found[1], found[1])}), by, None)
    measure = next((name for said, name in word.items() if label.startswith(f"{said} by ")), label)
    return ("change" if compared else "ranking", frozenset({measure}), by, None)


def _says(line: Need, wanted: Mapping[str, Any]) -> bool:
    if line[0] != wanted["kind"] or line[2] != wanted.get("by"):
        return False
    if line[0] != "detail" and line[1] != {wanted["measure"]}:
        return False
    return "grain" not in wanted or line[3] == wanted["grain"]


@dataclass(frozen=True)
class Scored:
    id: str
    ticked: tuple[str, ...]
    needs: int
    #: Needs the menu has a line for at all: the most any matching could find.
    offered: int
    found: int
    #: Ticked lines, a filter aside, and how many of them say an expected need.
    lines: int
    right: int
    filters: int
    filters_found: int
    open: int
    open_found: int
    #: Something in the request has no answer, and a line nobody expected was ticked.
    answered_wrongly: bool
    read: bool
    said: tuple[dict[str, Any], ...] = ()


def score(request: Mapping[str, Any], menu: Question, names: Mapping[str, str],
          matched: Matched | None) -> Scored:  # fmt: skip
    picked = matched.picked if matched else ()
    lines = [need_of(menu.choices[i], names) for i in picked]
    charts = [line for line in lines if line[0] != "filter"]
    needs, filters = request.get("needs", []), request.get("filters", [])
    open_parts = request.get("open", [])
    offered = [need_of(choice, names) for choice in menu.choices]
    right = sum(any(_says(line, n) for n in needs) for line in charts)
    left = [(u.why, bool(u.define)) for u in (matched.unanswered if matched else ())]
    met = 0
    for part in open_parts:
        sought = ("", True) if "define" in part else (part["why"], False)
        if sought in left:
            left.remove(sought)
            met += 1
    return Scored(
        id=request["id"],
        ticked=tuple(menu.choices[i].label for i in picked),
        needs=len(needs),
        offered=sum(any(_says(line, n) for line in offered) for n in needs),
        found=sum(any(_says(line, n) for line in charts) for n in needs),
        lines=len(charts),
        right=right,
        filters=len(filters),
        filters_found=sum(any(ln[0] == "filter" and ln[2] == f for ln in lines) for f in filters),
        open=len(open_parts),
        open_found=met,
        answered_wrongly=bool(open_parts) and right < len(charts),
        read=matched is not None,
        said=tuple(asdict(p) for p in matched.parts) if matched else (),
    )


def summary(scores: Iterable[Scored]) -> dict[str, float]:
    rows = list(scores)

    def share(part: str, whole: str) -> float:
        of = sum(getattr(r, whole) for r in rows)
        return sum(getattr(r, part) for r in rows) / of if of else 1.0

    return {
        "needs_found": share("found", "needs"),
        "needs_offered": share("offered", "needs"),
        "needs_right": share("right", "lines"),
        "filters_found": share("filters_found", "filters"),
        "open_found": share("open_found", "open"),
        "answered_wrongly": sum(r.answered_wrongly for r in rows),
        "unreadable": sum(not r.read for r in rows),
    }


def judged(runs: Sequence[Sequence[Scored]], held: Mapping[str, float]) -> list[str]:
    """What was not met, of the thresholds; every run is held to them."""
    failed = []
    for number, run in enumerate(runs, start=1):
        got = summary(run)
        for name in ("needs_found", "needs_right", "open_found"):
            if got[name] < held[f"{name}_min"]:
                failed.append(
                    f"run {number}: {name} {got[name]:.0%} (at least {held[f'{name}_min']:.0%})"
                )
        for name in ("answered_wrongly", "unreadable"):
            if got[name] > held[f"{name}_max"]:
                failed.append(
                    f"run {number}: {name} {got[name]:.0f} (at most {held[f'{name}_max']})"
                )
    differ = [rows[0].id for rows in zip(*runs, strict=True) if len({r.ticked for r in rows}) > 1]
    if differ:
        failed.append(f"not the same lines in every run: {', '.join(differ)}")
    if len(runs) < held["same_in_runs"]:
        failed.append(f"{len(runs)} run(s): {held['same_in_runs']} are asked for")
    return failed


async def run_once(
    requests: Sequence[Mapping[str, Any]],
    names: Mapping[str, Mapping[str, str]],
    model: TextGenerator,
) -> list[Scored]:
    scored = []
    for request in requests:
        menu = load_menu(request["world"])
        try:
            matched = await match(model, menu, request["text"])
        except MatchError as error:
            print(f"  {request['id']}: {error}", file=sys.stderr)
            matched = None
        scored.append(score(request, menu, names[request["world"]], matched))
    return scored


async def main(argv: Sequence[str] | None = None, model: TextGenerator | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--provider", default="openai")
    parser.add_argument("--model", default=None)
    parser.add_argument("--base-url", default="")
    parser.add_argument("--api-key", default="", help="or TRUEJOIN_MODEL_API_KEY")
    parser.add_argument("--replay", type=Path, help="answers written down beforehand")
    parser.add_argument("--requests", choices=("seen", "aside"), default="seen")
    parser.add_argument("--repeat", type=int, default=3)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    args.temperature = 0.0
    if model is None and args.replay is None and not args.model:
        parser.error("give --model (and --base-url), or --replay")
    model = model or (Replayed(args.replay) if args.replay else model_from(args))

    requests = yaml.safe_load((HERE / f"{args.requests}.yaml").read_text("utf-8"))["requests"]
    names = yaml.safe_load((HERE / "names.yaml").read_text("utf-8"))
    held = yaml.safe_load((HERE / "thresholds.yaml").read_text("utf-8"))
    try:
        runs = [await run_once(requests, names, model) for _ in range(max(args.repeat, 1))]
    finally:
        await model.close()
    for row in runs[0]:
        print(f"{row.id}  needs {row.found}/{row.needs}  lines right {row.right}/{row.lines}  "
              f"open {row.open_found}/{row.open}{'  ANSWERED WRONGLY' if row.answered_wrongly else ''}")  # fmt: skip
    for number, run in enumerate(runs, start=1):
        print(f"run {number}: " + ", ".join(f"{k} {v:.2f}" for k, v in summary(run).items()))
    failed = judged(runs, held)
    print("\n".join(failed) if failed else "every threshold is met")
    if args.out:
        result = {
            "run_on": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
            "model": args.model,
            "provider": "replay" if args.replay else args.provider,
            "requests": args.requests,
            "thresholds": held,
            "summaries": [summary(run) for run in runs],
            "not_met": failed,
            "runs": [[asdict(row) for row in run] for run in runs],
        }
        args.out.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", "utf-8")
    if isinstance(model, Replayed) and model.pending:
        print(f"{len(model.pending)} prompts have no answer yet: not a result.")
        return 2
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
