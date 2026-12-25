"""Puts figures beside a question's choices, so a person sees what each one does.

"Which states count?" is answered better next to "sale: 19 orders, 27,660.50"
than next to a list of words. Each figure is an aggregate the source works
out for the draft as it would read with that choice.
"""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from dataclasses import replace
from decimal import Decimal
from functools import partial
from typing import Any

from truejoin.domain.dashboards.identity import output_column
from truejoin.domain.dashboards.profile import Profile
from truejoin.domain.dashboards.questions import Choice, Question, answered, sql_literal
from truejoin.ports.database import SqlReader
from truejoin.ports.dataset_sql import DatasetSqlCompiler, DatasetSqlError

EFFECT_TIMEOUT_SECONDS = 30.0
_STATE = "tj_value"
#: What an amount may be in, as ISO writes them. shortcut: another one is written into the
#: profile's file (``unit: "'XYZ'"``), until a question can take words for an answer.
CURRENCIES = ("TRY", "USD", "EUR", "GBP", "CHF", "RUB", "AED", "SAR", "CNY", "JPY")


def currency_question(profile: Profile, lang: str) -> Question | None:
    """Which money the amount is, where no column says it; None where one does."""
    amount = profile.roles["measure_1"]
    if amount.unit:
        return None
    return Question(
        about="currency",
        ask=f"Which currency is {amount.title.get(lang) or amount.expr} in?",
        choices=(Choice("none, or leave it unsaid"), *(Choice(code) for code in CURRENCIES)),
        notes=("The database does not say it. It is shown beside the amounts.",),
    )


def with_currency(profile: Profile, question: Question, picked: Sequence[int]) -> Profile:
    """``profile`` with its amount in the currency ``picked`` names, as a person said it.

    What the amount itself rests on stays: only its unit is somebody's word.

    Raises:
        ValueError: When not one choice is picked.
    """
    if len(picked) != 1 or not 0 <= picked[0] < len(question.choices):
        raise ValueError("this question takes one answer")
    if picked[0] == 0:
        return profile
    code = question.choices[picked[0]].label
    amount = profile.roles["measure_1"]
    note = "; ".join(n for n in (amount.evidence.note, f"in {code}: said when asked") if n)
    said = amount.model_copy(
        update={
            "unit": sql_literal(code),
            "evidence": amount.evidence.model_copy(update={"note": note}),
        }
    )
    return profile.model_copy(update={"roles": {**profile.roles, "measure_1": said}})


def figure(value: Any) -> str:
    """A number as a person reads it: grouped, no more decimals than it has."""
    if value is None:
        return "-"
    number = Decimal(str(value))
    if number == number.to_integral():
        return f"{int(number):,}"
    return f"{number:,.2f}"


async def with_effects(
    compiler: DatasetSqlCompiler, source: SqlReader, profile: Profile, question: Question
) -> Question:
    """``question`` with what each choice comes to; unchanged where that cannot be worked out."""
    if any(choice.then is not None for choice in question.choices):
        return question  # which column: its choices say their values, the next question the figures
    try:
        if question.values_of is not None:
            effects = await _per_value(compiler, source, profile, question)
        else:
            effects = [
                await _as_answered(compiler, source, profile, question, i)
                for i in range(len(question.choices))
            ]
    except (DatasetSqlError, ValueError, TimeoutError):
        return question
    except Exception:  # the source refused: the question is still worth asking, bare
        return question
    return replace(
        question,
        choices=tuple(
            replace(choice, effect=effect or choice.effect)
            for choice, effect in zip(question.choices, effects, strict=True)
        ),
    )


async def _one(source: SqlReader, sql: str) -> list[dict[str, Any]]:
    rows = await asyncio.wait_for(source.execute_query(sql), EFFECT_TIMEOUT_SECONDS)
    return [{str(key).lower(): value for key, value in row.items()} for row in rows]


async def _per_value(
    compiler: DatasetSqlCompiler, source: SqlReader, profile: Profile, question: Question
) -> list[str]:
    assert question.values_of is not None
    quote = partial(output_column, profile.dialect)
    dataset = compiler.compile(profile, extra={_STATE: question.values_of})
    amount = f", SUM({quote('measure_1')}) AS m" if "measure_1" in profile.roles else ""
    rows = await _one(
        source,
        f"SELECT {quote(_STATE)} AS v, COUNT(*) AS n{amount} FROM ({dataset.sql}) q "
        f"GROUP BY {quote(_STATE)}",
    )
    found = {str(row["v"]): row for row in rows}
    effects = []
    for choice in question.choices:
        row = found.get(str(choice.value))
        if row is None:
            effects.append("no rows")
        else:
            came_to = f", comes to {figure(row['m'])}" if "m" in row else ""
            effects.append(f"{figure(row['n'])} rows{came_to}")
    return effects


async def _as_answered(
    compiler: DatasetSqlCompiler,
    source: SqlReader,
    profile: Profile,
    question: Question,
    index: int,
) -> str:
    tried = answered(profile, question, [index])
    quote = partial(output_column, tried.dialect)
    dataset = compiler.compile(tried)
    if question.about == "date" and "date" in tried.roles:
        (row,) = await _one(
            source,
            f"SELECT MIN({quote('date')}) AS lo, MAX({quote('date')}) AS hi FROM ({dataset.sql}) q",
        )
        return f"from {str(row['lo'])[:10]} to {str(row['hi'])[:10]}"
    if "measure_1" in tried.roles:
        (row,) = await _one(source, f"SELECT SUM({quote('measure_1')}) AS m FROM ({dataset.sql}) q")
        return f"comes to {figure(row['m'])}"
    return ""
