"""The Turkish of what the server says while a dashboard is found (scripts/console_tr/tr_e.py).

The console recognises a sentence by its template, so a reworded one would come
out in English without a word. Two things are held: every template is still
written by the code, and every sentence of a whole walk has one.
"""

from __future__ import annotations

import ast
import re
import runpy
from pathlib import Path
from typing import Any, get_args

import pytest

from tests.dashboards.test_routes import Console
from truejoin.domain.dashboards.checks import Outcome
from truejoin.domain.dashboards.profile import EvidenceSource

ROOT = Path(__file__).resolve().parents[2]
WORDS = runpy.run_path(str(ROOT / "scripts/console_tr/tr_e.py"))
SAID: dict[str, dict[str, str]] = {"": WORDS["SAID"], **WORDS["CHOICES"]}
BADGES = SAID.pop("badge")
SOURCES = [
    *(ROOT / "truejoin/application/dashboards").glob("*.py"),
    ROOT / "truejoin/domain/dashboards/plan.py",
    ROOT / "truejoin/domain/dashboards/questions.py",
    ROOT / "truejoin/adapters/inbound/http/routes/dashboards.py",
]
#: Who refuses on the administration screens and at a sign-in.
REFUSING = [
    *(
        ROOT / "truejoin/adapters/inbound/http/routes" / f"{n}.py"
        for n in ("keys", "users", "databases", "settings", "audit")
    ),
    *(
        ROOT / "truejoin/application" / f"{n}.py"
        for n in ("access_keys", "local_users", "databases", "settings_service")
    ),
    *(ROOT / "truejoin/domain/governance" / f"{n}.py" for n in ("keys", "users", "signin")),
    ROOT / "truejoin/domain/gateway/managed.py",
]
SIGNING_IN = [
    *(
        ROOT / "truejoin/adapters/inbound/http" / f"{n}.py"
        for n in ("auth", "sessions", "ldap", "oidc")
    ),
    ROOT / "truejoin/adapters/inbound/http/console/__init__.py",
]
#: Words that are put into a sentence, not written as one: the pattern's titles, the grains.
WORDS_ONLY = {"Rows", "Documents", "Average per document"} | {
    "day", "week", "month", "quarter", "year",
}  # fmt: skip


def as_regex(template: str) -> re.Pattern[str]:
    return re.compile(re.sub(r"\\\{\d+\\\}", "(.+?)", re.escape(template)), re.S)


#: Words of the server's sentences; none of them is a name in the test's database.
ENGLISH = re.compile(r"\b(by|per|in|of|total|rows|the|not|from|to|number|values)\b", re.I)


def said(text: str, about: str = "") -> str:
    """As the console's own ``said`` reads it (i18n.js): the first template that fits."""
    for template, turkish in SAID[about].items():
        if found := as_regex(template).fullmatch(text):
            parts = found.groups()
            if about == "menu":
                parts = tuple(", ".join(said(p, about) for p in g.split(", ")) for g in parts)
            return re.sub(r"\{(\d+)\}", lambda n, parts=parts: parts[int(n[1])], turkish)
    return text


def written() -> list[re.Pattern[str]]:
    """Every string the code writes, a name or figure in it being anything."""
    found = []
    for source in [*SOURCES, *REFUSING, *SIGNING_IN]:
        for node in ast.walk(ast.parse(source.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                parts = [re.escape(node.value)]
            elif isinstance(node, ast.JoinedStr):
                parts = [
                    re.escape(str(p.value)) if isinstance(p, ast.Constant) else "(.*)"
                    for p in node.values
                ]
            else:
                continue
            # "{name} {label}" says nothing of its own: it would vouch for any template.
            if sum(map(str.isalpha, "".join(p for p in parts if p != "(.*)"))) >= 2:
                found.append(re.compile("".join(parts), re.S))
    return found


def test_every_template_is_a_sentence_the_code_writes() -> None:
    sentences = written()
    unwritten = [
        template
        for words in SAID.values()
        for template in words
        # A formula comes with its reason in brackets, a sentence of its own.
        if (own := re.sub(r"^\{0\} \((adds .*)\)$", r"\1", template)) not in WORDS_ONLY
        and not any(s.fullmatch(own) for s in sentences)
    ]
    assert unwritten == []


def test_every_refusal_of_the_administration_screens_has_its_turkish() -> None:
    """What is raised, or answered as ``detail``: a new one without Turkish fails here."""
    unsaid = set()
    for source in REFUSING:
        for node in ast.walk(ast.parse(source.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Raise) and isinstance(node.exc, ast.Call):
                texts = [*node.exc.args, *(k.value for k in node.exc.keywords if k.arg == "detail")]
            elif isinstance(node, ast.Dict):
                texts = [
                    value
                    for key, value in zip(node.keys, node.values, strict=True)
                    if isinstance(key, ast.Constant) and key.value == "detail"
                ]
            else:
                continue
            for text in texts:
                parts = text.values if isinstance(text, ast.JoinedStr) else [text]
                line = "".join(
                    str(p.value) if isinstance(p, ast.Constant) else "NAME" for p in parts
                )
                if line != "NAME" and said(line, "refusal") == line:
                    unsaid.add(f"{source.name}: {line}")
    # Answered after a password change, and never shown: the console says it itself.
    assert unsaid == {
        "users.py: Every sign-in with the old password has ended, this one too: sign in again."
    }


def test_the_turkish_puts_back_every_name_and_figure() -> None:
    for words in SAID.values():
        for english, turkish in words.items():
            assert set(re.findall(r"\{\d+\}", english)) == set(re.findall(r"\{\d+\}", turkish)), (
                english
            )


def test_every_badge_has_its_turkish() -> None:
    assert set(BADGES) == {*get_args(EvidenceSource), *get_args(Outcome)}


@pytest.mark.parametrize("measure", [0, 1])
def test_every_sentence_of_a_walk_has_its_turkish(tmp_path: Path, measure: int) -> None:
    unsaid: set[str] = set()

    def check(text: str, about: str = "") -> None:
        turkish = said(text, about)
        if text and (turkish == text or ENGLISH.search(turkish)):
            unsaid.add(f"{text} -> {turkish}")

    def question(q: dict[str, Any]) -> None:
        check(q["ask"])
        for note in q["notes"]:
            check(note, q["about"])
        for choice in q["choices"]:
            for part in choice["effect"].split("; "):
                check(part)
            if q["about"] == "currency" and not choice["label"].isupper():
                check(choice["label"], "currency")
            if q["about"] == "menu":
                check(choice["label"], "menu")
                check(choice["group"], "menu")

    console = Console(tmp_path)
    survey = console.step([]).json()["survey"]
    _, done = console.walk({"rows": [0], "measure": [measure]})
    for candidate in survey["candidates"]:
        for reason in candidate["reasons"]:
            check(reason)
    for note in [*survey["notes"], *done["notes"]]:
        check(note)
    for asked in done["asked"]:
        question(asked["question"])
    for result in done["checks"]:
        check(result["message"])
    assert unsaid == set()
