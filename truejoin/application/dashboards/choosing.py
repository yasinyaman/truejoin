"""A model picks from a list the data made: which links are right.

Where a database declares no foreign key and keys its tables by number, the
data can make a short list of the tables a column may point at; it cannot
pick from it (ADR 17). Those lists are put to a person. This module puts the
same lists to a model, so that whether a model picks as well as a person can
be measured before any of it is used in place of a person.

The model is given what the list itself shows: table names, column names and
kinds, how many rows a table has, the share of a table's rows a column
reaches. Nothing read from a row goes into the prompt. It answers with line
numbers; a number that is not on the list is dropped, and an answer that
cannot be read leaves the list as it was ticked.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from truejoin.domain.dashboards.questions import Question
from truejoin.domain.dashboards.table_profile import TableProfile
from truejoin.ports.text_generation import TextGenerator

#: The questions a model is given: those whose choices are links.
LINK_QUESTIONS = frozenset({"document", "links"})
#: Columns listed for one table in the prompt.
COLUMNS_SHOWN = 40
#: Tokens the model may answer with. A reasoning model's thinking counts against them:
#: qwen3.8-27b thought 7,786 on the Logo world, and at 400 answered nothing.
ANSWER_TOKENS = 16000

SYSTEM = (
    "You look at a relational database that declares no foreign keys and keys its "
    "tables by whole numbers. A small number is a key of every long table, so a column "
    "whose every value is a key of another table may point at it by chance. Judge from "
    "the names of the tables and columns which of the numbered lines are right. "
    "Pick only from the numbered lines. Answer with JSON and nothing else: "
    '{"picked": [line numbers], "why": "one short sentence"}.'
)
SEVERAL = (
    "Pick every line that is right, and none if none is. A column points at one table at most."
)
ONE = "Pick the one line that is right."


@dataclass(frozen=True)
class Picked:
    """What the model picked, as indexes into the question's choices."""

    picked: tuple[int, ...]
    #: Whether the model's answer could be read. When it could not, ``picked``
    #: is the list as it was ticked.
    read: bool
    #: The model's answer as it came, and the prompt it answered, to be looked at.
    said: str
    prompt: str


def answers(question: Question) -> bool:
    """Whether ``question`` is one a model is given."""
    return question.about in LINK_QUESTIONS and any(c.link for c in question.choices)


def prompt_for(
    question: Question, profiles: Mapping[str, TableProfile], subject: str | None = None
) -> str:
    """The prompt for ``question``: the tables it is about, the question, its lines."""
    tables: list[str] = []
    for name in (subject, question.table, *(c.of for c in question.choices)):
        if name and name not in tables:
            tables.append(name)
    for choice in question.choices:
        if choice.link and choice.link[1] not in tables:
            tables.append(choice.link[1])
    lines = ["Tables:"]
    for name in tables:
        profile = profiles.get(name)
        if profile is None:
            continue
        key = ", ".join(profile.primary_key) or "none"
        columns = ", ".join(
            f"{column.name} ({column.kind})" for column in profile.columns[:COLUMNS_SHOWN]
        )
        more = len(profile.columns) - COLUMNS_SHOWN
        lines.append(
            f"- {name}: {profile.rows} rows; key {key}; columns {columns}"
            + (f", and {more} more" if more > 0 else "")
        )
    lines += ["", question.ask, SEVERAL if question.several else ONE, "", "Lines:"]
    for number, choice in enumerate(question.choices, start=1):
        effect = f" ({choice.effect})" if choice.effect else ""
        lines.append(f"{number}. {choice.label}{effect}")
    return "\n".join(lines)


def read_answer(question: Question, said: str) -> tuple[int, ...] | None:
    """The line numbers in ``said`` as indexes, or None when it says none that can be read."""
    found = re.search(r"\{.*\}", said, re.DOTALL)
    numbers: object
    try:
        if found is not None:
            numbers = json.loads(found.group(0)).get("picked")
        else:
            numbers = json.loads(said.strip())
    except (ValueError, AttributeError):
        return None
    if isinstance(numbers, int):
        numbers = [numbers]
    if not isinstance(numbers, list):
        return None
    picked: list[int] = []
    for number in numbers:
        if isinstance(number, bool) or not isinstance(number, int | str):
            continue
        try:
            index = int(number) - 1
        except ValueError:
            continue
        if 0 <= index < len(question.choices) and index not in picked:
            picked.append(index)
    if not question.several:
        return tuple(picked[:1]) if picked else None
    return tuple(picked)


async def json_said(
    model: TextGenerator, prompt: str, system: str, temperature: float = 0.0
) -> str:
    """What ``model`` answers, asked for JSON; a server without a JSON mode is asked again without."""

    async def said(response_format: str | None) -> str:
        return await model.generate(
            prompt,
            system_prompt=system,
            temperature=temperature,
            max_tokens=ANSWER_TOKENS,
            response_format=response_format,
        )

    try:
        return await said("json")
    except Exception:
        return await said(None)


class ShortlistChooser:
    """Puts a list of links to a model and reads which it picks."""

    def __init__(self, model: TextGenerator, *, temperature: float = 0.0) -> None:
        self._model = model
        self._temperature = temperature

    async def choose(
        self,
        question: Question,
        profiles: Mapping[str, TableProfile],
        subject: str | None = None,
    ) -> Picked:
        """What the model picks of ``question``'s lines."""
        prompt = prompt_for(question, profiles, subject)
        try:
            said = await json_said(self._model, prompt, SYSTEM, self._temperature)
        except Exception as error:
            said = f"error: {type(error).__name__}: {error}"
        picked = read_answer(question, said)
        if picked is None:
            return Picked(tuple(question.assumed), False, said, prompt)
        return Picked(picked, True, said, prompt)


def kept_apart(picked: Sequence[int], question: Question) -> tuple[int, ...]:
    """``picked`` with one table per column: of two for the same column, the first listed."""
    seen: set[tuple[str | None, str]] = set()
    kept: list[int] = []
    for index in sorted(picked):
        choice = question.choices[index]
        if choice.link is None:
            kept.append(index)
            continue
        column = (choice.of, choice.link[0])
        if column not in seen:
            seen.add(column)
            kept.append(index)
    return tuple(kept)
