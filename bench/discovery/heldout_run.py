"""Phase 4: discovery, frozen, on the three worlds it was not developed against.

    uv run python -m bench.discovery.heldout_run

Run once. It refuses when its result file exists, and when discovery's code
differs from the commit it would record. Whatever comes out is written down
as it came: a world discovery cannot draft is a result, not a reason to try
again.
"""

from __future__ import annotations

import asyncio
import dataclasses
import datetime as dt
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

from bench.discovery.run import discover_and_score
from bench.discovery.score import Score, Thresholds, report, verdict
from bench.discovery.worlds import ENGINE_OF, WorldGateway, load_world_from
from truejoin.adapters.outbound.dashboards.pattern_files import builtin_patterns
from truejoin.adapters.outbound.db.profiler import SqlTableProfiler

HERE = Path(__file__).parent
HELDOUT = HERE / "heldout"
RESULT = HERE / "heldout_result.json"
FROZEN = ("truejoin", "bench/discovery")


def _git(*args: str) -> str:
    return subprocess.run(  # noqa: S603
        ["git", *args],  # noqa: S607
        cwd=HERE.parent.parent,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.strip()


async def _one(name: str) -> dict[str, Any]:
    world = load_world_from(HELDOUT / name)
    gateway = WorldGateway(world)
    profiler = SqlTableProfiler(gateway, ENGINE_OF[world.dialect], quote=gateway.quote)
    pattern = builtin_patterns()["transactions"]
    try:
        score, draft = await discover_and_score(name, pattern, world.profile, profiler, gateway)
    except Exception as error:  # a world that cannot be drafted is recorded as that
        return {"schema": name, "failed": f"{type(error).__name__}: {error}"}
    found = dataclasses.asdict(score)
    found["wrong"] = sorted(score.wrong)
    found["wrong_but_sure"] = sorted(score.wrong_but_sure)
    found["fact"] = draft.profile.fact.table
    found["draft_notes"] = list(draft.notes)
    found["asked"] = [question.ask for question in draft.questions]
    found["roles"] = {role: bound.expr for role, bound in draft.profile.roles.items()}
    found["expected_roles"] = {role: bound.expr for role, bound in world.profile.roles.items()}
    found["offered"] = [b.expr for b in draft.breakdowns if b.same_as is None][:12]
    return found


async def main() -> int:
    if RESULT.exists():
        print(f"{RESULT.name} exists: the held-out worlds are run once.")
        return 2
    if _git("status", "--porcelain", "--", *FROZEN):
        print("discovery's code has changes that are not committed: commit, then run.")
        return 2
    results = [await _one(name) for name in ("northwind", "dolibarr", "logo")]
    scores = [
        Score(
            **{
                field.name: (
                    frozenset(r[field.name])
                    if field.name in ("wrong", "wrong_but_sure")
                    else tuple(r[field.name])
                    if isinstance(r[field.name], list)
                    else r[field.name]
                )
                for field in dataclasses.fields(Score)
            }
        )
        for r in results
        if "failed" not in r
    ]
    failed = [
        f"{r['schema']}: could not be drafted ({r['failed']})" for r in results if "failed" in r
    ]
    not_met = failed + verdict(scores)
    RESULT.write_text(
        json.dumps(
            {
                "run_on": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
                "discovery_commit": _git("rev-parse", "HEAD"),
                "thresholds": dataclasses.asdict(Thresholds.written()),
                "worlds": results,
                "not_met": not_met,
            },
            indent=2,
            default=str,
        )
        + "\n",
        encoding="utf-8",
    )
    print(report(scores))
    for line in not_met or ["every threshold is met"]:
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
