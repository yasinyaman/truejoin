"""Trial of the revised draft format: can the two worlds be said in it, with nothing left to guess?

Reads a definition and its world's schema and checks, without any product code, that
every table and column it names exists, that each object's routes lead link by link to the
object the flow follows, and that every stage is of a kind its fields allow. Prints each
stage with the route its object takes, so a reader can check it against the rows.

    python check.py <definition.yaml> <schema.sql>
"""

from __future__ import annotations

import sys
from pathlib import Path

import sqlglot
import yaml
from sqlglot import exp


def columns_of(schema: Path, dialect: str) -> dict[str, set[str]]:
    out: dict[str, set[str]] = {}
    for tree in sqlglot.parse(schema.read_text(encoding="utf-8"), dialect=dialect):
        if isinstance(tree, exp.Create):
            out[tree.find(exp.Table).name] = {c.name for c in tree.find_all(exp.ColumnDef)}
    return out


def main(definition: Path, schema: Path) -> int:
    flow = yaml.safe_load(definition.read_text(encoding="utf-8"))
    tables = columns_of(schema, flow["dialect"])
    objects, links, logs = flow["objects"], flow.get("links", {}), flow.get("logs", {})
    followed = flow["follows"]
    wrong: list[str] = []

    def has(table: str, column: str, where: str) -> None:
        if table not in tables:
            wrong.append(f"{where}: no table {table}")
        elif column not in tables[table]:
            wrong.append(f"{where}: {table} has no column {column}")

    for name, o in objects.items():
        has(o["table"], o["key"], f"object {name}")
    if followed not in objects:
        wrong.append(f"follows {followed}: no such object")
    for name, link in links.items():
        a, b = objects[link["from"]], objects[link["to"]]
        if "through" in link:
            t = link["through"]
            for column, key in t["from"].items():
                has(t["table"], column, f"link {name}")
                has(a["table"], key, f"link {name}")
            for column, key in t["to"].items():
                has(t["table"], column, f"link {name}")
                has(b["table"], key, f"link {name}")
        else:
            for column, key in link["match"].items():
                has(a["table"], column, f"link {name}")
                has(b["table"], key, f"link {name}")
    for name, log in logs.items():
        for column in (log["at"], log["old"], log["new"], *log["match"]):
            has(log["table"], column, f"log {name}")
        for key in log["match"].values():
            has(objects[log["of"]]["table"], key, f"log {name}")

    def route(name: str) -> list[str]:
        """Each of an object's routes as text; a route must walk link by link to the followed object."""
        if name == followed:
            return ["(the followed object itself)"]
        said = objects[name].get("via")
        if not said:
            wrong.append(f"object {name}: no route to {followed}")
            return []
        out = []
        for path in said:
            at, steps = name, [name]
            for link_name in path:
                link = links.get(link_name)
                if link is None:
                    wrong.append(f"object {name}: no link {link_name}")
                    break
                if at == link["from"]:
                    at = link["to"]
                elif at == link["to"]:
                    at = link["from"]
                else:
                    wrong.append(f"object {name}: {link_name} does not touch {at}")
                    break
                steps.append(at)
            else:
                if at != followed:
                    wrong.append(f"object {name}: a route ends at {at}, not {followed}")
            out.append(" -> ".join(steps))
        return out

    print(f"{flow['name']}: follows {followed}")
    for position, stage in enumerate(flow["stages"], 1):
        o, kind = stage["object"], stage["kind"]
        table = objects[o]["table"]
        if kind in ("milestones", "chain"):
            has(table, stage["at"], f"stage {stage['id']}")
            if (kind == "milestones") != (o == followed):
                wrong.append(f"stage {stage['id']}: milestones are dates of the followed object, chain of another")
            source = f"{table}.{stage['at']}"
        elif kind == "history":
            log = logs[stage["log"]]
            if log["of"] != o:
                wrong.append(f"stage {stage['id']}: log {stage['log']} is about {log['of']}, not {o}")
            source = f"{log['table']}.{log['new']} becomes {stage['becomes']!r} at {log['table']}.{log['at']}"
        elif kind == "snapshots":
            if o != followed:
                wrong.append(f"stage {stage['id']}: a state of today can only be the followed object's")
            source = f"{table} where {stage['where']}"
        else:
            wrong.append(f"stage {stage['id']}: unknown kind {kind}")
            source = "?"
        print(f"  {position}. {stage['id']:<10} {kind:<10} {source}")
        for text in route(o):
            print(f"       {text}")
    for name, measure in flow.get("measures", {}).items():
        print(f"  measure {name}: {measure['object']}.{measure['expr']}; {'; '.join(route(measure['object']))}")
    for late in flow.get("late", []):
        after = late["after"]
        has(objects[after["object"]]["table"], after["column"], f"late {late['stage']}")
        print(f"  late {late['stage']}: after {after['object']}.{after['column']}; {'; '.join(route(after['object']))}")
    # An object is of use when it is followed, holds a stage, is read by a measure or by what
    # says late, or lies on another object's route. Its own route does not count.
    used = {followed} | {s["object"] for s in flow["stages"]}
    used |= {m["object"] for m in flow.get("measures", {}).values()}
    used |= {late["after"]["object"] for late in flow.get("late", [])}
    for name, o in objects.items():
        for path in o.get("via", []):
            at = name
            for link_name in path:
                link = links.get(link_name)
                if link is None or at not in (link["from"], link["to"]):
                    break
                at = link["to"] if at == link["from"] else link["from"]
                used.add(at)
    wrong += [f"object {n}: nothing reaches it" for n in objects if n not in used]
    print("  " + ("nothing left to guess" if not wrong else "WRONG: " + "; ".join(wrong)))
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]), Path(sys.argv[2])))
