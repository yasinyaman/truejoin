"""Where a saved position is kept, tried two ways before either is built.

    PYTHONPATH=. uv run --frozen python docs/plans/flows/spike/redraw/trial.py

R: the certified flow's file is written again with another layout (the store's own ``save``).
S: the certified file is left alone and the saved positions are kept beside it. Thresholds:
THRESHOLDS.md beside this, written first. The package's code is not changed: both ways are
written here, over ``FileFlowStore``. The routes are asked as the tests ask them (DuckDB, the
supply world).
"""

from __future__ import annotations

import asyncio
import difflib
import json
import os
import secrets
import statistics
import tempfile
import time
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml

from tests.flows.adapters.test_places import PLACES, gathered
from tests.flows.support import load_world
from tests.flows.test_routes import Site
from truejoin.adapters.outbound.flows.flow_store import FileFlowStore
from truejoin.domain.dashboards.fingerprint import Fingerprint
from truejoin.domain.flows.flow import Flow
from truejoin.ports.flow_store import StoredFlow

NAME, WORLD = "supply-chain", "tedarik"
PARTS = ("positions", "place_positions")
LIMIT = 64 * 1024
ok: dict[str, bool] = {"R": True, "S": True}


def verdict(way: str, name: str, held: bool, words: str) -> None:
    ok[way] &= held
    print(f"   {way} {name} {'held' if held else 'NOT HELD'}: {words}")


# -- R: the kept file written again ---------------------------------------------------------


def said(stored: StoredFlow, new: dict[str, dict[str, tuple[float, float]]]) -> Flow:
    layout = stored.flow.layout
    merged = {part: {**getattr(layout, part), **new.get(part, {})} for part in PARTS}
    return stored.flow.model_copy(update={"layout": layout.model_copy(update=merged)})


def rewrite(store: FileFlowStore, stored: StoredFlow, new: dict) -> StoredFlow:
    """The second half of R: what was read is written again, drawn otherwise."""
    return store.save(
        said(stored, new), stored.fingerprint, stored.saved_at, stored.rules_from, stored.passed_by
    )


# -- S: beside the kept file ----------------------------------------------------------------


class Beside(FileFlowStore):
    """The store, with the saved positions of a flow in a file of its own beside it."""

    def beside(self, name: str) -> Path:
        return self._path(name).with_suffix(".layout.json")

    def _saved(self, name: str, flow: Flow) -> dict[str, dict[str, tuple[float, float]]]:
        """What the file beside says and can be used; nothing where it cannot be read."""
        try:
            with self.beside(name).open("rb") as file:
                raw = file.read(LIMIT + 1)
            content = json.loads(raw) if len(raw) <= LIMIT else None
        except (OSError, ValueError):
            content = None
        if not isinstance(content, dict):
            return {}
        known = {"positions": {s.id for s in flow.stages}, "place_positions": set(flow.places)}
        found: dict[str, dict[str, tuple[float, float]]] = {}
        for part in PARTS:
            one = content.get(part)
            found[part] = {}
            for name_, at in (one.items() if isinstance(one, dict) else ()):
                good = (
                    name_ in known[part]
                    and isinstance(at, list)
                    and len(at) == 2
                    and all(isinstance(v, int | float) and not isinstance(v, bool) for v in at)
                    and all(abs(v) < 1e9 and v == v for v in at)
                )
                if good:
                    found[part][name_] = (float(at[0]), float(at[1]))
        return found

    def _read(self, path: Path) -> StoredFlow:
        stored = super()._read(path)
        return replace(stored, flow=said(stored, self._saved(stored.name, stored.flow)))

    def certified_file(self, name: str) -> StoredFlow:
        return super()._read(self._path(name))

    def redraw(self, name: str, new: dict) -> None:
        kept = self.certified_file(name)
        merged = {p: {**self._saved(name, kept.flow).get(p, {}), **new.get(p, {})} for p in PARTS}
        temporary = self._folder / f".writing-{secrets.token_hex(8)}.json"
        temporary.write_text(json.dumps(merged), encoding="utf-8")
        os.replace(temporary, self.beside(name))

    def reset(self, name: str) -> None:
        self.beside(name).unlink(missing_ok=True)

    def save(self, flow: Flow, *rest: Any, **more: Any) -> StoredFlow:
        stored = super().save(flow, *rest, **more)
        self.reset(stored.name)  # what is certified now says where everything stands
        return stored

    def remove(self, name: str) -> bool:
        self.reset(name)
        return super().remove(name)


