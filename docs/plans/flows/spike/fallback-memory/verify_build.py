"""The planner's check of the built fall-back memory: the trial's source, the product's own remembering.

In the build's checkout: PYTHONPATH=. uv run --frozen python verify_build.py
The trial's wrapper is used with its own remembering OFF, so what remembers is the service as
built (ten minutes by its clock); the clock is one this script moves.
"""

import asyncio, datetime as dt, importlib.util, sys, tempfile
from dataclasses import fields
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "fb_trial", Path("docs/plans/flows/spike/fallback-memory/trial.py")
)
t = importlib.util.module_from_spec(spec)
sys.modules["fb_trial"] = t
spec.loader.exec_module(t)
from truejoin.application.flows.service import FALL_BACK_FOR, Flows  # noqa: E402

ok = True


def say(what, good, more=""):
    global ok
    ok &= good
    print(("ok   " if good else "FAIL ") + what + (" " + more if more else ""))


async def checked(folder):
    settings = t.Settings(
        databases=[
            {
                "name": "grown",
                "type": "postgresql",
                "host": t.PG["host"],
                "port": t.PG["port"],
                "database": t.NAME,
                "username": t.PG["user"],
                "password": t.PG["password"],
            }
        ],
        settings={"flows": {"storage_path": folder}},
    )
    made = t.build_container(settings).flows
    for flow in (t.FLOW, t.OTHER):
        try:
            await made.certify(flow, "grown", by="planner")
        except t.FlowBlockedError as stopped:
            await made.certify(
                flow, "grown", by="planner", accepted=frozenset(r.name for r in stopped.blocking)
            )
    now = [dt.datetime(2026, 12, 24, 10, 0, 0)]

    def service():
        given = {one.name: getattr(made, one.name) for one in fields(Flows) if one.init}
        return t.Trial(**{**given, "query_seconds": t.PATIENCE, "clock": lambda: now[0]}).begin(
            t.Source(), remembers=False
        )

    flows = service()
    well = await t.read(flows)
    say("a source that is well: read whole", well.way == "whole", str(well))
    flows.source.never.add((t.FLOW.name, "stage"))
    a, b, c = [await t.read(flows) for _ in range(3)]
    say(
        "the one statement never ends: the first read falls back and pays the patience",
        a.way == "fell back" and a.took > t.PATIENCE,
        str(a),
    )
    say(
        "the second and third do not try it and do not wait",
        b.way == c.way == "apart" and max(b.took, c.took) < t.PATIENCE,
        f"{b}; {c}",
    )
    say(
        "the figures are the same whichever way",
        len({well.figures, a.figures, b.figures, c.figures}) == 1,
    )
    other, place = await t.read(flows, t.OTHER), await t.read(flows, by="place")
    say(
        "another flow and the other view are read whole meanwhile",
        other.way == "whole" and place.way == "whole",
        f"{other}; {place}",
    )
    now[0] += FALL_BACK_FOR - dt.timedelta(seconds=1)
    d = await t.read(flows)
    say(f"one second short of {FALL_BACK_FOR}: still not tried", d.way == "apart", str(d))
    now[0] += dt.timedelta(seconds=2)
    e = await t.read(flows)
    say("past it: tried again, and falls back again", e.way == "fell back", str(e))
    flows.source.never.clear()
    f = await t.read(flows)
    say(
        "the source well again, within the time: still a statement a figure",
        f.way == "apart",
        str(f),
    )
    now[0] += FALL_BACK_FOR + dt.timedelta(seconds=1)
    g, h = await t.read(flows), await t.read(flows)
    say("past the time: read whole, and the next one too", g.way == h.way == "whole", f"{g}; {h}")
    say("nothing is remembered then", len(flows.fell_back) == 0, str(len(flows.fell_back)))
    flows.source.never.add((t.FLOW.name, "stage"))
    await t.read(flows)
    new = service()
    new.source.never.add((t.FLOW.name, "stage"))
    i = await t.read(new)
    say("a new service remembers nothing: its first read tries", i.way == "fell back", str(i))


async def main():
    import asyncpg

    owner = await asyncpg.connect(database="flows", **t.PG)
    await owner.execute(f"DROP DATABASE IF EXISTS {t.NAME}")
    await owner.execute(f"CREATE DATABASE {t.NAME}")
    try:
        grown = await asyncpg.connect(database=t.NAME, **t.PG)
        for statement in t.GROWN_ROWS:
            await grown.execute(
                statement.replace(
                    f"generate_series(1, {t.RECORDS})", f"generate_series(1, {t.SIZE})"
                )
            )
        for table in ("grown", "grown_log"):
            await grown.execute(f"ANALYZE {table}")
        await grown.close()
        with tempfile.TemporaryDirectory() as folder:
            await checked(folder)
    finally:
        await owner.execute(f"DROP DATABASE IF EXISTS {t.NAME} WITH (FORCE)")
        await owner.close()
    print("all held" if ok else "NOT ALL HELD")


asyncio.run(main())
