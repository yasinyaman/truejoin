"""Presets, before any file: how they rest on one another, and where a rule came from."""

from __future__ import annotations

from typing import Any

import pytest

from truejoin.domain.flows.presets import (
    Preset,
    PresetError,
    Presets,
    RefusedFile,
    is_preset_name,
    preset_in,
    sources_of,
)
from truejoin.domain.flows.rules import DEFAULTS


def firm(name: str, extends: str | None = None, **rules: Any) -> Preset:
    return Preset(name, "firm", rules, extends=extends)


def reasons(found: Presets) -> dict[str, str]:
    return {one.where: one.why for one in found.refused}


# -- one file --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("written", "said"),
    [
        (None, "mapping"), ([1], "mapping"), ("acme", "mapping"),
        ({}, "'acme'"), ({"preset": "other"}, "'other'"), ({"preset": True}, "'acme'"),
        ({"preset": "acme", "sql": "SELECT 1"}, "sql"), ({"preset": "acme", 3: 1}, "'3'"),
        ({"preset": "acme", "title": ["a"]}, "title"),
        ({"preset": "acme", "extends": "../x"}, "name"),
        ({"preset": "acme", "extends": ["a", "b"]}, "extends"),
        ({"preset": "acme", "extends": ""}, "extends"),
        ({"preset": "acme", "rules": ["entry"]}, "rules"),
        ({"preset": "acme", "rules": {"re_entry": "counted"}}, "re_entry"),
        ({"preset": "acme", "rules": {"grace_days": 366}}, "0 to 365"),
        ({"preset": "acme", "rules": {"grace_days": True}}, "0 to 365"),
    ],
)  # fmt: skip
def test_a_file_that_is_not_the_format_is_refused_with_what_is_wrong(written, said) -> None:
    with pytest.raises(PresetError, match=said):
        preset_in(written, "acme", "firm")


def test_a_file_says_its_name_and_may_leave_the_rest_out() -> None:
    assert preset_in({"preset": "acme"}, "acme", "firm") == Preset("acme", "firm", {})
    whole = {"preset": "a", "title": "A", "extends": "b", "rules": {"entry": "last"}}
    assert preset_in(whole, "a", "package") == Preset("a", "package", {"entry": "last"}, "A", "b")


def test_what_a_file_nests_is_not_written_out() -> None:
    # Ten lists, each ten times the one before: ten lines of a file, and no end of text.
    bomb: Any = "x"
    for _ in range(10):
        bomb = [bomb] * 10
    for written in (
        {"preset": bomb}, {"preset": "acme", "extends": bomb},
        {"preset": "acme", "title": bomb}, {"preset": "acme", "rules": {"entry": bomb}},
        {"preset": "acme", "rules": {"entry": "x" * 100_000}},
    ):  # fmt: skip
        with pytest.raises(PresetError) as refused:
            preset_in(written, "acme", "firm")
        assert len(str(refused.value)) < 400


@pytest.mark.parametrize(
    "name", ["../acme", "acme.yaml", "a/b", "", "a" * 65, "Acme", "a b", "acme\n", "1a", "é", 3, None]
)  # fmt: skip
def test_what_is_no_presets_name(name) -> None:
    assert not is_preset_name(name)
    assert is_preset_name("a" * 64) and is_preset_name("acme-2_x")


# -- one resting on another ------------------------------------------------------------


def test_every_file_on_a_ring_is_told_so_and_what_rests_on_it_too() -> None:
    ring = [firm("a", "b"), firm("b", "c"), firm("c", "a"), firm("alone", "alone")]
    found = Presets.gathered([*ring, firm("d", "a"), firm("good", entry="last")])
    assert set(found.usable) == {"good"}
    told = reasons(found)
    for name in ("a", "b", "c", "alone"):
        assert f"{name} is on a ring" in told[f"firm/{name}.yaml"]
    # It is on none itself, and is told which it leads to.
    assert "d is on a ring" not in told["firm/d.yaml"]
    assert "a comes back to itself" in told["firm/d.yaml"]


def test_a_base_that_cannot_be_used_takes_down_what_rests_on_it_and_says_why() -> None:
    found = Presets.gathered(
        [firm("low", "broken"), firm("top", "low"), firm("lost", "nowhere"), firm("good")],
        [RefusedFile("firm", "broken.yaml", "cannot be read (ParserError)")],
    )
    assert set(found.usable) == {"good"}
    told = reasons(found)
    assert "'broken' cannot be used: cannot be read" in told["firm/low.yaml"]
    assert "'broken' cannot be used: cannot be read" in told["firm/top.yaml"]
    assert "no preset called 'nowhere'" in told["firm/lost.yaml"]


def test_a_name_of_the_package_is_not_the_firms_to_give() -> None:
    packaged = Preset("production", "package", {"entry": "last"})
    found = Presets.gathered(
        [packaged, firm("production", entry="first"), firm("acme", "production", grace_days=3)]
    )
    assert found.usable["production"] is packaged
    assert "package" in reasons(found)["firm/production.yaml"]
    assert found.rules_of("acme") == {"entry": "last", "grace_days": 3}
    # Also while the package's own cannot be used: the name is not free for that.
    found = Presets.gathered(
        [firm("production", entry="first")], [RefusedFile("package", "production.yaml", "bad")]
    )
    assert found.usable == {} and len(found.refused) == 2


def test_a_long_chain_is_walked_and_not_recursed() -> None:
    chain = [firm("p0", grace_days=1)] + [firm(f"p{i}", f"p{i - 1}") for i in range(1, 3000)]
    found = Presets.gathered(chain)
    assert len(found.usable) == 3000
    assert found.sources_of("p2999") == {"grace_days": "preset p0"}


# -- where a rule came from ------------------------------------------------------------


def test_the_last_that_says_a_value_is_where_it_came_from() -> None:
    found = Presets.gathered(
        [firm("low", entry="last", grace_days=1), firm("top", "low", grace_days=1)]
    )
    assert [one.name for one in found.chain("top")] == ["low", "top"]
    assert found.sources_of("top") == {"entry": "preset low", "grace_days": "preset top"}
    said = sources_of({"grace_days": 1, "days": "elapsed"}, found.sources_of("top"))
    assert said == {
        **dict.fromkeys(DEFAULTS, "default"),
        "entry": "preset low", "grace_days": "definition", "days": "definition",
    }  # fmt: skip
    assert sources_of({}) == dict.fromkeys(DEFAULTS, "default")
