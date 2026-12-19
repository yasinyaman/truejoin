"""A profile survives being written to a file and read back, certification included."""

from datetime import UTC, datetime

import pytest

from tests.dashboards.domain.test_profile import _profile
from truejoin.adapters.outbound.dashboards.profile_files import read_profile, write_profile
from truejoin.domain.dashboards.profile import ProfileError


def test_what_is_written_reads_back_the_same():
    profile = _profile()
    assert read_profile(write_profile(profile)) == profile


def test_a_certified_profile_is_still_certified_after_the_round_trip():
    certified = _profile().certify(by="ayse", at=datetime(2026, 12, 19, tzinfo=UTC))
    back = read_profile(write_profile(certified))
    assert back.status == "certified" and back.certification == certified.certification


def test_the_file_is_one_a_person_can_review():
    text = write_profile(_profile())
    assert "texts:" not in text  # titles the short way
    assert "source: unstated" not in text and "note:" not in text  # nothing nobody decided
    assert "Sipariş" in text  # not escaped
    assert text.index("fact:") < text.index("joins:") < text.index("roles:")


def test_a_file_edited_by_hand_after_certification_is_a_draft():
    certified = _profile().certify(by="ayse", at=datetime(2026, 12, 19, tzinfo=UTC))
    edited = write_profile(certified).replace("s.state = 'sale'", "s.state <> 'cancel'")
    assert read_profile(edited).status == "draft"


@pytest.mark.parametrize(
    ("text", "said"),
    [
        ("fact: [unclosed", "mine.yaml: not YAML"),
        ("- a", "a profile is a mapping"),
        ("format: truejoin-profile/0", "mine.yaml: pattern"),
    ],
)
def test_a_file_that_is_no_profile_names_itself(text, said):
    with pytest.raises(ProfileError, match=said):
        read_profile(text, "mine.yaml")

