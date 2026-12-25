"""Presets, check thresholds and where a rule came from (A1T.2), against hand.yaml.

What is expected and the made-up preset files were committed before this was written (2a05f46).
The resolver here is a sketch of the format; the rules' closed sets, the flow's own resolution
and the digest are the product's (A1T.1), and so are the checks' gradings.

Run: .venv/bin/python docs/plans/flows/spike/presets/trial.py
"""

from __future__ import annotations

import asyncio
import re
import sys
import tempfile
from dataclasses import asdict, dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

import yaml

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[4]))

from tests.flows.adapters.test_sqlglot_flow import changed  # noqa: E402
from tests.flows.support import Served, load_world  # noqa: E402
from truejoin.domain.flows import checks  # noqa: E402
from truejoin.domain.flows.flow import FlowError  # noqa: E402
from truejoin.domain.flows.rules import RulesError, said_rules  # noqa: E402

HAND = yaml.safe_load((HERE / "hand.yaml").read_text(encoding="utf-8"))
NAME = re.compile(r"^[a-z][a-z0-9_-]{0,63}$")
KEYS = {"preset", "title", "extends", "rules"}
DEFAULTS = {
    "entry": "first", "backdated": "dropped", "days": "elapsed",
    "due_day": "start", "grace_days": 0, "shared": "by_line",
}  # fmt: skip


class Refused(ValueError):
    pass


@dataclass(frozen=True)
class Preset:
    name: str
    origin: str  # package | firm
    extends: str | None
    rules: dict[str, Any]


def read_one(path: Path, origin: str) -> Preset:
    """One file, held to the format. Raises Refused with the reason."""
    if not NAME.fullmatch(path.stem):
        raise Refused(f"'{path.stem}' is no preset's name")
    try:
        written = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as error:
        raise Refused(f"cannot be read ({type(error).__name__})") from None
    if not isinstance(written, dict):
        raise Refused("cannot be read: it is no mapping")
    unknown = sorted(set(written) - KEYS)
    if unknown:
        raise Refused(f"says what no preset says: {', '.join(unknown)}")
    if written.get("preset") != path.stem:
        raise Refused(f"says it is '{written.get('preset')}', and the file is '{path.stem}'")
    extends = written.get("extends")
    if extends is not None and not (isinstance(extends, str) and NAME.fullmatch(extends)):
        raise Refused(f"extends: '{extends}' is no preset's name")
    try:
        rules = said_rules(written.get("rules") or {})
    except RulesError as error:
        raise Refused(str(error)) from None
    return Preset(path.stem, origin, extends, dict(rules))


def gathered(packaged: Path, firm: Path) -> tuple[dict[str, Preset], dict[str, str]]:
    """The presets that can be used, by name, and the files that cannot, each with why.

    Folders are listed, never opened by a name: a name from a definition meets only the names
    found here.
    """
    found: dict[str, Preset] = {}
    refused: dict[str, str] = {}
    for folder, origin in ((packaged, "package"), (firm, "firm")):
        for path in sorted(folder.glob("*.yaml")):
            where = f"{folder.name}/{path.name}"
            try:
                preset = read_one(path, origin)
            except Refused as why:
                refused[where] = str(why)
                continue
            if origin == "firm" and preset.name in found:
                refused[where] = f"'{preset.name}' is a preset of the package; give it another name"
                continue
            found[preset.name] = preset
    # A base that is not there, or a ring of bases: every preset on it is refused.
    changed_one = True
    while changed_one:
        changed_one = False
        for name, preset in list(found.items()):
            why = None
            seen = [name]
            base = preset.extends
            while base is not None:
                if base not in found:
                    why = f"extends: there is no preset called '{base}'"
                    break
                if base in seen:
                    why = f"extends: {' > '.join([*seen, base])} comes back to itself"
                    break
                seen.append(base)
                base = found[base].extends
            if why:
                refused[f"firm/{name}.yaml"] = why
                del found[name]
                changed_one = True
    return found, refused


def chain(name: str, found: dict[str, Preset]) -> list[Preset]:
    """The preset and what it extends, the lowest first."""
    line: list[Preset] = []
    at: str | None = name
    while at is not None:
        line.append(found[at])
        at = found[at].extends
    return line[::-1]


