"""Does a model pick links as well as a person who knows? Measured, not assumed.

    uv run --frozen --extra llm python -m bench.discovery.model_run \\
        --base-url http://HOST:8000/v1 --model NAME [--worlds DIR ...] [--repeat 3]

Where a database declares no foreign key, discovery asks a person which of the
links the data listed are right (ADR 17). Here the same lists go to a model
instead, and three answerers are compared on every world:

* ``person``: someone who knows the right profile. What can be reached at best.
* ``ticks``: the list as it comes, ticked where a column is named after a key.
  What ``--no-input`` takes today.
* ``model``: the model, given the names on the list and nothing read from a row.

Every other question is answered by the person who knows, so the difference
between the three is the links alone. A world's declared foreign keys are
hidden from discovery and used, with its answer sheet, as the right links;
a world that declares none has only its answer sheet, so a right link the
sheet does not use counts against the model.

``--worlds`` takes folders laid out like ``bench/discovery/heldout/*``. Point it
at worlds discovery has not been developed against: only those say anything
about schemas it has not seen. The worlds it runs by default have all been
looked at.

What the model is held to is written below, before it was run on anything.
"""

from __future__ import annotations

import argparse
import asyncio
import dataclasses
import datetime as dt
import hashlib
import json
import os
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from bench.discovery.run import LinksAnswer, _links_of, discover_and_score
from bench.discovery.score import Score, verdict
from bench.discovery.worlds import (
    ENGINE_OF,
    KeysHidden,
    World,
    WorldGateway,
    load_world_from,
)
from bench.live_adapters import server_label
from truejoin.adapters.outbound.dashboards.pattern_files import builtin_patterns
from truejoin.adapters.outbound.db.profiler import SqlTableProfiler
from truejoin.application.dashboards.choosing import ShortlistChooser, answers, kept_apart
from truejoin.application.dashboards.discovery import Survey, survey
from truejoin.domain.dashboards.questions import Question
from truejoin.ports.text_generation import TextGenerator

HERE = Path(__file__).parent
DEFAULT_WORLDS = (
    HERE.parent.parent / "tests" / "dashboards" / "fixtures" / "odoo",
    HERE / "heldout" / "northwind",
    HERE / "heldout" / "dolibarr",
    HERE / "heldout" / "logo",
)

#: What the model is held to. Written on 2026-12-20, before it was run on
#: anything; not to be loosened to pass. Over every world of a run together.
CRITERIA = {
    # Of the links it picks, at least this share right.
    "precision_min": 0.90,
    # Of the right links on the lists, it finds at least this many points more
    # than the ticks do (the name rule): otherwise it adds nothing.
    "recall_over_ticks_min": 0.10,
    # Answers that could not be read.
    "unreadable_max": 0,
}

Link = tuple[str, str, str, str]


@dataclasses.dataclass(frozen=True)
class Asked:
    """One question about links, as an answerer answered it."""

    world: str
    answerer: str
    question: str
    listed: tuple[str, ...]
    picked: tuple[str, ...]
    right_listed: tuple[str, ...]
    read: bool = True
    said: str = ""
    prompt: str = ""

    @property
    def right_picked(self) -> int:
        return len(set(self.picked) & set(self.right_listed))


def _truth(world: World, found: Survey) -> set[Link]:
    """The right links: the world's declared foreign keys and its answer sheet's joins."""
    declared = {
        (table, reference.column, reference.table, reference.to_column)
        for table, profile in found.profiles.items()
        for reference in profile.references
        if reference.declared
    }
    return declared | _links_of(world.profile)


def _right(question: Question, subject: str, truth: set[Link]) -> list[int]:
    return [
        index
        for index, choice in enumerate(question.choices)
        if choice.link is not None and (choice.of or subject, *choice.link) in truth
    ]


def answerer(
    name: str, world: World, truth: set[Link], log: list[Asked], chooser: ShortlistChooser | None
) -> LinksAnswer | None:
    """How ``name`` answers the questions about links, writing each answer to ``log``."""
    if name == "person":
        return None

    async def answer(question: Question, found: Survey, subject: str) -> list[int] | None:
        if not answers(question):
            return None
        right = _right(question, subject, truth)
        if name == "ticks":
            picked, read, said, prompt = tuple(question.assumed), True, "", ""
        else:
            assert chooser is not None
            made = await chooser.choose(question, found.profiles, subject)
            picked, read, said, prompt = made.picked, made.read, made.said, made.prompt
        picked = kept_apart(picked, question)
        labels = [choice.label for choice in question.choices]
        log.append(
            Asked(
                world=world.name,
                answerer=name,
                question=question.ask,
                listed=tuple(labels),
                picked=tuple(labels[i] for i in picked),
                right_listed=tuple(labels[i] for i in right),
                read=read,
                said=said,
                prompt=prompt,
            )
        )
        return list(picked)

    return answer


