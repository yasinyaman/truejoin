"""`order_holds` under `backdated: kept`, graded by share (candidate M2): tried, nothing built.

Run from the checkout: ``PYTHONPATH=. uv run --frozen python docs/plans/flows/spike/certify-rules/trial.py``.
THRESHOLDS.md was committed before this ran. M2 is one function of the domain replaced here.
"""

from __future__ import annotations

import asyncio
from decimal import Decimal
from typing import Any

from tests.flows.adapters.test_flow_rules import reading, ruled
from tests.flows.support import load_world, report_on
from truejoin.application.flows import checker as checker_module
from truejoin.domain.flows import checks
from truejoin.domain.flows.checks import SHARES, CheckResult, Shares, blocking

_today = checks.order_holds


def _m2(stage: str, entries: int, dropped: int, kept: bool = False, shares: Shares = SHARES) -> CheckResult:
    if not (kept and dropped):
        return _today(stage, entries, dropped, kept, shares)
    outcome = checks._by_share(Decimal(dropped), Decimal(entries), shares)
    if dropped >= shares.stop * entries:
        outcome = "stop"
    message = (
        f"{dropped} of {entries} entries came after a further stage, and are counted where "
        "their dates put them (rules: backdated: kept)"
    )
    return CheckResult("order_holds", outcome, message, {"entries": entries, "kept": dropped}, stage)


def use(candidate: str) -> None:
    function = _m2 if candidate == "M2" else _today
    checks.order_holds = function  # type: ignore[assignment]
    for module in (checker_module,):
        if hasattr(module, "order_holds"):
            module.order_holds = function  # type: ignore[attr-defined]


async def said(world: Any, flow: Any) -> tuple[list[tuple[str, str, Any]], list[str]]:
    report = await report_on(world, flow, reading(world, world.dialect))
    lines = [(r.subject, str(r.outcome), r.detail) for r in report.results if r.name == "order_holds"]
    return lines, sorted({r.name for r in blocking(report, frozenset())})


def wrong_order(flow: Any) -> Any:
    """The same flow with its first two dated chain stages the other way round."""
    data = flow.model_dump(mode="json", by_alias=True, exclude_none=True)
    dated = [i for i, stage in enumerate(data["stages"]) if stage.get("kind") == "chain"]
    first, last = dated[0], dated[-2]
    data["stages"][first], data["stages"][last] = data["stages"][last], data["stages"][first]
    return type(flow).model_validate(data)


async def main() -> None:
    print("the function alone: (entries, came after a further stage) -> today / M2, under kept")
    for entries, dropped in ((8, 8), (11, 7), (8, 4), (10, 2), (8, 1), (11, 0)):
        print(f"   {dropped:>2} of {entries:<2} -> {_today('s', entries, dropped, True).outcome:<4} / {_m2('s', entries, dropped, True).outcome}")
    marks = {"N1": True, "N2": True, "N4": True}
    for name in ("tedarik", "musteri"):
        try:
            world = load_world(name)
        except Exception as error:  # the world's folder has another name
            print(f"world {name}: not loaded ({type(error).__name__}: {error})"[:160])
            continue
        for label, rules in (("backdated: kept", dict(backdated="kept")),
                             ("kept, entry last", dict(backdated="kept", entry="last"))):
            for flow_name, flow in world.flows.items():
                try:
                    kept_flow = ruled(flow, **rules)
                except Exception as error:
                    print(f"   {name}/{flow_name} [{label}]: no such rules here ({str(error)[:80]})")
                    continue
                for candidate in ("M0", "M2"):
                    use(candidate)
                    lines, stops = await said(world, kept_flow)
                    shown = [f"{subject} {outcome} {detail.get('kept', detail.get('dropped'))}/{detail['entries']}" for subject, outcome, detail in lines if detail.get("kept") or detail.get("dropped")]
                    print(f"   {name}/{flow_name} [{label}] {candidate}: stops {stops}; order_holds {shown or 'nothing backwards'}")
                    if candidate == "M2":
                        marks["N2"] &= "order_holds" not in stops
                        for _, outcome, detail in lines:
                            if detail.get("kept") and detail["kept"] < SHARES.stop * detail["entries"]:
                                marks["N4"] &= outcome in ("info", "warn")
                try:
                    wrong = ruled(wrong_order(flow), **rules)
                except Exception as error:
                    print(f"   {name}/{flow_name}: the wrong order cannot be written ({str(error)[:90]})")
                    continue
                for candidate in ("M0", "M2"):
                    use(candidate)
                    lines, stops = await said(world, wrong)
                    worst = max((d.get("kept", 0) / d["entries"] for _, _, d in lines if d["entries"]), default=0)
                    print(f"   {name}/{flow_name} wrong order [{label}] {candidate}: stops {stops}; most backwards {worst:.0%}")
                    if candidate == "M2" and worst >= float(SHARES.stop):
                        marks["N1"] &= "order_holds" in stops
    use("M0")
    print({k: ("met" if v else "NOT MET") for k, v in marks.items()}, "| N3: read, not run: only the grading function is replaced")


if __name__ == "__main__":
    asyncio.run(main())