# -- the trial ------------------------------------------------------------------------------


def about(stored: StoredFlow) -> tuple:
    flow = stored.flow
    return (flow.definition, flow.digest, flow.certification, stored.fingerprint, stored.saved_at,
            stored.rules_from, stored.passed_by, stored.name)  # fmt: skip


def site_of(tmp: str, way: str) -> tuple[Site, FileFlowStore, Flow]:
    site = Site(Path(tmp), WORLD, least=1)
    if way == "S":
        beside = Beside(site.served.folder)
        object.__setattr__(site.served.flows, "store", beside)
    placed = gathered(load_world(WORLD).flows[NAME], PLACES[WORLD])
    asyncio.run(site.served.flows.certify(placed, WORLD, by="ayse"))
    return site, site.served.flows.store, placed


def changed(flow: Flow) -> Flow:
    """Another definition of the same name: the flow with a goal."""
    return Flow.model_validate(flow.model_dump(by_alias=True) | {"goal": "delivered", "certification": None})


def look(site: Site) -> dict:
    answer = site.get(f"/flows/{NAME}")
    assert answer.status_code == 200, answer.text
    return answer.json()


def free_below(positions: dict[str, list[float]]) -> float:
    return max(y for _, y in positions.values()) + 120.0


def run(way: str) -> None:
    print(f"\nway {way}")
    with tempfile.TemporaryDirectory() as tmp:
        site, store, placed = site_of(tmp, way)
        kept = site.served.flows.kept_as(NAME)
        path = Path(site.served.folder) / f"{kept.name}.yaml"
        before, bytes_before, look_before = about(kept), path.read_bytes(), look(site)
        metrics_before = site.get(f"/flows/{NAME}/metrics").json()
        drawn = {part: look_before[part] for part in PARTS}
        new = {
            "positions": {"stored": (drawn["positions"]["stored"][0], free_below(drawn["positions"]))},
            "place_positions": {
                "warehouse": (drawn["place_positions"]["warehouse"][0], free_below(drawn["place_positions"]))
            },
        }

        def redraw(what: dict) -> None:
            if way == "R":
                rewrite(store, site.served.flows.kept_as(NAME), what)
            else:
                store.redraw(site.served.flows.kept_as(NAME).name, what)

        redraw(new)
        after, look_after = site.served.flows.kept_as(NAME), look(site)
        shows = (
            tuple(look_after["positions"]["stored"]) == new["positions"]["stored"]
            and tuple(look_after["place_positions"]["warehouse"]) == new["place_positions"]["warehouse"]
        )
        others = all(
            look_after[part][n] == at
            for part in PARTS
            for n, at in drawn[part].items()
            if n not in new[part]
        )
        verdict(
            way, "D1",
            about(after) == before
            and site.get(f"/flows/{NAME}/metrics").json() == metrics_before
            and shows and others
            and {k: v for k, v in look_after.items() if k not in PARTS} == {k: v for k, v in look_before.items() if k not in PARTS},
            f"certification, digest, fingerprint, saved_at, sources and shares as they were: {about(after) == before}; "
            f"/metrics to the letter; the look shows the two new positions: {shows}, the others where they were: {others}",
        )  # fmt: skip

        bytes_after = path.read_bytes()
        if bytes_after == bytes_before:
            verdict(way, "D2", way == "S", "the certified file is what it was, byte for byte")
        else:
            was, now = yaml.safe_load(bytes_before), yaml.safe_load(bytes_after)
            layout_was, layout_now = was["flow"].pop("layout"), now["flow"].pop("layout")
            lines = [d for d in difflib.unified_diff(bytes_before.decode().splitlines(), bytes_after.decode().splitlines(), n=0, lineterm="") if d[:1] in "+-" and d[:3] not in ("+++", "---")]
            verdict(
                way, "D2",
                way == "R" and was == now and layout_was != layout_now,
                f"the certified file was written again; {len(lines)} lines differ, everything outside `layout` is the same: {was == now}",
            )  # fmt: skip

        # D4: taken back
        if way == "S":
            store.reset(after.name)
        else:
            emptied = after.flow.model_copy(update={"layout": after.flow.layout.model_copy(update={p: {} for p in PARTS})})
            store.save(emptied, after.fingerprint, after.saved_at, after.rules_from, after.passed_by)
        back = look(site)
        moved = [f"{part}.{n}" for part in PARTS for n, at in drawn[part].items() if back[part][n] != at]
        verdict(way, "D4", not moved, "taken back, the look is as certified" if not moved else f"taken back, {len(moved)} stand elsewhere than as certified: {', '.join(moved)}")

        # D6: a record that is no record (S only)
        if way == "S":
            beside = store.beside(after.name)
            wrong = []
            for label, text in (
                ("not JSON", "{{{"),
                ("a list", "[1, 2]"),
                ("a position that is no number", json.dumps({"positions": {"stored": ["a", 1]}})),
                ("NaN", '{"positions": {"stored": [NaN, 0]}}'),
                ("a name the flow has not", json.dumps({"positions": {"nowhere": [0, 0]}})),
                ("past 64 kB", json.dumps({"positions": {"stored": [0, 0]}, "x": "y" * 70_000})),
            ):
                beside.write_text(text, encoding="utf-8")
                answer = site.get(f"/flows/{NAME}")
                good = (
                    answer.status_code == 200
                    and answer.json()["positions"] == drawn["positions"]
                    and not store.altered()
                    and site.get(f"/flows/{NAME}/metrics").status_code == 200
                )
                if not good:
                    wrong.append(label)
            beside.write_text(json.dumps({"positions": {"stored": [0, 480], "nowhere": [1, 1]}}), encoding="utf-8")
            partly = look(site)["positions"]
            good = partly["stored"] == [0, 480] and "nowhere" not in partly
            store.reset(after.name)
            verdict(way, "D6", not wrong and good, f"six unusable records: the look gives the certified positions and the flow stays certified ({6 - len(wrong)} of 6); a record with one good and one unknown name gives the good one: {good}")

        # D5: certified again under the name, another definition
        redraw(new)
        asyncio.run(site.served.flows.certify(changed(placed), WORLD, by="ayse"))
        again = look(site)
        carried = (
            again["definition"].get("goal") == "delivered"
            and tuple(again["positions"]["stored"]) == new["positions"]["stored"]
            and tuple(again["place_positions"]["warehouse"]) == new["place_positions"]["warehouse"]
        )
        verdict(way, "D5", carried, f"certified again with a goal, `stored` and `warehouse` stand where they were saved: {carried}")

    # D3: the race with a certification of another definition, step by step
    with tempfile.TemporaryDirectory() as tmp:
        site, store, placed = site_of(tmp, way)
        read = site.served.flows.kept_as(NAME)  # the saving reads
        asyncio.run(site.served.flows.certify(changed(placed), WORLD, by="ayse"))  # the command, meanwhile
        newer = site.served.flows.kept_as(NAME)
        what = {"positions": {"stored": (0.0, 960.0)}}
        if way == "R":
            rewrite(store, read, what)  # the saving writes what it read
        else:
            try:
                store.redraw(read.name, what)
                wrote = "wrote a file beside a flow that is gone"
            except Exception as error:  # the certified file is gone
                wrote = f"refused ({type(error).__name__})"
        kept = [s for s in store.all() if s.flow.name == NAME]
        listed = [f for f in site.get("/flows").json()["flows"] if f["name"] == NAME]
        reads = site.get(f"/flows/{NAME}").json()["digest"]
        left = sorted(p.name for p in Path(site.served.folder).iterdir())
        verdict(
            way, "D3",
            len(kept) == 1 and kept[0].flow.digest == newer.flow.digest and len(listed) == 1,
            f"{len(kept)} certified definitions of the name are kept, the list names it {len(listed)} times, "
            f"the name reads {'the new' if reads == newer.flow.digest else 'THE OLD'} definition"
            + (f"; the saving {wrote}" if way == "S" else "")
            + f"; files: {', '.join(n if len(n) < 30 else n[:14] + '…' + n[-18:] for n in left)}",
        )  # fmt: skip
        if way == "S":
            # the narrower race: the certified file goes between the saving's look and its write
            gone = store.beside(read.name)
            gone.write_text(json.dumps(what), encoding="utf-8")
            still = [s for s in store.all() if s.flow.name == NAME]
            same = site.get(f"/flows/{NAME}").json()
            print(
                f"      (a record left beside a flow that is gone: {len(still)} certified definition of the name, "
                f"the look reads the new one: {same['digest'] == newer.flow.digest}, `stored` where the new one has it: "
                f"{tuple(same['positions']['stored']) == tuple(newer.flow.layout.positions['stored'])})"
            )
        if way == "R" and len(kept) > 1:
            # what if the saving had stamped the file with the time it wrote
            store.save(said(read, what), read.fingerprint, datetime.now(UTC), read.rules_from, read.passed_by)
            reads = site.get(f"/flows/{NAME}").json()["digest"]
            print(f"      (were the file stamped with the time of the saving, the name would read {'the new' if reads == newer.flow.digest else 'THE OLD, removed'} definition)")

    # D7: fifty stages, the store alone
    with tempfile.TemporaryDirectory() as tmp:
        store = (Beside if way == "S" else FileFlowStore)(tmp)
        stages = [f"s{n:02d}" for n in range(50)]
        fifty = Flow.model_validate({
            "format": "truejoin-flow/0", "name": "fifty-steps", "dialect": "postgres",
            "follows": "record", "objects": {"record": {"table": "record", "key": "id"}},
            "stages": [{"id": s, "object": "record", "kind": "milestones", "at": s, "evidence": "human"} for s in stages],
            "layout": {"positions": {s: [240.0 * n, 0.0] for n, s in enumerate(stages)}},
        }).certify(by="ayse", at=datetime.now(UTC), accepted=())  # fmt: skip
        stored = store.save(fifty, Fingerprint("a", "b"), datetime.now(UTC))
        took = []
        for n in range(20):
            what = {"positions": {s: (240.0 * k, 120.0 * (n + 1)) for k, s in enumerate(stages)}}
            start = time.perf_counter()
            if way == "R":
                rewrite(store, store.get(stored.name), what)
            else:
                store.redraw(stored.name, what)
            store.get(stored.name)
            took.append((time.perf_counter() - start) * 1000)
        middle = statistics.median(took)
        verdict(way, "D7", middle <= 50, f"fifty stages saved and read back: median {middle:.1f} ms of twenty (from {min(took):.1f} to {max(took):.1f})")
        # -- Added after the first run, and no threshold written before it: the first run timed
        # the saving together with reading the kept flow back. Every route reads the kept flow
        # at every request already, so the two are told apart here.
        reading, writing = [], []
        for n in range(20):
            what = {"positions": {s: (240.0 * k, 120.0 * (n + 30)) for k, s in enumerate(stages)}}
            start = time.perf_counter()
            kept = store.get(stored.name)
            reading.append((time.perf_counter() - start) * 1000)
            start = time.perf_counter()
            if way == "R":
                rewrite(store, kept, what)
            else:
                temporary = store._folder / f".writing-{secrets.token_hex(8)}.json"
                temporary.write_text(json.dumps(what), encoding="utf-8")
                os.replace(temporary, store.beside(stored.name))
            writing.append((time.perf_counter() - start) * 1000)
        print(
            f"      (told apart, added after the first run: reading the kept flow, which every request does, "
            f"median {statistics.median(reading):.1f} ms; the writing alone, median {statistics.median(writing):.1f} ms)"
        )


for one in ("R", "S"):
    run(one)
print()
for one, held in ok.items():
    print(f"way {one}: {'all held' if held else 'NOT ALL HELD'}")
