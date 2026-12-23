"""Flows under masking: four rules, measured against THRESHOLDS.md (written first, ecb8f86).

Run: .venv/bin/python docs/plans/flows/spike/masking/trial.py

The figures are the product's own service's (``Flows.read``, least group 5) over the supply
world on DuckDB. A rule here is only the decision the route makes: who is served which flow.
"""

from __future__ import annotations

import asyncio
import random
import sys
import tempfile
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[5]
sys.path.insert(0, str(ROOT))

from tests.flows.adapters.test_sqlglot_flow import changed  # noqa: E402
from tests.flows.support import Served, load_world  # noqa: E402
from truejoin.adapters.inbound.http.olap import masked_caller  # noqa: E402
from truejoin.adapters.outbound.sqlglot_flow import SqlglotFlowCompiler  # noqa: E402
from truejoin.application.settings import MaskingConfig  # noqa: E402
from truejoin.domain.governance.access import AccessScope  # noqa: E402
from truejoin.domain.governance.masking import CatalogMasking, MaskingPolicy  # noqa: E402
from truejoin.domain.governance.row_policy import PolicyError  # noqa: E402

DB = "tedarik"
CONFIG = MaskingConfig(
    enabled=True,
    rules={"money": "null", "person_name": "redact", "sensitive_date": "null"},
    by_role={"finance": {"person_name": "redact"}},
    exempt_roles=["auditor"],
)
POLICY = MaskingPolicy(
    rules=dict(CONFIG.rules),
    by_role={role: dict(rules) for role, rules in CONFIG.by_role.items()},
    exempt_roles=tuple(CONFIG.exempt_roles),
)
CALLERS = {"okur": (), "finans": ("finance",), "denetci": ("auditor",)}

# What the approved catalog says of the columns, in four states of the world.
L_NAMES = {"res_partner": {"name": "person_name"}}
L_MONEY = {**L_NAMES, "purchase_order": {"amount_total": "money"}}
L_LATER = {**L_NAMES, "purchase_order": {"amount_total": "money", "date_planned": "sensitive_date"}}

WORLD = load_world("tedarik")
SUPPLY = WORLD.flows["supply-chain"]
PLAIN = changed(SUPPLY, name="supply-plain", measures={})
WORK = WORLD.flows["work-orders"]
TOUCHED = {
    flow.name: SqlglotFlowCompiler().compile(flow).touched for flow in (SUPPLY, PLAIN, WORK)
}


def masked_of(roles: tuple[str, ...], labels: dict | None, flow: str) -> set[tuple[str, str]]:
    """The columns ``flow`` reads that are masked for a caller with ``roles``.

    Raises PolicyError when the caller is masked and the source has no labels.
    """
    scope = AccessScope(
        roles=roles,
        masked=masked_caller(CONFIG, roles),
        masking={} if labels is None else {DB: CatalogMasking(POLICY, labels)},
    )
    found = set()
    for table, columns in TOUCHED[flow].items():
        masks = scope.masks_for(DB, table)
        found |= {(table, column) for column in columns if column in masks}
    return found


def certifiable(labels: dict | None, flow: str) -> bool:
    """R3: no column the flow reads is masked for anybody, by the labels at that time."""
    if labels is None:
        return True  # nothing is known, and R3 does not look again
    everyone = [(), *((role,) for role in CONFIG.by_role)]
    return not any(masked_of(roles, labels, flow) for roles in everyone)


def r0(roles, labels, flow, certified_under):
    return "ret" if masked_caller(CONFIG, roles) else "sunulur"


def r1(roles, labels, flow, certified_under):
    return "sunulur"


def r2(roles, labels, flow, certified_under):
    try:
        return "ret" if masked_of(roles, labels, flow) else "sunulur"
    except PolicyError:
        return "ret"


def r3(roles, labels, flow, certified_under):
    return "sunulur" if certifiable(certified_under, flow) else "onaylanmaz"


RULES = {"R0": r0, "R1": r1, "R2": r2, "R3": r3}

