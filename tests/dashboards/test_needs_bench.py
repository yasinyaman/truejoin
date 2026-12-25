"""The requests a dashboard's text will be measured with (ADR 18), held to their own rules."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).parents[2]
NEEDS = ROOT / "bench" / "needs"
KINDS = {"total", "trend", "ranking", "share", "change", "detail"}
WHY = {"not_in_database", "excluded_rows", "other_table", "calculation"}
MEASURES = {"revenue", "quantity", "orders", "per_order"}
FILES = {"seen.yaml": 20, "aside.yaml": 10}


def read(name: str) -> dict:
    return yaml.safe_load((NEEDS / name).read_text(encoding="utf-8"))


def test_the_thresholds_are_as_written_on_2026_12_21() -> None:
    assert read("thresholds.yaml") == {
        "needs_found_min": 0.85,
        "needs_right_min": 0.80,
        "open_found_min": 0.90,
        "answered_wrongly_max": 0,
        "unreadable_max": 0,
        "same_in_runs": 3,
    }


@pytest.mark.parametrize(("name", "count"), FILES.items())
def test_every_request_says_what_is_expected_in_the_words_there_are(name: str, count: int) -> None:
    data = read(name)
    assert len({r["id"] for r in data["requests"]}) == len(data["requests"]) == count
    for request in data["requests"]:
        words = set(data["worlds"][request["world"]]["vocabulary"])
        assert request.keys() <= {"id", "world", "text", "needs", "filters", "open"}, request
        assert request.get("needs") or request.get("open"), request
        assert set(request.get("filters", [])) <= words - MEASURES, request
        for need in request.get("needs", []):
            assert need.keys() <= {"kind", "measure", "by", "grain"}, request
            assert need["kind"] in KINDS, request
            measures = need["measure"] if need["kind"] == "detail" else [need["measure"]]
            assert set(measures) <= words & MEASURES, request
            if need["kind"] in ("ranking", "share", "detail"):
                assert need["by"] in words - MEASURES, request
            elif "by" in need:
                assert need["kind"] == "change" and need["by"] in words - MEASURES, request
            assert "grain" not in need or need["kind"] == "trend", request
        for part in request.get("open", []):
            assert part["part"] and ("why" in part) != ("define" in part), request
            assert part.get("why", "calculation") in WHY, request


@pytest.mark.parametrize("name", FILES)
def test_the_vocabulary_names_what_the_world_has(name: str) -> None:
    for world in read(name)["worlds"].values():
        if "profile" in world:
            profile = yaml.safe_load((ROOT / world["profile"]).read_text(encoding="utf-8"))
            assert set(world["vocabulary"].values()) <= set(profile["roles"])
            continue
        schema = (ROOT / world["schema"]).read_text(encoding="utf-8")
        tables = dict(re.findall(r"CREATE TABLE (\w+) \((.*?)\n\);", schema, re.DOTALL))
        for place in world["vocabulary"].values():
            table, column = place.split(".")
            assert re.search(rf"^    {column} ", tables[table], re.MULTILINE), place


def test_the_product_does_not_read_the_requests() -> None:
    for path in (ROOT / "truejoin").rglob("*.py"):
        assert "bench/needs" not in path.read_text(encoding="utf-8"), path


def test_the_runner_scores_a_perfect_answer_and_a_wrong_one() -> None:
    from bench.needs.run import _says, judged, load_menu, need_of, score, summary
    from truejoin.application.dashboards.matching import Matched, Part

    names, held = read("names.yaml"), read("thresholds.yaml")
    perfect, wrong, unoffered = [], [], []
    for request in read("seen.yaml")["requests"]:
        menu, words = load_menu(request["world"]), names[request["world"]]
        lines = [need_of(choice, words) for choice in menu.choices]
        parts = []
        for need in request.get("needs", []):
            line = next((i for i, ln in enumerate(lines) if _says(ln, need)), None)
            if line is None:
                unoffered.append(need["kind"])
            else:
                parts.append(Part("", (line,)))
        for name in request.get("filters", []):
            parts.append(Part("", (lines.index(("filter", frozenset(), name, None)),)))
        for part in request.get("open", []):
            parts.append(Part("", (), part.get("why", ""), part.get("define", "")))
        perfect.append(score(request, menu, words, Matched(tuple(parts))))
        wrong.append(score(request, menu, words, Matched((Part("", (2,)),))))
    assert unoffered == []  # every need of the twenty has its line
    assert judged([perfect] * 3, held) == []
    assert summary(perfect)["needs_right"] == summary(perfect)["open_found"] == 1.0
    assert summary(wrong)["answered_wrongly"] == sum(bool(r.open) for r in wrong)
    assert len(judged([wrong] * 3, held)) == 12
    assert judged([perfect, perfect, wrong], held)[-1].startswith("not the same lines")


def test_the_kept_menu_is_the_one_the_walk_offers(tmp_path: Path) -> None:
    from bench.needs.run import load_menu
    from tests.dashboards.test_routes import Console

    console = Console(tmp_path)
    offered: list = []
    _, done = console.walk({"rows": [0], "measure": [1]})
    offered = done["asked"][-1]["question"]["choices"]
    assert [(c["label"], c["group"], c["of"]) for c in offered] == [
        (c.label, c.group, c.of) for c in load_menu("odoo").choices
    ]