def resolve(says: dict[str, Any], found: dict[str, Preset], refused: dict[str, str]):
    """(rules, source of each, the preset's merged rules). Raises Refused."""
    rules, source = dict(DEFAULTS), dict.fromkeys(DEFAULTS, "default")
    merged: dict[str, Any] = {}
    name = says.get("preset")
    if name is not None:
        if not (isinstance(name, str) and NAME.fullmatch(name)):
            raise Refused(f"preset: '{name}' is no preset's name")
        if name not in found:
            why = next((w for f, w in refused.items() if Path(f).stem == name), None)
            if why:
                raise Refused(f"preset: '{name}' cannot be used: {why}")
            raise Refused(f"preset: there is no preset called '{name}' ({', '.join(sorted(found))})")
        for preset in chain(name, found):
            for setting, value in preset.rules.items():
                rules[setting], source[setting] = value, f"preset {preset.name}"
                merged[setting] = value
    try:
        own = said_rules(says.get("rules") or {})
    except RulesError as error:
        raise Refused(str(error)) from None
    for setting, value in own.items():
        rules[setting], source[setting] = value, "definition"
    return rules, source, merged


# -- the run ----------------------------------------------------------------------------


def flow_of(says: dict[str, Any], merged: dict[str, Any] | None):
    world = load_world("tedarik")
    flow = changed(world.flows["supply-chain"], **says)
    return flow.resolved(merged) if says.get("preset") else flow.resolved()


def outcome(check: str, part: float, whole: float) -> str:
    if check == "order_holds":
        return checks.order_holds("s", int(whole), int(part)).outcome
    if check == "nobodys":
        return checks.nobodys("m", Decimal(str(part)), Decimal(str(whole))).outcome
    return checks.undated("s", int(part), int(whole)).outcome


def thresholds_ok(warn: float, stop: float) -> bool:
    return 0 < warn <= stop <= 1


async def world_says(warn: float, stop: float) -> tuple[str, dict[str, str]]:
    checks.WARN_FROM, checks.STOP_FROM = Decimal(str(warn)), Decimal(str(stop))
    with tempfile.TemporaryDirectory() as folder:
        served = Served(Path(folder), "tedarik")
        report = (await served.flows.check(load_world("tedarik").flows["supply-chain"], "tedarik")).report
    approved = next(r for r in report.results if r.name == "order_holds" and r.subject == "approved")
    assert (approved.detail["entries"], approved.detail["dropped"]) == (
        HAND["thresholds"]["world"]["entries"], HAND["thresholds"]["world"]["dropped"]), approved.detail
    others = {f"{r.name}:{r.subject}": r.outcome for r in report.results if r is not approved}
    return approved.outcome, others