async def run_world(
    world: World, name: str, chooser: ShortlistChooser | None, log: list[Asked]
) -> Score:
    """``world`` with its links answered by ``name``; its declared keys hidden."""
    gateway = WorldGateway(world)
    seeing = SqlTableProfiler(gateway, ENGINE_OF[world.dialect], quote=gateway.quote)
    truth = _truth(world, await survey(seeing))
    profiler = KeysHidden(SqlTableProfiler(gateway, ENGINE_OF[world.dialect], quote=gateway.quote))
    score, _ = await discover_and_score(
        world.name,
        builtin_patterns()["transactions"],
        world.profile,
        profiler,
        gateway,
        links_by=answerer(name, world, truth, log, chooser),
    )
    return score


def summary(log: Sequence[Asked], answerer_name: str) -> dict[str, Any]:
    """Precision and recall of one answerer's picks over every world."""
    mine = [a for a in log if a.answerer == answerer_name]
    picked = sum(len(a.picked) for a in mine)
    right_picked = sum(a.right_picked for a in mine)
    right_listed = sum(len(a.right_listed) for a in mine)
    return {
        "questions": len(mine),
        "picked": picked,
        "right_picked": right_picked,
        "right_listed": right_listed,
        "precision": right_picked / picked if picked else 1.0,
        "recall": right_picked / right_listed if right_listed else 1.0,
        "unreadable": sum(1 for a in mine if not a.read),
    }


def judged(log: Sequence[Asked], scores: dict[str, list[Score]]) -> list[str]:
    """What the model did not meet, of ``CRITERIA`` and the bench's own thresholds."""
    model, ticks = summary(log, "model"), summary(log, "ticks")
    failed: list[str] = []
    if model["precision"] < CRITERIA["precision_min"]:
        failed.append(
            f"model precision {model['precision']:.0%} (at least {CRITERIA['precision_min']:.0%})"
        )
    gain = model["recall"] - ticks["recall"]
    if gain < CRITERIA["recall_over_ticks_min"]:
        failed.append(
            f"model recall {model['recall']:.0%} against the ticks' {ticks['recall']:.0%}: "
            f"{gain:+.0%} (at least {CRITERIA['recall_over_ticks_min']:+.0%})"
        )
    if model["unreadable"] > CRITERIA["unreadable_max"]:
        failed.append(f"{model['unreadable']} model answers could not be read")
    failed += [f"bench: {line}" for line in verdict(scores["model"])]
    return failed


def table(log: Sequence[Asked], scores: dict[str, list[Score]]) -> str:
    """The comparison, one row per answerer and world, then the totals."""
    rows = [
        "answerer  world        links right/picked  found/right listed  "
        "date+measures  breakdowns  unflagged  questions"
    ]
    for name, mine in scores.items():
        for one in mine:
            asked = [a for a in log if a.answerer == name and a.world == one.schema]
            links = (
                f"{sum(a.right_picked for a in asked)}/{sum(len(a.picked) for a in asked)}"
                if asked
                else "-"
            )
            found = (
                f"{sum(a.right_picked for a in asked)}/{sum(len(a.right_listed) for a in asked)}"
                if asked
                else "-"
            )
            rows.append(
                f"{name:<9} {one.schema:<12} {links:<19} {found:<19} "
                f"{one.roles_right}/{one.roles_expected:<12} "
                f"{one.breakdowns_offered}/{one.breakdowns_expected:<9} "
                f"{','.join(sorted(one.wrong_but_sure)) or '-':<10} {one.questions}"
            )
    for name in ("ticks", "model"):
        total = summary(log, name)
        rows.append(
            f"{name}: precision {total['precision']:.0%} ({total['right_picked']}/{total['picked']}), "
            f"recall {total['recall']:.0%} ({total['right_picked']}/{total['right_listed']}), "
            f"unreadable {total['unreadable']}"
        )
    return "\n".join(rows)


async def measure(
    worlds: Sequence[World], chooser: ShortlistChooser
) -> tuple[list[Asked], dict[str, list[Score]]]:
    """Every world with each of the three answerers."""
    log: list[Asked] = []
    scores: dict[str, list[Score]] = {"person": [], "ticks": [], "model": []}
    for world in worlds:
        for name in scores:
            scores[name].append(await run_world(world, name, chooser, log))
    return log, scores


