"""The trial again with one rule taken out at a time: does each rule carry a figure?

    .venv/bin/python docs/plans/flows/spike/measures/without_a_rule.py
"""

from __future__ import annotations

import contextlib
import importlib.util
import io
from pathlib import Path

spec = importlib.util.spec_from_file_location("trial", Path(__file__).with_name("trial.py"))
assert spec is not None and spec.loader is not None
t = importlib.util.module_from_spec(spec)
spec.loader.exec_module(t)


def run(label: str) -> None:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        t.main()
    differ = [line.strip() for line in out.getvalue().splitlines() if "DIFFERS" in line]
    print(f"{label}: {len(differ)} figure group(s) differ")
    for line in differ:
        print("   ", line)


visits, counting = t.Builder.visits, t.Builder.counting

t.Builder.visits = lambda self: visits(self).replace("AND g.moment <= f.moment", "AND FALSE")
run("without rule 3 (dates may move an object back)")
t.Builder.visits = visits


def loose(self, name: str, alias: str) -> str:
    if name == self.flow.follows:
        return counting(self, name, alias)
    return f"(SELECT * FROM {t.q(self.flow.objects[name].table)}) AS {alias}"


t.Builder.counting = loose
run("without rule 1 (a document that does not count still carries the object)")
t.Builder.counting = counting

t.Builder.visits = lambda self: visits(self).replace("MIN(moment) AS moment", "MAX(moment) AS moment")
run("without rule 2 (the last document's moment, not the first)")
t.Builder.visits = visits

run("with every rule")
