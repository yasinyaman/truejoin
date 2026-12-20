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
    #: What choosing it does, in figures, for the person deciding.
    effect: str = ""
    #: For a question about a column's values: the value this choice stands for.
    value: Any = None
    #: For any other question: the roles it sets and, with them, the document's total.
    roles: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)
    header: Mapping[str, str] | None = None
    joins: tuple[Mapping[str, Any], ...] = ()
    #: Asked next when this choice is picked: which column, then which of its values.
    then: Question | None = None
    #: For a question about how tables hang together: (column, table, its key).
    link: tuple[str, str, str] | None = None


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


def follows(question: Question, picked: Sequence[int]) -> list[Question]:
    """The questions that picking ``picked`` leads to: one for each choice that has one."""
    if question.values_of is not None:
        return []
    return [further for index in picked if (further := question.choices[index].then) is not None]


def answered(profile: Profile, question: Question, picked: Sequence[int]) -> Profile:
    """``profile`` as it reads with ``picked`` of ``question``'s choices.

    Raises:
        ValueError: When nothing is picked, or more than one where one is asked for.
    """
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
    for join in choice.joins:
        if join not in data["joins"]:
            data["joins"].append(dict(join))
    return Profile.model_validate(data)
