"""The day the menu is asked on: the worlds' rows have fixed dates, and what last month
is compared with depends on today."""

from __future__ import annotations

import datetime as dt

import pytest

TODAY = dt.date(2026, 12, 21)


@pytest.fixture(autouse=True)
def _on_a_known_day(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("truejoin.application.dashboards.menu._today", lambda: TODAY)
