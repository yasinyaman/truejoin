"""Which browser the screen's smoke test drives, and what is said where there is none."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.flows.browser import chrome, required_chrome

NONE = r"no Chrome or Chromium was found \(TRUEJOIN_CHROME names one\)"


@pytest.fixture(autouse=True)
def nothing_said(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("TRUEJOIN_CHROME", raising=False)
    monkeypatch.delenv("TRUEJOIN_REQUIRE_BROWSER", raising=False)
    monkeypatch.setenv("PATH", "")


def program(file: Path) -> str:
    file.write_text("#!/bin/sh\n", encoding="utf-8")
    file.chmod(0o755)
    return str(file)


def test_a_named_file_that_is_not_there_is_no_browser(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    program(tmp_path / "google-chrome")
    monkeypatch.setenv("PATH", str(tmp_path))
    monkeypatch.setenv("TRUEJOIN_CHROME", str(tmp_path / "nowhere"))
    assert chrome() is None  # and the one on the path is not taken in its place


def test_nothing_named_and_nothing_on_the_path_is_no_browser() -> None:
    assert chrome() is None


def test_the_named_one_is_taken_before_the_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    found, named = program(tmp_path / "chromium"), program(tmp_path / "mine")
    monkeypatch.setenv("PATH", str(tmp_path))
    assert chrome() == required_chrome() == found
    monkeypatch.setenv("TRUEJOIN_CHROME", named)
    assert chrome() == required_chrome() == named


def test_without_a_browser_the_test_is_skipped() -> None:
    with pytest.raises(pytest.skip.Exception, match=NONE):
        required_chrome()


def test_without_a_browser_that_is_required_the_test_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("TRUEJOIN_REQUIRE_BROWSER", "1")
    # Either is caught: a skip that got out would skip this test, not fail it.
    with pytest.raises((pytest.fail.Exception, pytest.skip.Exception), match=NONE) as raised:
        required_chrome()
    assert raised.type is pytest.fail.Exception