def _commit() -> str:
    try:
        return subprocess.run(  # noqa: S603
            ["git", "rev-parse", "HEAD"],  # noqa: S607
            cwd=HERE,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return ""


class Replayed:
    """A model whose answers were written down beforehand, prompt by prompt.

    For a model this machine cannot reach: run once, hand the prompts it could
    not answer (``FILE.pending.json``) to the model by other means, put its
    answers in ``FILE`` and run again, until nothing is pending. A prompt with
    no answer is answered with nothing, which the measurement counts as
    unreadable, so a run with prompts pending is not a result.
    """

    def __init__(self, path: Path) -> None:
        self.path = path
        self.pending_path = path.with_suffix(".pending.json")
        self.answers: dict[str, str] = (
            json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        )
        self.pending: dict[str, dict[str, str]] = {}

    @staticmethod
    def key(system_prompt: str | None, prompt: str) -> str:
        return hashlib.sha256(f"{system_prompt}\n\n{prompt}".encode()).hexdigest()[:16]

    async def generate(
        self,
        prompt: str,
        system_prompt: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        response_format: str | None = None,
    ) -> str:
        key = self.key(system_prompt, prompt)
        if key in self.answers:
            return self.answers[key]
        self.pending[key] = {"system": system_prompt or "", "prompt": prompt}
        return ""

    async def generate_json(self, prompt: str, system_prompt: str | None = None) -> str:
        return await self.generate(prompt, system_prompt, response_format="json")

    async def close(self) -> None:
        self.pending_path.write_text(
            json.dumps(self.pending, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
        )


def model_from(args: argparse.Namespace) -> TextGenerator:
    """The model to ask, built as Truejoin builds its own."""
    from truejoin.adapters.outbound.llm.providers import LLMClient, create_llm_provider

    provider = create_llm_provider(
        provider=args.provider,
        # A local OpenAI-compatible server takes any key; the client wants one.
        api_key=args.api_key or os.environ.get("TRUEJOIN_MODEL_API_KEY", "") or "local",
        model=args.model,
        base_url=args.base_url,
    )
    return LLMClient(provider, temperature=args.temperature)


async def main(argv: Sequence[str] | None = None, model: TextGenerator | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--model", default=None, help="the model's name on the server")
    parser.add_argument(
        "--replay", type=Path, help="answers written down beforehand (see Replayed)"
    )
    parser.add_argument("--base-url", default="", help="e.g. http://HOST:8000/v1 (vLLM, LM Studio)")
    parser.add_argument(
        "--provider", default="openai", help="openai (any compatible server), ollama"
    )
    parser.add_argument(
        "--api-key", default="", help="or TRUEJOIN_MODEL_API_KEY; none for a local server"
    )
    parser.add_argument("--temperature", type=float, default=0.0)
    parser.add_argument("--worlds", type=Path, nargs="*", default=[], help="folders of worlds")
    parser.add_argument(
        "--only", action="store_true", help="run only the worlds given with --worlds"
    )
    parser.add_argument("--repeat", type=int, default=1, help="run the model this many times")
    parser.add_argument("--out", type=Path, default=Path("model_result.json"))
    args = parser.parse_args(argv)

    folders = list(args.worlds) if args.only else [*DEFAULT_WORLDS, *args.worlds]
    if not folders:
        parser.error("no worlds: give --worlds, or leave out --only")
    worlds = [load_world_from(folder) for folder in folders]
    if model is None and args.replay is not None:
        model = Replayed(args.replay)
    if model is None and not args.model:
        parser.error("give --model (and --base-url), or --replay")
    chooser = ShortlistChooser(model or model_from(args), temperature=args.temperature)

    runs: list[dict[str, Any]] = []
    for run in range(max(args.repeat, 1)):
        log, scores = await measure(worlds, chooser)
        failed = judged(log, scores)
        print(f"-- run {run + 1} of {args.repeat}")
        print(table(log, scores))
        for line in failed or ["every criterion is met"]:
            print(line)
        runs.append(
            {
                "scores": {
                    name: [
                        {
                            **dataclasses.asdict(s),
                            "wrong": sorted(s.wrong),
                            "wrong_but_sure": sorted(s.wrong_but_sure),
                        }
                        for s in mine
                    ]
                    for name, mine in scores.items()
                },
                "summary": {name: summary(log, name) for name in ("ticks", "model")},
                "asked": [dataclasses.asdict(a) for a in log],
                "not_met": failed,
            }
        )
    args.out.write_text(
        json.dumps(
            {
                "run_on": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
                "commit": _commit(),
                "model": args.model,
                "provider": args.provider,
                # The repository is public: a host's name, never its address or this machine's paths.
                "base_url": server_label(args.base_url) if args.base_url else "",
                "temperature": args.temperature,
                "worlds": [folder.name for folder in folders],
                "criteria": CRITERIA,
                "runs": runs,
            },
            indent=2,
            ensure_ascii=False,
            default=str,
        )
        + "\n",
        encoding="utf-8",
    )
    if isinstance(model, Replayed):
        await model.close()
        if model.pending:
            print(
                f"{len(model.pending)} prompts have no answer yet: {model.pending_path}. "
                "Not a result until none is pending."
            )
            return 2
    print(f"written to {args.out}")
    return 0 if all(not run["not_met"] for run in runs) else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
