"""Trial for A1.3: what can a check say of a flow definition, and of a mistaken one?

`hand.yaml` beside this file was worked out by hand and committed before this ran. Each
check here is one aggregate over the source (DuckDB in this trial), written from the
definition; the wrong figures of the planted mistakes come from the product's own compiler
(`SqlglotFlowCompiler`). A trial, not the checker: DuckDB only, values in the text. From
the repository's root:

    .venv/bin/python docs/plans/flows/spike/checks/trial.py
"""

from __future__ import annotations

import asyncio
import importlib.util
import sys
from decimal import Decimal
from pathlib import Path
from typing import Any

import yaml

sys.path.insert(0, str(Path.cwd()))
HERE = Path(__file__).parent


def _load(name: str, path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


measures = _load("trial", HERE.parent / "measures" / "trial.py")  # Builder: counting(), reaching(), visits()
decisions = _load("decisions_trial", HERE.parent / "decisions" / "trial.py")  # World: step(), parts()

from tests.flows.support import BindingDuckDb, ask, load_world  # noqa: E402
from truejoin.adapters.outbound.flows.flow_files import read_flow, write_flow  # noqa: E402
from truejoin.adapters.outbound.sqlglot_flow import SqlglotFlowCompiler  # noqa: E402
from truejoin.domain.flows.flow import Flow  # noqa: E402

HAND = yaml.safe_load((HERE / "hand.yaml").read_text(encoding="utf-8"))
q = measures.q
ORDER = {"pass": 0, "info": 1, "warn": 2, "stop": 3}


def by_share(part: int | Decimal, whole: int | Decimal) -> str:
    """Any: info. A fifth: warn."""
    return "pass" if not part else ("warn" if part * 5 >= whole else "info")


class Checked:
    """One world in DuckDB with one definition, and the checks over it."""

    def __init__(self, world: str, flow: str, change: Any = None, data: str | None = None) -> None:
        self.w = load_world(world)
        self.db = BindingDuckDb(self.w.dialect)
        for statement in self.w.statements:
            self.db._run(statement)
        if data:
            self.db._connection.execute(data)
        written = yaml.safe_load(write_flow(self.w.flows[flow]))
        if change:
            change(written)
        self.flow: Flow = read_flow(yaml.safe_dump(written, sort_keys=False), "trial")
        self.b = measures.Builder(self.flow)
        self.steps = decisions.World.step.__get__(self)  # borrows step(); it needs .flow only
        self.snapshots = all(s.kind == "snapshots" for s in self.flow.stages)

    def run(self, sql: str) -> list[tuple[Any, ...]]:
        return self.db._connection.execute(sql).fetchall()

    def one(self, sql: str) -> Any:
        return self.run(sql)[0][0]

    def figure(self, name: str, stage: str, **moments: str) -> int:
        query = SqlglotFlowCompiler().compile(self.flow).query(name)
        return int(asyncio.run(ask(self.db, query, **moments)).get(stage, 0))

    # -- the checks -----------------------------------------------------------------------
    def has_objects(self) -> tuple[dict[str, int], str]:
        f = self.flow.follows
        objects = self.one(f"SELECT COUNT(*) FROM {self.b.counting(f, 'x')}")
        if not objects:
            return {"objects": 0}, "stop"
        if self.snapshots:
            never = sum(
                not self.one(f"SELECT COUNT(*) FROM {self.b.counting(f, 'x')} WHERE {self.b.expr(s.where)}")
                for s in self.flow.stages
            )
        else:
            entered = {row[0] for row in self.run(f"{self.b.visits()} SELECT DISTINCT stage FROM visits")}
            never = sum(s.id not in entered for s in self.flow.stages)
        return {"objects": objects, "stages_never_entered": never}, ("warn" if never else "pass")

    def stages_cover(self) -> tuple[dict[str, int], str]:
        f, o = self.flow.follows, self.b.followed
        if self.snapshots:
            held = " + ".join(f"CASE WHEN {self.b.expr(s.where)} THEN 1 ELSE 0 END" for s in self.flow.stages)
            none, several = self.run(
                f"SELECT COUNT(*) FILTER (WHERE n = 0), COUNT(*) FILTER (WHERE n > 1) "
                f"FROM (SELECT {held} AS n FROM {self.b.counting(f, 'x')}) AS c"
            )[0]
            return {"in_no_stage": none, "in_several": several}, ("stop" if several else "warn" if none else "pass")
        none = self.one(
            f"{self.b.visits()} SELECT COUNT(*) FROM {self.b.counting(f, 'x')} "
            f"WHERE NOT EXISTS (SELECT 1 FROM visits v WHERE v.id = x.{q(o.key)})"
        )
        return {"in_no_stage": none}, ("warn" if none else "pass")

    def order_holds(self) -> tuple[dict[str, dict[str, int]], str]:
        rows = self.run(
            f"{self.b.visits()} SELECT f.stage, COUNT(*), COUNT(*) FILTER (WHERE NOT EXISTS ("
            f"SELECT 1 FROM kept k WHERE k.id = f.id AND k.step = f.step)) FROM firsts f GROUP BY f.stage"
        )
        out = {stage: {"entries": n, "dropped": d} for stage, n, d in rows if d}
        worst = "pass"
        for found in out.values():
            says = "stop" if found["dropped"] * 2 >= found["entries"] else by_share(found["dropped"], found["entries"])
            worst = max(worst, says, key=ORDER.get)
        return out, worst

    def link_fans(self) -> tuple[dict[str, int], str]:
        out: dict[str, int] = {}
        worst = "pass"
        measured = {m.object for m in self.flow.measures.values()}
        for name, o in self.flow.objects.items():
            for path in o.via:
                at = name
                for link_name in path:
                    sql, nxt = self.steps(link_name, at, {})
                    fan = self.one(f"SELECT MAX(n) FROM (SELECT COUNT(DISTINCT b) AS n FROM ({sql}) AS s GROUP BY a) AS c")
                    link = self.flow.links[link_name]
                    share = link.through.share if link.through is not None else link.share
                    if fan and fan > 1:
                        out[link_name] = fan
                        says = "warn" if name in measured and share is None else "info"
                        worst = max(worst, says, key=ORDER.get)
                    at = nxt
        return out, worst

    def routes_reach(self) -> tuple[dict[str, dict[str, int]], str]:
        out: dict[str, dict[str, int]] = {}
        worst = "pass"
        for name, o in self.flow.objects.items():
            if name == self.flow.follows:
                continue
            key = q(o.key)
            documents = self.one(f"SELECT COUNT(*) FROM {self.b.counting(name, 'x')}")
            reach = " UNION ".join(self.b.reaching(name, f"x.{key} AS doc"))
            leave = " UNION ".join(f"SELECT a AS doc FROM ({self.steps(path[0], name, {})[0]}) AS s" for path in o.via)
            reaching = self.one(f"SELECT COUNT(DISTINCT doc) FROM ({reach}) AS r")
            leaving = self.one(
                f"SELECT COUNT(*) FROM {self.b.counting(name, 'x')} WHERE x.{key} IN (SELECT doc FROM ({leave}) AS l)"
            )
            out[name] = {"documents": documents, "no_route": documents - leaving, "not_counting": leaving - reaching}
            says = "warn" if documents - leaving else "info" if leaving - reaching else "pass"
            worst = max(worst, says, key=ORDER.get)
        return out, worst

    def log_orphans(self) -> tuple[dict[str, list[int]], str]:
        out = {}
        for name, log in self.flow.logs.items():
            o = self.flow.objects[log.of]
            where = " AND ".join(f"({self.b.expr(c.expr)})" for c in log.counts) or "TRUE"
            on = " AND ".join(f"l.{q(c)} = x.{q(k)}" for c, k in log.match.items())
            rows, gone = self.run(
                f"SELECT COUNT(*), COUNT(*) FILTER (WHERE NOT EXISTS (SELECT 1 FROM {q(o.table)} AS x WHERE {on})) "
                f"FROM (SELECT * FROM {q(log.table)} WHERE {where}) AS l"
            )[0]
            out[name] = [gone, rows]
        return out, ("info" if any(gone for gone, _ in out.values()) else "pass")

    def nobodys(self, measure: str, shares: dict[str, str]) -> tuple[list[str], str]:
        m = self.flow.measures[measure]
        o, f = self.flow.objects[m.object], self.b.followed
        world = decisions.World.__new__(decisions.World)
        world.flow, world.b, world.db = self.flow, self.b, self.db
        whole = self.one(f"SELECT SUM(x.{q(m.expr)}) FROM {self.b.counting(m.object, 'x')}")
        given = self.one(
            f"SELECT SUM(p.part * x.{q(m.expr)}) FROM ({world.parts(m.object, shares)}) AS p "
            f"JOIN {q(o.table)} AS x ON x.{q(o.key)} = p.doc"
        )
        _ = f
        left = Decimal(str(whole)) - Decimal(str(given or 0))
        return [decisions.money(left), decisions.money(whole)], by_share(left, Decimal(str(whole)))

    def excluded(self) -> dict[str, list[int]]:
        out = {}
        for name, o in self.flow.objects.items():
            for c in o.counts:
                left, rows = self.run(
                    f"SELECT COUNT(*) FILTER (WHERE ({self.b.expr(c.expr)}) IS NOT TRUE), COUNT(*) FROM {q(o.table)}"
                )[0]
                out[f"{name}: {c.expr}"] = [left, rows]
        return out

    def unclaimed(self) -> dict[str, list[int]]:
        tables: dict[str, list[str]] = {}
        for o in self.flow.objects.values():
            tables.setdefault(o.table, []).append(" AND ".join(f"({self.b.expr(c.expr)})" for c in o.counts) or "TRUE")
        out = {}
        for table, claims in tables.items():
            nobody = " AND ".join(f"(({claim}) IS NOT TRUE)" for claim in claims)
            left, rows = self.run(f"SELECT COUNT(*) FILTER (WHERE {nobody}), COUNT(*) FROM {q(table)}")[0]
            if left:
                out[table] = [left, rows]
        return out

    def undated(self, stage: str) -> tuple[int, int, str]:
        late = next(entry for entry in self.flow.late if entry.stage == stage)
        tries = []
        for i, date in enumerate(late.after):
            union = " UNION ALL ".join(self.b.reaching(date.object, f"CAST(x.{q(date.column)} AS TIMESTAMP) AS v"))
            tries.append(f"SELECT id, MIN(v) AS v, {i} AS turn FROM ({union}) AS u GROUP BY id")
        due = f"(SELECT t.v FROM ({' UNION ALL '.join(tries)}) AS t WHERE t.id = s.id AND t.v IS NOT NULL ORDER BY t.turn LIMIT 1)"
        entries, none = self.run(
            f"{self.b.visits()} SELECT COUNT(*), COUNT(*) FILTER (WHERE e.due IS NULL) "
            f"FROM (SELECT {due} AS due FROM visits s WHERE s.stage = '{stage}') AS e"
        )[0]
        return none, entries, by_share(none, entries)

    def units(self, measure: str) -> tuple[int, str]:
        m = self.flow.measures[measure]
        n = self.one(f"SELECT COUNT(DISTINCT x.{q(m.unit)}) FROM {self.b.counting(m.object, 'x')}")
        return n, ("stop" if n > 1 else "pass")

    def small_groups(self, at: str, least: int = 5) -> int:
        return self.one(
            f"{self.b.visits()} SELECT COUNT(*) FROM (SELECT stage, COUNT(*) AS n FROM visits "
            f"WHERE entered < '{at}' AND (left_at IS NULL OR left_at >= '{at}') GROUP BY stage) AS s WHERE n < {least}"
        )

    def clock_shift(self, minutes: int) -> tuple[int, int, str]:
        shifted, entries = self.run(
            f"{self.b.visits()} SELECT COUNT(*) FILTER (WHERE CAST(entered AS DATE) <> "
            f"CAST(entered + INTERVAL ({minutes}) MINUTE AS DATE)), COUNT(*) FROM visits"
        )[0]
        return shifted, entries, by_share(shifted, entries)


class Report:
    def __init__(self) -> None:
        self.met = self.missed = 0
        self.said: list[str] = []

    def check(self, what: str, got: Any, want: Any) -> None:
        ok = got == want
        self.met += ok
        self.missed += not ok
        print(f"  {'as by hand ' if ok else 'NOT MET    '} {what}: {got}" + ("" if ok else f"   (by hand: {want})"))

    def says(self, what: str, got: str, at_least: str) -> None:
        ok = ORDER[got] >= ORDER[at_least]
        self.met += ok
        self.missed += not ok
        print(f"  {'says ' + got:<12}{'' if ok else 'NOT MET '} {what}" + ("" if ok else f"   (must say {at_least})"))

    def quiet(self, what: str, got: str) -> None:
        self.said.append(got)
        ok = ORDER[got] <= ORDER["info"]
        self.met += ok
        self.missed += not ok
        print(f"  {'says ' + got:<12}{'' if ok else 'NOT MET '} {what}")


SHARES = {"invoice_of_order": "amount", "order_of_quotation": "amount", "payment_of_invoice": "allocated_amount"}


def as_they_are(r: Report) -> None:
    print("The definitions as they are")
    for world, flow in (("tedarik", "supply-chain"), ("tedarik", "work-orders"), ("musteri", "lead-to-payment")):
        c, hand = Checked(world, flow), HAND[flow]
        print(f" {flow}")
        for name in ("has_objects", "stages_cover"):
            got, says = getattr(c, name)()
            r.check(name, got, hand[name])
            r.quiet(name, says)
        if c.snapshots:
            continue
        for name in ("order_holds", "link_fans", "routes_reach"):
            got, says = getattr(c, name)()
            r.check(name, got, hand[name])
            r.quiet(name, says)
        if "log_orphans" in hand:
            got, says = c.log_orphans()
            r.check("log_orphans", got, hand["log_orphans"])
            r.quiet("log_orphans", says)
        if "nobodys" in hand:
            got, says = c.nobodys("billed", SHARES)
            r.check("nobodys billed", got, hand["nobodys"]["billed"])
            r.quiet("nobodys", says)
        got = c.excluded()
        r.check("excluded", {k: got[k] for k in hand["excluded"]}, hand["excluded"])
        r.check("unclaimed", c.unclaimed(), hand.get("unclaimed", {}))
        for stage, want in hand["undated"].items():
            if stage in {entry.stage for entry in c.flow.late}:
                none, _, says = c.undated(stage)
                r.check(f"undated {stage}", none, want)
                r.quiet("undated", says)
        n, says = c.units("amount")
        r.check("units amount", n, hand["units"]["amount"])
        r.quiet("units", says)
        r.check("small_groups", c.small_groups(c.w.expected["moments"]["as_of"]), hand["small_groups"])
        shifted, entries, says = c.clock_shift(hand["clock_shift"]["offset_minutes"])
        r.check("clock_shift shifted", shifted, hand["clock_shift"]["shifted"])
        if "entries" in hand["clock_shift"]:
            r.check("clock_shift entries", entries, hand["clock_shift"]["entries"])
        r.quiet("clock_shift", says)


def planted(r: Report) -> None:
    print("One mistake planted")
    p = HAND["planted"]

    def june(c: Checked) -> dict[str, str]:
        return c.w.expected["windows"]["june"]

    def drop_route(d: dict[str, Any]) -> None:
        d["objects"]["delivery"]["via"] = [v for v in d["objects"]["delivery"]["via"] if v != ["delivery_of_order"]]
        d["objects"]["return"]["via"] = [v for v in d["objects"]["return"]["via"] if "delivery_of_order" not in v]
        del d["links"]["delivery_of_order"]

    c = Checked("tedarik", "supply-chain", drop_route)
    r.check("no straight route: deliveries of June", c.figure("inflow", "delivered", **june(c)),
            p["no_straight_route"]["figure"]["inflow_june_delivered"])
    got, says = c.routes_reach()
    r.check("  routes_reach delivery", got["delivery"], p["no_straight_route"]["routes_reach"]["delivery"])
    r.says("  routes_reach", says, p["no_straight_route"]["says"])

    c = Checked("musteri", "lead-to-payment", lambda d: d["links"]["invoice_of_order"]["through"].pop("share"))
    got, says = c.link_fans()
    r.check("no share: link_fans", got, p["no_share"]["link_fans"])
    r.says("  link_fans", says, p["no_share"]["says"])

    def swap(d: dict[str, Any]) -> None:
        d["stages"][1], d["stages"][2] = d["stages"][2], d["stages"][1]

    got, says = Checked("tedarik", "supply-chain", swap).order_holds()
    r.check("stages swapped: order_holds", got, p["stages_swapped"]["order_holds"])
    r.says("  order_holds", says, p["stages_swapped"]["says"])

    got, says = Checked("tedarik", "supply-chain", data="UPDATE purchase_order SET date_order = NULL WHERE name = 'P011'").stages_cover()
    r.check("no first date: stages_cover", got, p["no_first_date"]["stages_cover"])
    r.says("  stages_cover", says, p["no_first_date"]["says"])

    def ready_only(d: dict[str, Any]) -> None:
        d["stages"][0]["where"] = "state = 'ready'"

    got, says = Checked("tedarik", "work-orders", ready_only).stages_cover()
    r.check("state not covered: stages_cover", got, p["state_not_covered"]["stages_cover"])
    r.says("  stages_cover", says, p["state_not_covered"]["says"])

    def closed(d: dict[str, Any]) -> None:
        next(s for s in d["stages"] if s["id"] == "lost")["becomes"] = "Closed"

    got, says = Checked("musteri", "lead-to-payment", closed).has_objects()
    r.check("wrong log value: has_objects", got, p["wrong_log_value"]["has_objects"])
    r.says("  has_objects", says, p["wrong_log_value"]["says"])

    def nothing(d: dict[str, Any]) -> None:
        d["objects"]["order"]["counts"] = [{"expr": "state = 'nope'", "evidence": "human"}]

    got, says = Checked("tedarik", "supply-chain", nothing).has_objects()
    r.check("nothing counts: has_objects", got, p["nothing_counts"]["has_objects"])
    r.says("  has_objects", says, p["nothing_counts"]["says"])

    got, says = Checked("musteri", "lead-to-payment", data="UPDATE \"tabSales Order\" SET docstatus = 0 WHERE name = 'SO-02'").nobodys("billed", SHARES)
    r.check("part to nobody: nobodys billed", got, p["part_to_nobody"]["nobodys"]["billed"])
    r.says("  nobodys", says, p["part_to_nobody"]["says"])

    none, entries, says = Checked("musteri", "lead-to-payment", data="UPDATE \"tabSales Invoice\" SET due_date = NULL WHERE name = 'INV-01'").undated("paid")
    r.check("no due date: undated paid", {"paid": none, "of": entries}, p["no_due_date"]["undated"])
    r.says("  undated", says, p["no_due_date"]["says"])

    n, says = Checked("tedarik", "supply-chain", data="UPDATE purchase_order SET currency = 'USD' WHERE name = 'P010'").units("amount")
    r.check("two currencies: units amount", n, p["two_currencies"]["units"]["amount"])
    r.says("  units", says, p["two_currencies"]["says"])


def unseen(r: Report) -> None:
    print("What no arithmetic can say")
    u = HAND["unseen"]
    structural = ("has_objects", "stages_cover", "order_holds", "link_fans", "routes_reach")

    def worst(c: Checked) -> str:
        return max((getattr(c, name)()[1] for name in structural), key=ORDER.get)

    def narrow(d: dict[str, Any]) -> None:
        d["objects"]["order"]["counts"] = [{"expr": "docstatus = 1", "evidence": "human"}]

    c = Checked("musteri", "lead-to-payment", narrow)
    r.check("narrow condition: orders of May", c.figure("inflow", "ordered", **c.w.expected["windows"]["may"]),
            u["narrow_condition"]["figure"]["inflow_may_ordered"])
    r.check("  excluded", {k: v for k, v in c.excluded().items() if k.startswith("order:")}, u["narrow_condition"]["excluded"])
    got, says = c.has_objects()
    r.check("  has_objects (found by the first run)", got, u["narrow_condition"]["found"]["has_objects"])
    r.says("  has_objects", says, u["narrow_condition"]["found"]["says"])
    print(f"  the checks that add things up say: {worst(c)}")

    def no_return(d: dict[str, Any]) -> None:
        del d["objects"]["return"]
        del d["links"]["return_of_delivery"]
        d["stages"] = [s for s in d["stages"] if s["id"] != "returned"]

    c = Checked("tedarik", "supply-chain", no_return)
    r.check("missing stage: delivered at the reading moment", c.figure("stock", "delivered", at=c.w.expected["moments"]["as_of"]),
            u["missing_stage"]["figure"]["stock_as_of_delivered"])
    r.check("  unclaimed", c.unclaimed(), u["missing_stage"]["unclaimed"])
    print(f"  the checks that add things up say: {worst(c)}")

    def every_order(d: dict[str, Any]) -> None:
        d["objects"]["order"].pop("counts")

    c = Checked("tedarik", "supply-chain", every_order)
    r.check("missing condition (cancelled_after_shipping): deliveries of June",
            c.figure("inflow", "delivered", **c.w.expected["windows"]["june"]),
            u["missing_condition"]["cancelled_after_shipping"]["figure"]["inflow_june_delivered"])
    r.check("  excluded has nothing of the order to show", [k for k in c.excluded() if k.startswith("order:")], [])
    r.check("  unclaimed has nothing of the order to show", "purchase_order" in c.unclaimed(), False)
    print(f"  the checks that add things up say: {worst(c)}")

    def every_payment(d: dict[str, Any]) -> None:
        d["objects"]["payment"].pop("counts")

    c = Checked("musteri", "lead-to-payment", every_payment)
    r.check("missing condition (draft_payment): payments of June", c.figure("inflow", "paid", **c.w.expected["windows"]["june"]),
            u["missing_condition"]["draft_payment"]["figure"]["inflow_june_paid"])
    r.check("  excluded has nothing of the payment to show", [k for k in c.excluded() if k.startswith("payment:")], [])
    print(f"  the checks that add things up say: {worst(c)}")


def main() -> int:
    r = Report()
    as_they_are(r)
    planted(r)
    unseen(r)
    print(f"{r.met} as worked out by hand or as required, {r.missed} not met")
    return 1 if r.missed else 0


if __name__ == "__main__":
    sys.exit(main())
