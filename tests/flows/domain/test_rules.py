"""The counting rules a definition may set: closed sets, one digest for one meaning, presets."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
import yaml

from tests.flows.domain.test_flow import a_flow, a_flow_of_today
from tests.flows.support import WORLDS, load_world
from truejoin.adapters.outbound.flows.flow_files import read_flow, write_flow
from truejoin.domain.flows.flow import FlowError
from truejoin.domain.flows.rules import DEFAULTS, SETTINGS, Rules

NOW = datetime(2026, 12, 23, tzinfo=UTC)
TRIAL = Path(__file__).parents[3] / "docs" / "plans" / "flows" / "spike" / "tuning"
#: The presets of the trial, without the setting that was left out (``re_entry``).
PRESETS: dict[str, dict[str, Any]] = {
    file.stem: {
        name: value
        for name, value in yaml.safe_load(file.read_text(encoding="utf-8"))["rules"].items()
        if name != "re_entry"
    }
    for file in sorted((TRIAL / "presets").glob("*.yaml"))
}
#: Every setting at a value that is not the default.
OTHERWISE = {
    "entry": "last", "backdated": "kept", "days": "calendar", "due_day": "end",
    "grace_days": 2, "shared": "equal",
}  # fmt: skip


def text_with(**written: Any) -> str:
    """A flow's file with ``rules`` (and ``preset``) written into it."""
    return write_flow(a_flow()) + yaml.safe_dump(written, sort_keys=False)


def ruled(**rules: Any):
    return read_flow(text_with(rules=rules))


# -- the settings ----------------------------------------------------------------------


def test_the_first_version_has_these_settings_and_no_other() -> None:
    assert SETTINGS == {
        "entry": ("first", "last"),
        "backdated": ("dropped", "kept"),
        "days": ("elapsed", "calendar"),
        "due_day": ("start", "end"),
        "grace_days": range(366),
        "shared": ("by_line", "equal"),
    }
    # What is written first is what a flow that says nothing is counted by.
    assert {name: values[0] for name, values in SETTINGS.items()} == DEFAULTS
    assert Rules(**DEFAULTS) == Rules() == a_flow().counted_by


@pytest.mark.parametrize("name", OTHERWISE)
def test_one_setting_is_said_and_the_others_stay_as_they_are(name) -> None:
    flow = ruled(**{name: OTHERWISE[name]})
    assert flow.counted_by == Rules(**{**DEFAULTS, name: OTHERWISE[name]})
    assert read_flow(write_flow(flow)) == flow


@pytest.mark.parametrize("days", [0, 365])
def test_the_ends_of_the_range_are_in_it(days) -> None:
    assert ruled(grace_days=days).counted_by.grace_days == days


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("shared", "undivided"), ("days", "business"),  # tried or named, and left out
        ("entry", "latest"), ("entry", None), ("entry", True), ("entry", ["last"]),
        ("backdated", "Kept"), ("due_day", ""), ("shared", 1),
        ("grace_days", "2"), ("grace_days", True), ("grace_days", False), ("grace_days", -1),
        ("grace_days", 366), ("grace_days", 2.0), ("grace_days", None),
    ],
)  # fmt: skip
def test_what_is_not_one_of_a_settings_values_is_refused_with_those_that_are(name, value) -> None:
    allowed = "0 to 365" if name == "grace_days" else ", ".join(SETTINGS[name])
    with pytest.raises(FlowError) as refused:
        ruled(**{name: value})
    assert f"rules.{name}: " in str(refused.value) and allowed in str(refused.value)


@pytest.mark.parametrize("name", ["re_entry", "entri", "Entry", 1])
@pytest.mark.parametrize("value", ["ignored", "counted"])
def test_a_setting_there_is_none_of_is_refused_with_those_there_are(name, value) -> None:
    with pytest.raises(FlowError) as refused:
        read_flow(text_with(rules={name: value}))
    said = str(refused.value)
    assert f"rules: no setting '{name}'" in said
    for setting, values in SETTINGS.items():
        assert setting in said
        assert "0 to 365" in said if setting == "grace_days" else ", ".join(values) in said


@pytest.mark.parametrize("rules", ["last", ["entry"], 3])
def test_rules_that_are_no_mapping_are_refused(rules) -> None:
    with pytest.raises(FlowError, match="rules"):
        read_flow(text_with(rules=rules))


@pytest.mark.parametrize("name", ["", "../uretim", "Üretim", "a b", "a/b", 3])
def test_a_presets_name_is_a_plain_word(name) -> None:
    with pytest.raises(FlowError, match="preset"):
        read_flow(text_with(preset=name))


# -- the digest ------------------------------------------------------------------------


def test_the_digests_from_before_there_were_rules() -> None:
    digests = {flow.name: flow.digest for w in WORLDS for flow in load_world(w).flows.values()}
    assert digests == {
        "supply-chain": "395c3d32777d",
        "work-orders": "64de9a69d264",
        "lead-to-payment": "6d24e73086c0",
    }


