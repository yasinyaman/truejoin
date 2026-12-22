"""A flow survives being written to a file and read back, certification included."""

from datetime import UTC, datetime

import pytest
import yaml

from tests.flows.domain.test_flow import RAW, a_flow, a_flow_of_today
from truejoin.adapters.outbound.flows.flow_files import read_flow, write_flow
from truejoin.domain.flows.flow import FlowError

NOW = datetime(2026, 12, 22, tzinfo=UTC)


@pytest.mark.parametrize("flow", [a_flow(), a_flow_of_today()], ids=lambda flow: flow.name)
def test_what_is_written_reads_back_the_same(flow):
    assert read_flow(write_flow(flow)) == flow


def test_a_certified_flow_is_still_certified_after_the_round_trip():
    certified = a_flow().certify(by="ayse", at=NOW, questions_asked=4, accepted=("link_fans",))
    back = read_flow(write_flow(certified))
    assert back == certified and back.status == "certified"


def test_a_file_edited_by_hand_after_certification_is_a_draft():
    text = write_flow(a_flow().certify(by="ayse", at=NOW))
    edited = text.replace("state <> 'void'", "state <> 'draft'")
    assert edited != text and read_flow(edited).status == "draft"


def test_a_file_whose_layout_was_edited_is_still_certified():
    text = write_flow(a_flow().certify(by="ayse", at=NOW))
    edited = text.replace("240.0", "300.0")
    assert edited != text and read_flow(edited).status == "certified"


def test_the_file_is_one_a_person_can_review():
    text = write_flow(a_flow())
    assert "texts:" not in text and "from_" not in text  # the format's own spellings
    assert "evidence: human" in text  # one word where one word says it
    assert "unstated" not in text and "null" not in text  # nothing nobody decided
    assert "Sipariş" in text  # not escaped
    assert text.index("follows:") < text.index("objects:") < text.index("stages:")


def test_the_keys_of_the_format_are_read_as_they_are_written():
    # YAML reads a bare `on:`, `no:` or `yes:` as a boolean, and the key is lost.
    assert yaml.safe_load("on: 1") == {True: 1}

    def keys(value: object) -> set[object]:
        if isinstance(value, dict):
            return set(value) | {key for item in value.values() for key in keys(item)}
        if isinstance(value, list):
            return {key for item in value for key in keys(item)}
        return set()

    certified = a_flow().certify(by="ayse", at=NOW, questions_asked=1, accepted=("a",))
    said = keys(certified.model_dump(mode="json", by_alias=True))
    assert said >= {"from", "to", "of", "at", "by", "match", "old", "new", "log", "after"}
    for key in said:
        assert yaml.safe_load(f"{key}: 1") == {key: 1}  # written bare, by hand


def test_a_name_or_a_value_that_yaml_takes_for_something_else_is_written_quoted():
    changes = {"links.shipment_of_order.match": {"no": "on"}, "stages.2.becomes": "Yes"}
    flow = a_flow(changes)
    assert read_flow(write_flow(flow)) == flow


@pytest.mark.parametrize("name", ["texts", "title", "evidence"])
def test_an_object_may_be_called_what_the_format_calls_a_part(name):
    raw = {
        **{key: RAW[key] for key in ("format", "name", "dialect")},
        "follows": name,
        "objects": {name: {"table": "t", "key": "id"}},
        "stages": [{"id": "placed", "object": name, "kind": "milestones", "at": "placed_on"}],
    }
    flow = read_flow(yaml.safe_dump(raw))
    assert read_flow(write_flow(flow)) == flow


@pytest.mark.parametrize(
    ("text", "said"),
    [
        ("objects: [unclosed", "mine.yaml: not YAML"),
        ("- a", "mine.yaml: a flow is a mapping"),
        ("format: truejoin-flow/0", "mine.yaml: name"),
        (yaml.safe_dump({**RAW, "follows": "parcel"}), "mine.yaml: .*no object 'parcel'"),
        # Left bare by hand, these are booleans: said, not guessed at.
        (write_flow(a_flow()).replace("becomes: Cancelled", "becomes: No"), "stages.2.becomes"),
        (
            write_flow(a_flow()).replace("order_id: id", "no: id", 1),
            "links.shipment_of_order.match.*string",
        ),
    ],
)
def test_a_file_that_is_no_flow_names_itself(text, said):
    with pytest.raises(FlowError, match=said):
        read_flow(text, "mine.yaml")
