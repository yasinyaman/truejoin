"""The planner's check of the built rule: which fall-back the service itself remembers.

In the build's checkout: PYTHONPATH=. uv run --frozen python docs/plans/flows/spike/fallback-kinds/verify_build.py
The trial's four states of the source stand in the one statement's place; what remembers is the
service as built, by its own clock, which this script can move forward. Real PostgreSQL 16.
"""

import asyncio, datetime as dt, importlib.util, sys, tempfile
from dataclasses import fields, replace
from pathlib import Path

HERE = Path("docs/plans/flows/spike")


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


src = (HERE / "fallback-kinds/trial.py").read_text(encoding="utf-8").replace("asyncio.run(main())", "")
k = {"__name__": "kinds"}
exec(compile(src, "trial.py", "exec"), k)
t = k["t"]
from truejoin.application.flows import service as built  # noqa: E402
from truejoin.application.flows.service import FALL_BACK_FOR, Flows, _Asking  # noqa: E402

ok = True


def say(what, good, more=""):
    global ok
    ok &= good
    print(("ok   " if good else "FAIL ") + what + (" " + more if more else ""))


class Stated(Flows):
    """The service as built; only the one statement is swapped for the source's state."""

    def begin(self):
        object.__setattr__(self, "state", None)
        object.__setattr__(self, "seen", [])
        return self

    def set(self, state):
        object.__setattr__(self, "state", state)

    async def _asked(self, flow, by, ask, least, database):
        compiled = ask.compiled
        if self.state is not None:
            compiled = replace(compiled, whole=replace(compiled.whole, query=k["STATES"][self.state]))
        given = {one.name: getattr(ask, one.name) for one in fields(_Asking)}
        side = asyncio.create_task(k["ended_by_the_server"](self.state))
        try:
            return await super()._asked(
                flow, by, t.Watched(**{**given, "compiled": compiled}, told=self.seen.append), least, database
            )
        finally:
            await side


async def checked(folder):
    settings = t.Settings(
        databases=[{"name": "grown", "type": "postgresql", "host": t.PG["host"], "port": t.PG["port"],
                    "database": t.NAME, "username": t.PG["user"], "password": t.PG["password"]}],
        settings={"flows": {"storage_path": folder}},
    )
    made = t.build_container(settings).flows
    try:
        await made.certify(t.FLOW, "grown", by="planner")
    except t.FlowBlockedError as stopped:
        await made.certify(t.FLOW, "grown", by="planner", accepted=frozenset(r.name for r in stopped.blocking))
    ahead = [dt.timedelta(0)]

    def service(patience=t.PATIENCE):
        given = {one.name: getattr(made, one.name) for one in fields(Flows) if one.init}
        return Stated(**{**given, "query_seconds": patience, "clock": lambda: dt.datetime.now() + ahead[0]}).begin()

    figures = set()

    async def read(flows):
        one = await t.read(flows)
        figures.add(one.figures)
        return one

    say("the constant is a second", built.FALL_BACK_WORTH == dt.timedelta(seconds=1), str(getattr(built, "FALL_BACK_WORTH", None)))
    flows = service()
    say("a source that is well: read whole", (await read(flows)).way == "whole")

    flows.set("b")
    three = [await read(flows) for _ in range(3)]
    say("fails at once, lasting: every read tries and falls back", all(r.way == "fell back" for r in three), "; ".join(map(str, three)))
    say("nothing is remembered of it", len(flows.fell_back) == 0, str(len(flows.fell_back)))
    flows.set(None)
    one = await read(flows)
    say("the source well again: the very next read is whole", one.way == "whole", str(one))

    flows.set("d")
    lost = await read(flows)
    flows.set(None)
    one = await read(flows)
    say("a connection lost after 0.3 s: falls back, gives its figures, and the next read is whole", lost.way == "fell back" and one.way == "whole", f"{lost}; {one}")

    flows.set("c")
    three = [await read(flows) for _ in range(3)]
    say("ended by the server after 1.2 s: the first falls back, the next two do not try", [r.way for r in three] == ["fell back", "apart", "apart"], "; ".join(map(str, three)))
    ahead[0] += FALL_BACK_FOR - dt.timedelta(seconds=5)
    one = await read(flows)
    say(f"five seconds short of {FALL_BACK_FOR}: still not tried", one.way == "apart", str(one))
    ahead[0] += dt.timedelta(seconds=10)
    one = await read(flows)
    say("past it: tried again", one.way == "fell back", str(one))
    flows.set(None)
    ahead[0] += FALL_BACK_FOR + dt.timedelta(seconds=1)
    two = [await read(flows) for _ in range(2)]
    say("well again and past the time: whole, and nothing remembered", all(r.way == "whole" for r in two) and len(flows.fell_back) == 0, "; ".join(map(str, two)))

    flows.set("a")
    two = [await read(flows) for _ in range(2)]
    say("never ends: the patience runs out once, the next does not try", [r.way for r in two] == ["fell back", "apart"] and two[0].took > t.PATIENCE > two[1].took, "; ".join(map(str, two)))

    short = service(patience=0.5)
    short.set("a")
    two = [await read(short) for _ in range(2)]
    say("a patience of half a second: its time-out is remembered though under a second", [r.way for r in two] == ["fell back", "apart"], "; ".join(map(str, two)))
    say("the figures are the same in every read", len(figures) == 1, str(len(figures)))


async def main():
    import asyncpg

    owner = await asyncpg.connect(database="flows", **t.PG)
    await owner.execute(f"DROP DATABASE IF EXISTS {t.NAME}")
    await owner.execute(f"CREATE DATABASE {t.NAME}")
    try:
        grown = await asyncpg.connect(database=t.NAME, **t.PG)
        for statement in t.GROWN_ROWS:
            await grown.execute(statement.replace(f"generate_series(1, {t.RECORDS})", f"generate_series(1, {t.SIZE})"))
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