def test_rules_that_say_the_default_are_the_same_as_none() -> None:
    plain = a_flow()
    assert ruled().digest == ruled(**DEFAULTS).digest == plain.digest
    assert ruled(entry="first").digest == plain.digest
    # A flow certified before is still certified by a file that says so.
    kept = plain.certify(by="ayse", at=NOW)
    assert ruled(**DEFAULTS).model_copy(update={"certification": kept.certification}).status == (
        "certified"
    )


def test_every_setting_is_part_of_what_is_certified() -> None:
    digests = {a_flow().digest, ruled(grace_days=3).digest}
    digests |= {ruled(**{name: value}).digest for name, value in OTHERWISE.items()}
    assert len(digests) == len(OTHERWISE) + 2


def test_the_same_rules_are_one_definition_however_they_were_written() -> None:
    one = ruled(entry="last", grace_days=2).digest
    assert ruled(grace_days=2, entry="last").digest == one
    assert ruled(**{**DEFAULTS, "grace_days": 2, "entry": "last"}).digest == one
    named = read_flow(text_with(preset="uretim", rules={"backdated": "dropped"}))
    assert named.resolved(PRESETS["uretim"]).digest == one


def test_a_rule_changed_after_it_was_certified_makes_a_draft() -> None:
    text = write_flow(ruled(grace_days=2).certify(by="ayse", at=NOW))
    assert read_flow(text).status == "certified"
    assert read_flow(text.replace("grace_days: 2", "grace_days: 3")).status == "draft"


# -- presets ---------------------------------------------------------------------------


def test_defaults_then_the_preset_then_the_definition() -> None:
    flow = read_flow(text_with(preset="uretim", rules={"grace_days": 3, "entry": "first"}))
    found = flow.resolved(PRESETS["uretim"])
    # The preset says last, kept and 2; the definition takes back the first and the last of them.
    assert found.counted_by == Rules(backdated="kept", grace_days=3)
    assert found.preset == "uretim"
    # All six are written, so that it reads the same whatever the preset says one day.
    assert found.rules == {**DEFAULTS, "backdated": "kept", "grace_days": 3}
    assert found.resolved({"days": "calendar", "entry": "last"}) == found
    assert read_flow(write_flow(found)) == found


@pytest.mark.parametrize("name", PRESETS)
def test_the_presets_of_the_trial_give_one_value_a_setting(name) -> None:
    found = read_flow(text_with(preset=name)).resolved(PRESETS[name])
    assert found.rules == {**DEFAULTS, **PRESETS[name]}


def test_a_flow_that_says_nothing_is_left_as_it_is() -> None:
    flow = a_flow()
    assert flow.resolved() == flow and "rules" not in write_flow(flow.resolved())
    assert ruled(grace_days=2).resolved().rules == {**DEFAULTS, "grace_days": 2}


def test_the_presets_name_is_no_part_of_the_definition() -> None:
    named = read_flow(text_with(preset="uretim")).resolved(PRESETS["uretim"])
    assert named.digest == ruled(**PRESETS["uretim"]).digest
    certified = named.certify(by="ayse", at=NOW)
    other = certified.model_copy(update={"preset": "metal"})
    assert (other.status, certified.preset) == ("certified", "uretim")


def test_a_preset_nobody_has_is_refused_in_words() -> None:
    flow = read_flow(text_with(preset="uretim"))
    with pytest.raises(FlowError, match="no preset called 'uretim'"):
        flow.resolved()


def test_a_preset_is_held_to_the_same_closed_sets() -> None:
    flow = read_flow(text_with(preset="hizmet"))
    for bad, said in (
        ({"re_entry": "ignored"}, "no setting 're_entry'"),
        ({"shared": "undivided"}, "by_line, equal"),
    ):
        with pytest.raises(FlowError, match=said) as refused:
            flow.resolved(bad)
        assert "preset 'hizmet'" in str(refused.value)


def test_a_flow_whose_preset_was_not_looked_up_is_neither_counted_nor_certified() -> None:
    flow = read_flow(text_with(preset="uretim", rules={"grace_days": 2}))
    with pytest.raises(FlowError, match="'uretim' has not been looked up"):
        _ = flow.counted_by
    with pytest.raises(FlowError, match="'uretim' has not been looked up"):
        flow.certify(by="ayse", at=NOW)
    # Nor does it pass for the flow that says the same without it.
    assert flow.digest not in (ruled(grace_days=2).digest, flow.resolved({}).digest)


def test_a_kept_flow_that_lost_one_of_its_rules_is_a_draft_and_no_error() -> None:
    kept = read_flow(text_with(preset="uretim")).resolved(PRESETS["uretim"])
    text = write_flow(kept.certify(by="ayse", at=NOW))
    assert "  entry: last\n" in text
    assert read_flow(text.replace("  entry: last\n", "")).status == "draft"


def test_a_flow_of_today_takes_rules_too() -> None:
    # They have nothing to say to it (test_flow_rules), and a firm's preset may name it as well.
    flow = a_flow_of_today()
    assert flow.model_copy(update={"preset": "uretim"}).resolved(PRESETS["uretim"]).counted_by == (
        Rules(entry="last", backdated="kept", grace_days=2)
    )