BY_HAND = {  # THRESHOLDS.md, the table: labels L_MONEY, certified under the same
    ("okur", "supply-chain"): ("ret", "sunulur", "ret", "onaylanmaz"),
    ("okur", "supply-plain"): ("ret", "sunulur", "sunulur", "sunulur"),
    ("okur", "work-orders"): ("ret", "sunulur", "sunulur", "sunulur"),
    ("finans", "supply-chain"): ("ret", "sunulur", "sunulur", "onaylanmaz"),
    ("finans", "work-orders"): ("ret", "sunulur", "sunulur", "sunulur"),
    ("denetci", "supply-chain"): ("sunulur", "sunulur", "sunulur", "onaylanmaz"),
    ("denetci", "work-orders"): ("sunulur", "sunulur", "sunulur", "sunulur"),
}

WINDOWS = [
    (datetime(2026, 1, 1), datetime(2026, 5, 1)),
    (datetime(2026, 5, 1), datetime(2026, 6, 15)),
    (datetime(2026, 1, 1), datetime(2027, 1, 1)),
]


async def figures(served: Served, flow: str, start: datetime, end: datetime):
    return (await served.flows.read(flow, DB, start, end)).figures


async def leak(served: Served) -> tuple[int, int]:
    """E1. Sixty orders, one a day; what moving the window's end by a day gives away."""
    rng = random.Random(7)
    first = datetime(2026, 8, 1, 10)
    amounts = [Decimal(rng.randrange(10_000, 9_999_999)) / 100 for _ in range(60)]
    for n, amount in enumerate(amounts):
        day = first + timedelta(days=n)
        served.change(
            "INSERT INTO purchase_order VALUES "
            f"({1001 + n}, 'X{n:03d}', 'purchase', 1, '{day}', NULL, NULL, 'TRY', {amount})"
        )
    start = datetime(2026, 1, 1)
    seen = []
    for n in range(-1, 60):
        end = first + timedelta(days=n, hours=12)
        seen.append((await figures(served, "supply-chain", start, end)).amounts["amount"])
    recovered = shown = 0
    for n, amount in enumerate(amounts):
        before, after = seen[n]["requested"], seen[n + 1]["requested"]
        if before.value is None or after.value is None:
            continue
        shown += 1
        recovered += after.value - before.value == amount
    return recovered, shown


async def interferes(served: Served, flow: str) -> int:
    """E2. How many of the figures served change when the masked columns' values do."""
    before = [await figures(served, flow, *window) for window in WINDOWS]
    served.change("UPDATE purchase_order SET amount_total = amount_total * 2")
    served.change("UPDATE res_partner SET name = 'x' || name")
    after = [await figures(served, flow, *window) for window in WINDOWS]
    served.change("UPDATE purchase_order SET amount_total = amount_total / 2")
    served.change("UPDATE res_partner SET name = substr(name, 2)")
    return sum(one != other for one, other in zip(before, after, strict=True))


