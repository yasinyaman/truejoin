"""The planner's check of a history by days and by calendar months, with inputs of its own.

    PYTHONPATH=. uv run --frozen python docs/plans/flows/spike/time/verify_build.py

By the routes, as the tests ask them (DuckDB, both sample worlds, their flows gathered into
places). The month's arithmetic it is held against is the trial's (trial.py, written before the
build); every moment is held against /metrics asked for that moment's own window.
"""

from __future__ import annotations

import asyncio
import tempfile
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).parent if "__file__" in dir() else Path("docs/plans/flows/spike/time")
src = (Path("docs/plans/flows/spike/time/trial.py")).read_text(encoding="utf-8")
src = src[: src.index('if "--timing" in sys.argv:')]
t: dict = {"__name__": "time_trial"}
exec(compile(src, "trial.py", "exec"), t)

from tests.flows.adapters.test_places import PLACES, gathered  # noqa: E402
from tests.flows.support import load_world  # noqa: E402
from tests.flows.test_routes import Site  # noqa: E402

ok = True
FLOWS = {"tedarik": "supply-chain", "musteri": "lead-to-payment"}


def say(what: str, good: bool, more: str = "") -> None:
    global ok
    ok &= good
    print(("ok   " if good else "FAIL ") + what + (" " + more if more else ""))


def iso(moment: datetime) -> str:
    return moment.isoformat(sep=" ")


def main() -> None:
    windows = t["windows"]
    for world, name in FLOWS.items():
        with tempfile.TemporaryDirectory() as tmp:
            site = Site(Path(tmp), world, least=1)
            placed = gathered(load_world(world).flows[name], PLACES[world])
            asyncio.run(site.served.flows.certify(placed, world, by="planner"))
            path = f"/flows/{name}/history"
            cases = {
                "eight months from 2026-07-01": ("2026-07-01 00:00:00", "months", 1, 8),
                "eight months from a 31st, with an hour": ("2026-07-31 21:00:00", "months", 1, 8),
                "four quarters from 2026-06-30": ("2026-06-30 00:00:00", "months", 3, 4),
                "months from a leap day": ("2024-02-29 00:00:00", "months", 1, 3),
                "eight days": ("2026-06-20 00:00:00", "days", 1, 8),
                "53 days": ("2026-07-01 00:00:00", "days", 1, 53),
            }
            for label, (end, unit, every, count) in cases.items():
                for by in ("stage", "place"):
                    answer = site.get(path, to=end, unit=unit, every=str(every), count=str(count), by=by)
                    if answer.status_code != 200:
                        say(f"{world}, {label}, by {by}", False, f"{answer.status_code} {answer.text[:120]}")
                        continue
                    moments = answer.json()["moments"]
                    mine = windows(datetime.fromisoformat(end), count, unit, every)
                    theirs = [(datetime.fromisoformat(m["from"]), datetime.fromisoformat(m["to"])) for m in moments]
                    differ = 0
                    for m in moments:
                        apart = site.get(f"/flows/{name}/metrics", **{"from": m["from"], "to": m["to"]}, by=by).json()
                        differ += sum(m[figure] != apart[figure] for figure in ("counted", "stock", "inflow"))
                    say(
                        f"{world}, {label}, by {by}: the windows are the trial's, and every moment is /metrics of its window",
                        theirs == mine and differ == 0,
                        f"{len(moments)} moments, {differ} figures differ" + ("" if theirs == mine else f"; windows {theirs[:2]} against {mine[:2]}"),
                    )
            plain = site.get(path, to="2026-07-01 00:00:00").json()
            said = site.get(path, to="2026-07-01 00:00:00", unit="days").json()
            say(f"{world}: `unit=days` is to the letter the answer without a unit", plain == said)
            bad = {
                "months, four apart": {"unit": "months", "every": "4"},
                "months, none apart": {"unit": "months", "every": "0"},
                "a unit there is not": {"unit": "weeks"},
                "an empty unit": {"unit": ""},
                "93 days": {"every": "93"},
                "54 moments": {"count": "54", "unit": "months"},
                "a month before the year 1": {"unit": "months", "every": "3", "count": "53", "to": "0005-01-01 00:00:00"},
            }
            got = {label: site.get(path, **{"to": "2026-07-01 00:00:00", **params}).status_code for label, params in bad.items()}
            say(f"{world}: seven askings refused with 422", all(code == 422 for code in got.values()), str({k: v for k, v in got.items() if v != 422}))
            if world == "tedarik":
                today = site.get("/flows/work-orders/history", unit="months")
                say("a flow of today's states has no history by months either (409)", today.status_code == 409, str(today.status_code))
    print("all held" if ok else "NOT ALL HELD")


main()
