"""What discovery could not settle, put as questions a person can answer.

A question is about one aspect of a draft (which rows count, which amount,
which date) and offers choices worked out from the data. Answering changes
the draft in a way written down beforehand: a choice carries the condition or
the expression it stands for, so nothing is typed and nothing is invented at
the moment of asking.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from truejoin.domain.dashboards.profile import Profile


def sql_literal(value: Any) -> str:
    """A value read from the database, written back as a literal.

    Raises:
        ValueError: For anything but a number or text: nothing else is ever
            compared with.
    """
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, (int, Decimal)):
        return str(value)
    if isinstance(value, float):
        return repr(value)
    if isinstance(value, str):
        if "\x00" in value or "\\" in value:
            raise ValueError("a value with a backslash or a NUL is not written into SQL")
        return "'" + value.replace("'", "''") + "'"
    raise ValueError(f"{type(value).__name__} is not written into SQL")


@dataclass(frozen=True, slots=True)
class Choice:
    label: str
    #: Where it stands in a long list: choices of one group follow each other.
    group: str = ""
    #: What choosing it does, in figures, for the person deciding.
    effect: str = ""
    #: For a question about a column's values: the value this choice stands for.
    value: Any = None
    #: For any other question: the roles it sets and, with them, the document's total.
    roles: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)
    header: Mapping[str, str] | None = None
    joins: tuple[Mapping[str, Any], ...] = ()
    #: The conditions it holds under: which rows count once it is picked.
    filters: tuple[Mapping[str, Any], ...] = ()
    #: Asked next when this choice is picked: which column, then which of its values.
    then: Question | None = None
    #: For a question about how tables hang together: (column, table, its key),
    #: and the table whose column it is.
    link: tuple[str, str, str] | None = None
    #: In the menu: the breakdown it reads.
    of: str | None = None
    #: In the menu: whether it is a chart. A filter is not.
    chart: bool = True


@dataclass(frozen=True, slots=True)
class Question:
    #: The aspect of the draft it settles: "rows", "measure" or "date".
    about: str
    ask: str
    choices: tuple[Choice, ...]
    #: Set for a question about which values of an expression count: several
    #: choices may be picked and become one condition.
    values_of: str | None = None
    #: The choice (or choices) the draft was built with, should nobody answer.
    assumed: tuple[int, ...] = (0,)
    #: Several choices may be picked, or none, without their being values.
    several: bool = False
    #: For a question about how tables hang together: the table whose columns it is about.
    table: str | None = None
    #: Set (to anything) on the question of which values take away from the total
    #: instead of adding to it; each of its choices names its column in ``of``.
    negates: str | None = None
    #: What is not among the choices, and why.
    notes: tuple[str, ...] = ()
    #: In the menu: what a model matching a person's words to it is told of the data.
    #: Names only, never a value read from a row.
    told: str = ""


def follows(question: Question, picked: Sequence[int]) -> list[Question]:
    """The questions that picking ``picked`` leads to: one for each choice that has one."""
    if question.values_of is not None:
        return []
    return [further for index in picked if (further := question.choices[index].then) is not None]


def afterwards(
    question: Question, picked: Sequence[int], so_far: Question | None = None
) -> Question | None:
    """What is asked last because of this answer, added to what ``so_far`` already asks.

    Where several values of a column count, some of them may take away from
    the total (a return beside a sale, a credit note beside an invoice). The
    data does not say so. It is asked once, for every such column together,
    after every other question, since it changes whatever the amount has by
    then become.
    """
    if question.values_of is None or question.about != "rows" or len(picked) < 2:
        return so_far
    column = question.values_of
    name = column.rsplit(".", 1)[-1].strip('"`[]')
    more = tuple(
        Choice(
            label=f"{name} {question.choices[index].label}",
            value=question.choices[index].value,
            of=column,
        )
        for index in picked
    )
    return Question(
        about="measure",
        ask="Do rows with any of these take away from the total (returns, credit notes)?",
        choices=(*(so_far.choices if so_far is not None else ()), *more),
        assumed=(),
        several=True,
        negates="",
    )


def _negated(profile: Profile, question: Question, picked: Sequence[int]) -> Profile:
    if not picked:
        return profile
    if any(i < 0 or i >= len(question.choices) for i in picked):
        raise ValueError("pick one of the choices offered")
    data = profile.model_dump(mode="json", exclude_none=True, exclude={"certification"})
    by_column: dict[str, list[str]] = {}
    for index in picked:
        choice = question.choices[index]
        by_column.setdefault(str(choice.of), []).append(sql_literal(choice.value))
    when = " OR ".join(
        f"{column} IN ({', '.join(literals)})" for column, literals in by_column.items()
    )

    def signed(expr: str) -> str:
        return f"CASE WHEN {when} THEN -({expr}) ELSE {expr} END"

    role = data["roles"]["measure_1"]
    role["expr"] = signed(role["expr"])
    role["evidence"] = {"source": "human", "note": question.ask}
    header = data.get("header")
    if header is not None:
        if all(column.startswith(f"{header['alias']}.") for column in by_column):
            header["total"] = signed(header["total"])
        else:
            # A line's own kind: the document's total no longer says what its lines come to.
            data.pop("header")
    return Profile.model_validate(data)


@dataclass(frozen=True, slots=True)
class Unanswered:
    """A part of what a person asked for that the dashboard does not show."""

    part: str
    #: One of ``matching.WHY``; empty where a word of it needs a definition.
    why: str = ""
    #: What has to be said before it can be answered.
    define: str = ""


@dataclass(frozen=True, slots=True)
class Answered:
    """An answer as it is kept with a profile: by what was said, not by its place."""

    about: str
    ask: str
    #: How many choices there were, to tell "every one of them" from "these".
    choices: int
    labels: tuple[str, ...]
    #: For the menu: what the person wrote they need, and what of it is not answered.
    need: str = ""
    unanswered: tuple[Unanswered, ...] = ()


def kept_answer(question: Question, picked: Sequence[int]) -> Answered:
    labels = tuple(question.choices[i].label for i in picked)
    return Answered(question.about, question.ask, len(question.choices), labels)


def picked_again(question: Question, given: Answered) -> list[int] | None:
    """``given`` as an answer to ``question``; None where it is not one: another question,
    a choice that is gone, or "all of them" where there are more now."""
    if (question.about, question.ask) != (given.about, given.ask):
        return None
    places = {choice.label: i for i, choice in enumerate(question.choices)}
    if any(label not in places for label in given.labels):
        return None
    if len(given.labels) == given.choices < len(question.choices):
        return None
    return sorted(places[label] for label in given.labels)


def answered(profile: Profile, question: Question, picked: Sequence[int]) -> Profile:
    """``profile`` as it reads with ``picked`` of ``question``'s choices.

    Raises:
        ValueError: When nothing is picked, or more than one where one is asked for.
    """
    if question.negates is not None:
        return _negated(profile, question, picked)
    if question.several and question.values_of is None:
        return profile  # which columns, or none: the questions that follow do the changing
    if not picked or any(i < 0 or i >= len(question.choices) for i in picked):
        raise ValueError("pick one of the choices offered")
    data = profile.model_dump(mode="json", exclude_none=True, exclude={"certification"})
    how = {"source": "human", "note": question.ask}

    if question.values_of is not None:
        values = [question.choices[i].value for i in picked]
        if len(values) == len(question.choices):
            return profile  # every value counts: no condition
        literals = ", ".join(sql_literal(value) for value in values)
        expr = (
            f"{question.values_of} = {literals}"
            if len(values) == 1
            else f"{question.values_of} IN ({literals})"
        )
        data.setdefault("filters", []).append({"expr": expr, "evidence": how})
        return Profile.model_validate(data)

    if len(picked) != 1:
        raise ValueError("this question takes one answer")
    choice = question.choices[picked[0]]
    if choice.then is not None:
        return profile  # the question that follows does the changing
    for name, role in choice.roles.items():
        kept = data["roles"].get(name, {})
        data["roles"][name] = {**kept, **role, "evidence": how}
    if choice.header is not None:
        data["header"] = dict(choice.header)
    for condition in choice.filters:
        held = data.setdefault("filters", [])
        if condition["expr"] not in [f["expr"] for f in held]:
            held.append({**condition, "evidence": how})
    for join in choice.joins:
        if join not in data["joins"]:
            data["joins"].append(dict(join))
    return Profile.model_validate(data)