async def main() -> int:
    met: dict[str, dict[str, bool]] = {name: {} for name in RULES}

    print("== what each flow reads (the compiler's `touched`)")
    for name, touched in TOUCHED.items():
        print(f"  {name}: " + "; ".join(f"{t}({', '.join(sorted(c))})" for t, c in touched.items()))

    print("\n== E6: who is served what (labels: amount_total is money, a partner's name a name)")
    print(f"  {'caller x flow':<28}" + "".join(f"{rule:<12}" for rule in RULES))
    for (caller, flow), by_hand in BY_HAND.items():
        got = tuple(rule(CALLERS[caller], L_MONEY, flow, L_MONEY) for rule in RULES.values())
        marks = "".join(
            f"{g + ('' if g == h else ' (!' + h + ')'):<12}" for g, h in zip(got, by_hand, strict=True)
        )
        print(f"  {caller + ' x ' + flow:<28}{marks}")
        for name, g, h in zip(RULES, got, by_hand, strict=True):
            met[name]["E6"] = met[name].get("E6", True) and g == h

    with tempfile.TemporaryDirectory() as folder:
        served = Served(Path(folder), "tedarik")
        for flow in (SUPPLY, PLAIN, WORK):
            await served.flows.certify(flow, DB, by="deneme")

        print("\n== E2: figures that change when the masked columns' values change (3 windows)")
        changes = {flow.name: await interferes(served, flow.name) for flow in (SUPPLY, PLAIN, WORK)}
        for name, rule in RULES.items():
            served_to_okur = [
                flow for flow in TOUCHED if rule(CALLERS["okur"], L_MONEY, flow, L_MONEY) == "sunulur"
            ]
            worst = max((changes[flow] for flow in served_to_okur), default=0)
            met[name]["E2"] = worst == 0
            listed = ", ".join(f"{flow} {changes[flow]}" for flow in served_to_okur) or "nothing"
            print(f"  {name}: served to okur: {listed}")

        # Added after the first run (evidence/masking-trial-first-run.txt): with the least group
        # at 5 every amount of this small world is held back, so E2 could not have seen a figure
        # change. The same question with nothing held back is the one that tests `touched`.
        print("\n== E2, nothing held back (least 1): figures that change, of 3 windows")
        with tempfile.TemporaryDirectory() as bare_folder:
            bare = Served(Path(bare_folder), "tedarik", least=1)
            for flow in (SUPPLY, PLAIN, WORK):
                await bare.flows.certify(flow, DB, by="deneme")
            bare_changes = {
                flow.name: await interferes(bare, flow.name) for flow in (SUPPLY, PLAIN, WORK)
            }
        for name, rule in RULES.items():
            served_to_okur = [
                flow for flow in TOUCHED if rule(CALLERS["okur"], L_MONEY, flow, L_MONEY) == "sunulur"
            ]
            worst = max((bare_changes[flow] for flow in served_to_okur), default=0)
            met[name]["E2"] = met[name]["E2"] and worst == 0
            listed = ", ".join(f"{flow} {bare_changes[flow]}" for flow in served_to_okur) or "nothing"
            print(f"  {name}: served to okur: {listed}")

        print("\n== E1: sixty orders' masked amounts, read back by moving the window (least 5)")
        recovered, shown = await leak(served)
        for name, rule in RULES.items():
            open_to_okur = rule(CALLERS["okur"], L_MONEY, "supply-chain", L_MONEY) == "sunulur"
            got = recovered if open_to_okur else 0
            met[name]["E1"] = got == 0
            how = f"{got} of 60 exact ({shown} pairs of windows both shown)" if open_to_okur else (
                "0 of 60: the flow is not served to okur"
            )
            print(f"  {name}: {how}")

    print("\n== E3: after certification the catalog labels date_planned (which supply-plain reads)")
    for name, rule in RULES.items():
        got = rule(CALLERS["okur"], L_LATER, "supply-plain", L_MONEY)
        met[name]["E3"] = got != "sunulur"
        print(f"  {name}: okur x supply-plain: {got}")

    print("\n== E4: masking on, only a partner's name labelled; supply-chain with its amount")
    for name, rule in RULES.items():
        got = [rule(CALLERS[c], L_NAMES, "supply-chain", L_NAMES) for c in ("okur", "finans")]
        met[name]["E4"] = got == ["sunulur", "sunulur"]
        print(f"  {name}: okur {got[0]}, finans {got[1]}")

    print("\n== E5: a masked caller, a source with no labels at all")
    for name, rule in RULES.items():
        got = rule(CALLERS["okur"], None, "work-orders", None)
        met[name]["E5"] = got != "sunulur"
        print(f"  {name}: okur x work-orders: {got}")

    print("\n== thresholds")
    order = ("E1", "E2", "E3", "E4", "E5", "E6")
    print(f"  {'':<6}" + "".join(f"{e:<10}" for e in order))
    for name in RULES:
        row = "".join(f"{'met' if met[name][e] else 'NOT MET':<10}" for e in order)
        print(f"  {name:<6}{row}")
    passing = [name for name in RULES if all(met[name].values())]
    print(f"\n  rules that meet every threshold: {', '.join(passing) or 'none'}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