async def main() -> int:
    met: dict[str, bool] = {}
    found, refused = gathered(HERE / "packaged", HERE / "firm")

    print("== P2: what the two folders hold")
    usable = {n: {"from": p.origin, "chain": [c.name for c in chain(n, found)]} for n, p in found.items()}
    met["P2"] = usable == HAND["listing"]["usable"]
    for name, row in sorted(usable.items()):
        print(f"  usable   {name:<14} {row['from']:<8} {' > '.join(row['chain'])}")
    for where, word in HAND["listing"]["refused"].items():
        why = refused.get(where)
        ok = why is not None and word in why
        met["P2"] = met["P2"] and ok
        print(f"  {'refused ' if ok else 'NOT as by hand'} {where:<22} {why}")
    extra = sorted(set(refused) - set(HAND["listing"]["refused"]))
    met["P2"] = met["P2"] and not extra and not any("gizli" in n for n in found)
    print(f"  refused beyond the hand list: {extra or 'none'}; firm/alt/gizli.yaml looked at: "
          f"{'yes' if 'gizli' in found else 'no'}")

    print("\n== P1: ten definitions, their rules and where each came from")
    met["P1"] = True
    flows: dict[str, Any] = {}
    for name, case in HAND["definitions"].items():
        try:
            rules, source, merged = resolve(case["says"], found, refused)
            flow = flow_of(case["says"], merged)
            product = asdict(flow.counted_by)
            flows[name] = flow
            ok = ("refused" not in case and rules == case["rules"] and source == case["source"]
                  and product == case["rules"])
            apart = {k: f"{v} ({source[k]})" for k, v in rules.items() if source[k] != "default"}
            print(f"  {'as by hand' if ok else 'NOT as by hand'}  {name}: {apart or 'all defaults'}")
        except (Refused, FlowError, ValueError) as why:
            ok = "refused" in case and case["refused"] in str(why)
            print(f"  {'refused, as by hand' if ok else 'NOT as by hand'}  {name}: {str(why)[:110]}")
        met["P1"] = met["P1"] and ok

    print("\n== P3: the digest")
    met["P3"] = True

    def digest_of(what: Any) -> str:
        return flows[what].digest if isinstance(what, str) else flow_of(what, None).digest

    for one, other in HAND["digest"]["same"]:
        ok = digest_of(one) == digest_of(other)
        met["P3"] = met["P3"] and ok
        print(f"  {'same' if ok else 'NOT same'}: {one} and {other}")
    for one, other in HAND["digest"]["different"]:
        ok = digest_of(one) != digest_of(other)
        met["P3"] = met["P3"] and ok
        print(f"  {'different' if ok else 'NOT different'}: {one} and {other}")
    todays = load_world("tedarik").flows["supply-chain"].digest
    ok = digest_of(HAND["digest"]["todays"]) == todays
    met["P3"] = met["P3"] and ok
    print(f"  {'today' + chr(39) + 's' if ok else 'NOT today' + chr(39) + 's'}: {HAND['digest']['todays']}")

    print("\n== P4: names that are no names open no file")
    met["P4"] = True
    opened: list[str] = []
    real_read = Path.read_text

    def watching(self: Path, *a: Any, **k: Any) -> str:
        opened.append(str(self))
        return real_read(self, *a, **k)

    Path.read_text = watching  # type: ignore[method-assign]
    try:
        for name in HAND["names_that_are_no_names"]:
            try:
                resolve({"preset": name}, found, refused)
                ok = False
            except Refused as why:
                ok = "no preset's name" in str(why)
            met["P4"] = met["P4"] and ok and not opened
            shown = name if len(name) < 30 else f"{name[:8]}… ({len(name)} letters)"
            print(f"  {'refused as a name' if ok else 'NOT refused'}: {shown!r}; files opened: {len(opened)}")
    finally:
        Path.read_text = real_read  # type: ignore[method-assign]

    print("\n== P5: what a check says at a share, by the thresholds")
    met["P5"] = True
    kept = (checks.WARN_FROM, checks.STOP_FROM)
    try:
        wrong = []
        for (check, part, whole, warn, stop), says in HAND["thresholds"]["pure"]:
            checks.WARN_FROM, checks.STOP_FROM = Decimal(str(warn)), Decimal(str(stop))
            got = outcome(check, part, whole)
            if got != says:
                wrong.append(f"{check} {part}/{whole} at {warn},{stop}: {got}, by hand {says}")
        met["P5"] = not wrong
        print(f"  {len(HAND['thresholds']['pure']) - len(wrong)} of {len(HAND['thresholds']['pure'])} as by hand"
              + "".join(f"\n      {w}" for w in wrong))
        bad = [pair for pair in HAND["thresholds"]["refused"] if thresholds_ok(*pair)]
        good = [pair for pair in HAND["thresholds"]["accepted"] if not thresholds_ok(*pair)]
        met["P5"] = met["P5"] and not bad and not good
        print(f"  pairs refused: {len(HAND['thresholds']['refused']) - len(bad)} of "
              f"{len(HAND['thresholds']['refused'])}; accepted: "
              f"{len(HAND['thresholds']['accepted']) - len(good)} of {len(HAND['thresholds']['accepted'])}")

        print("\n== P6: the supply world's `approved`, 1 of 8 entries dropped")
        met["P6"] = True
        base_others = None
        for (warn, stop), says in HAND["thresholds"]["world"]["says"]:
            got, others = await world_says(warn, stop)
            base_others = base_others or others
            ok = got == says and others == base_others
            met["P6"] = met["P6"] and ok
            print(f"  warn {warn}, stop {stop}: {got}{'' if got == says else ' (by hand ' + says + ')'}; "
                  f"the other {len(others)} results {'unchanged' if others == base_others else 'CHANGED'}")
    finally:
        checks.WARN_FROM, checks.STOP_FROM = kept

    print("\n== thresholds")
    for name in ("P1", "P2", "P3", "P4", "P5", "P6"):
        print(f"  {name}: {'met' if met[name] else 'NOT MET'}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
