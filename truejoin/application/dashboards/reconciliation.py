"""Settles the amount and the rows by making the lines add up to their documents.

A document says what its lines come to. That one fact, asked of the source in
a few aggregates, answers what no name would: which line amount is the one
the total is made of, which kind of line belongs to the total, which rows
carry no amount at all, and whether the same amount is kept in two
currencies and which way the rate goes.

What the data cannot say becomes a question with its choices ready: which
states of a document count, and which of two currencies is the company's.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from truejoin.application.dashboards.discovery import (
    DATE_FILLED,
    FactCandidate,
    dates_of,
    measures_of,
)
from truejoin.domain.dashboards.formulas import Formula
from truejoin.domain.dashboards.questions import Choice, Question, sql_literal
from truejoin.domain.dashboards.table_profile import ColumnProfile, TableProfile
from truejoin.ports.table_profiler import LinesAgainstDocuments, TableProfileError, TableProfiler

#: A line amount is the one a total is made of when they agree on this share of documents.
RECONCILED_SHARE = 0.95
#: A column tells kinds of rows apart when it has this few values.
FEW_KINDS = 8
#: A state column has at most this many different values per row that has one.
STATE_REPEATS = 0.75
#: How many columns are offered when which of them is the state has to be asked.
STATE_COLUMNS = 5
#: Columns tried at each step, so a wide table costs a bounded number of questions to the source.
COLUMNS_TRIED = 8
#: A currency is written as three capital letters the world over.
_CURRENCY = re.compile(r"^[A-Z]{3}$")

Column = Callable[[str, str], str]


@dataclass(slots=True)
class Settled:
    #: The line amount, as a column of the fact table, and the expression to publish.
    headline: str
    measure: str
    #: The document's total the lines add up to, as an expression; None when nothing does.
    total: str | None = None
    #: The quantity: the line column that, times a price, gives an amount.
    quantity: str | None = None
    #: What the amount is counted in, and the joins that expression needs.
    unit: str | None = None
    unit_joins: tuple[dict[str, Any], ...] = ()
    filters: list[dict[str, Any]] = field(default_factory=list)
    questions: list[Question] = field(default_factory=list)
    #: Aspects that stay open if the questions go unanswered.
    unsure: set[str] = field(default_factory=set)
    others: tuple[str, ...] = ()
    notes: list[str] = field(default_factory=list)


#: How many columns are tried as the factors of an amount that is not kept.
FACTORS_TRIED = 4
#: How many formulas beyond a plain product are tried against the documents' totals.
FORMULAS_TRIED = 60
#: A price per so many units.
_UNITS = frozenset({Decimal(10), Decimal(100), Decimal(1000)})


def _made_from(
    fact: TableProfile,
    housekeeping: frozenset[str],
    amounts: Sequence[str],
    link_column: str | None,
) -> tuple[list[Formula], list[Formula]]:
    """Products a row's amount may be: a decimal column times another number;
    that less a rate, kept as a fraction (between 0 and 1) or as a percentage
    (up to 100); per so many units (a column of 1, 10, 100 or 1000); and a
    quantity that is one column less another (gross weight less tare). Those
    offered as they are, and those offered only once the documents bear them out."""

    def number(value: object) -> Decimal:
        try:
            return Decimal(str(value))
        except (ArithmeticError, ValueError):
            return Decimal(0)

    def low(name: str) -> Decimal:
        return number(fact.column(name).minimum)

    def high(name: str) -> Decimal:
        return number(fact.column(name).maximum)

    pointing = {reference.column for reference in fact.references} | {link_column}
    rates = [name for name in amounts if low(name) >= 0 and high(name) <= 1]
    percents = [name for name in amounts if low(name) >= 0 and 1 < high(name) <= 100]
    decimals = [name for name in amounts if name not in rates][:FACTORS_TRIED]
    own = [
        c
        for c in fact.columns
        if c.kind == "integer"
        and c.name not in fact.primary_key
        and c.name not in pointing
        and c.name not in housekeeping
        and (c.distinct or 0) > 1
        and (c.filled_share(fact.rows_read) or 0) > 0.9
    ]
    # Maybe a price per so many units (1, 10, 100, 1000). A quantity up to 100 looks
    # the same, so these are tried as a quantity too, after the others.
    units = [
        c.name
        for c in own
        if number(c.minimum) >= 1 and number(c.maximum) in _UNITS and (c.distinct or 0) <= 4
    ][:2]
    # A quantity is often kept as a whole number: one that varies, is no key and
    # points nowhere that is known.
    whole = [*(c.name for c in own if c.name not in units), *units][:FACTORS_TRIED]
    first: list[Formula] = []
    further: list[Formula] = []
    seen: set[frozenset[str]] = set()
    # Two decimal columns are as likely two amounts (net and gross) as a price
    # and a quantity: they are offered as a product only beside a rate.
    beside = decimals if rates else ()
    for one in decimals:
        for other in (*whole, *beside):
            pair = frozenset((one, other))
            if other == one or pair in seen:
                continue
            seen.add(pair)
            # Of a quantity and a price, the quantity is the smaller number more often than not.
            price, quantity = sorted((one, other), key=lambda name: -abs(high(name)))
            first.append(Formula(price, quantity))
            first.extend(Formula(price, quantity, rate=rate) for rate in rates[:1])
    # Shapes that are offered only where the documents' totals bear them out: a
    # quantity up to 100 looks like a percentage, and a code like a unit.
    tried: set[frozenset[str]] = set()
    for one in decimals:
        for other in (*whole, *decimals):
            pair = frozenset((one, other))
            if other == one or pair in tried or pair <= set(percents):
                continue
            tried.add(pair)
            price, quantity = sorted((one, other), key=lambda name: -abs(high(name)))
            further.append(Formula(price, quantity))
            pers = [per for per in units if per not in pair]
            for per in pers:
                further.append(Formula(price, quantity, per=per))
            for rate in (r for r in percents if r not in pair):
                further.append(Formula(price, quantity, rate=rate, percent=True))
                further.extend(
                    Formula(price, quantity, per=per, rate=rate, percent=True) for per in pers
                )
    # What is weighed: a gross figure less one that never exceeds it.
    for gross in decimals:
        for tare in decimals:
            if tare == gross or tare in percents or high(tare) > high(gross):
                continue
            for price in decimals:
                if price in (gross, tare) or price in percents:
                    continue
                further.append(Formula(price, gross, less=tare))
                further.extend(
                    Formula(price, gross, less=tare, rate=rate, percent=True)
                    for rate in percents
                    if rate not in (gross, tare, price)
                )
    return first[:6], [f for f in further if f not in first][:FORMULAS_TRIED]


def _formula_choice(
    formula: Formula, column: Column, why: str = "", only: tuple[str, Any] | None = None
) -> Choice:
    """``only``: the column and its value the formula was borne out for; picking the
    choice keeps to those lines."""
    quantity = column("f", formula.quantity)
    if formula.less:
        quantity = f"({quantity} - COALESCE({column('f', formula.less)}, 0))"
    return Choice(
        label=f"{formula.label} ({why})" if why else formula.label,
        roles={
            "measure_1": {
                "expr": formula.sql(lambda name: column("f", name)),
                "title": {"en": "Amount"},
            },
            "measure_2": {"expr": quantity, "title": {"en": _titled(formula.quantity)}},
        },
        filters=(
            (
                {
                    "expr": f"{column('f', only[0])} = {sql_literal(only[1])}",
                    "reason": {"en": "Only these lines add up to their document's total"},
                },
            )
            if only is not None
            else ()
        ),
    )


def _titled(name: str) -> str:
    return name.replace("_", " ").strip().capitalize()


def _close(a: Decimal, b: Decimal) -> bool:
    return abs(a - b) <= max(Decimal("0.01"), abs(b) * Decimal("0.005"))


def _made_of(compared: LinesAgainstDocuments) -> dict[str, str]:
    """Each line amount that adds up to a total on nearly every document, with that total."""
    needed = math.ceil(RECONCILED_SHARE * compared.documents)
    found: dict[str, str] = {}
    for (amount, total), agreeing in compared.agreeing.items():
        if compared.documents and agreeing >= needed and amount not in found:
            found[amount] = total
    return found


def _groups(amounts: list[str], sums: Mapping[str, Decimal]) -> list[list[str]]:
    """Amounts that come to the same, together; the group that comes to the most first."""
    groups: list[list[str]] = []
    for amount in amounts:
        for group in groups:
            if _close(sums[amount], sums[group[0]]):
                group.append(amount)
                break
        else:
            groups.append([amount])
    groups.sort(key=lambda group: -abs(sums[group[0]]))
    return groups


def headline_of(made_of: list[str], sums: Mapping[str, Decimal]) -> tuple[str, bool, list[str]]:
    """Of the amounts that add up to a total: the one to show, whether that is
    certain, and the others."""
    # Net, tax and gross all add up to their own totals; net + tax = gross tells
    # them apart, and the larger part of the two is the net amount.
    for whole in made_of:
        for part in made_of:
            for other in made_of:
                if (
                    len({whole, part, other}) == 3
                    and _close(sums[part] + sums[other], sums[whole])
                    and sums[part] >= sums[other]
                ):
                    return part, True, [a for a in made_of if a != part]
    groups = _groups(made_of, sums)
    first = groups[0][0]
    return first, len(groups) == 1, [a for a in made_of if a != first]


def _kinds(table: TableProfile, skip: set[str]) -> list[ColumnProfile]:
    """Columns that tell a few kinds of rows apart."""
    rows = table.rows_read
    return [
        c
        for c in table.columns
        if c.kind in ("text", "integer")
        and not c.personal
        and c.name not in skip
        and c.name not in table.primary_key
        and 2 <= (c.distinct or 0) <= FEW_KINDS
        and (c.filled_share(rows) or 0) > DATE_FILLED
    ]


async def settle(
    profiler: TableProfiler,
    column: Column,
    profiles: Mapping[str, TableProfile],
    housekeeping: frozenset[str],
    fact: TableProfile,
    document: TableProfile | None,
    candidate: FactCandidate,
    alias_for_join: Callable[[], str],
) -> Settled:
    amounts = list(candidate.measures)
    link = candidate.document
    settled = Settled(headline=amounts[0], measure=column("f", amounts[0]))
    made_of: dict[str, str] = {}
    compared: LinesAgainstDocuments | None = None

    # -- the lines against their documents --------------------------------------
    if document is not None and link is not None:
        totals = list(measures_of(document, housekeeping))
        where = (fact.table, link.column, amounts, document.table, link.to_column, totals)
        try:
            compared = await profiler.lines_add_up(*where)
            made_of = _made_of(compared)
            if not made_of and compared.documents:
                only = await _kind_that_adds_up(profiler, fact, link.column, compared, where)
                if only is not None:
                    name, value = only
                    compared = await profiler.lines_add_up(*where, only=only)
                    made_of = _made_of(compared)
                    settled.filters.append(
                        {
                            "expr": f"{column('f', name)} = {sql_literal(value)}",
                            "reason": {"en": "Only these lines add up to their document's total"},
                            "evidence": {"source": "reconciliation"},
                        }
                    )
        except (TableProfileError, ValueError) as error:
            settled.notes.append(f"lines could not be compared with their documents: {error}")

    sure = False
    if made_of and compared is not None:
        settled.headline, sure, others = headline_of(list(made_of), compared.sums)
        settled.total = column("d", made_of[settled.headline])
        settled.others = tuple(others)
    elif compared is not None and compared.documents:
        # Nothing agrees: the amount that comes to the most is the likeliest money.
        settled.headline = max(amounts, key=lambda name: abs(compared.sums[name]))
        settled.notes.append("no line amount adds up to a total of its document")
    settled.measure = column("f", settled.headline)

    # -- the quantity: what, times a price, gives an amount -----------------------
    # A quantity adds up to a total of its document too (the order's number of
    # pieces), so what added up is not left out here: only the headline is, and
    # the same amount under another name (same least and greatest value).
    headline = fact.column(settled.headline)
    factors = [
        name
        for name in amounts
        if name != settled.headline
        and (fact.column(name).distinct or 0) >= 2
        and (fact.column(name).minimum, fact.column(name).maximum)
        != (headline.minimum, headline.maximum)
    ][: COLUMNS_TRIED * 2]
    if len(factors) >= 2:
        try:
            rows, products = await profiler.products_match(fact.table, factors, [settled.headline])
        except TableProfileError:
            rows, products = 0, {}

        def size(name: str) -> Decimal:
            return abs(Decimal(str(fact.column(name).maximum or 0)))

        order = {name: index for index, name in enumerate(amounts)}
        pairs = [
            # Of a quantity and a price, the quantity is the smaller number more often than not.
            (agreeing, min((one, other), key=size))
            for (one, other, _), agreeing in products.items()
            if rows and agreeing >= RECONCILED_SHARE * rows * 0.5
        ]
        if pairs:
            most = max(agreeing for agreeing, _ in pairs)
            # Among those that hold as often: one the document totals, then the first column.
            settled.quantity = min(
                (name for agreeing, name in pairs if agreeing == most),
                key=lambda name: (name not in settled.others, order[name]),
            )

    # -- an amount that is not kept ---------------------------------------------
    # No column adds up to a document's total and none is the product of two
    # others: the amount of a row may not be stored at all (a price, a quantity
    # and a discount are). What it is made of is asked, with what each comes to.
    if not made_of and settled.quantity is None:
        offered, tried_only = _made_from(fact, housekeeping, amounts, link.column if link else None)
        proven: list[tuple[Formula, str, tuple[str, Any] | None]] = []
        if document is not None and link is not None and compared is not None:
            proven = await _formulas_that_add_up(
                profiler, fact, housekeeping, link.column, document, link.to_column,
                [*offered, *tried_only], compared.documents, settled.notes,
            )  # fmt: skip
        sure_of = {formula for formula, _, _ in proven}
        made = [_formula_choice(f, column, why, only) for f, why, only in proven][:6]
        made += [_formula_choice(f, column) for f in offered if f not in sure_of]
        made = made[:6]
        if made:
            settled.questions.append(
                Question(
                    about="measure",
                    ask=(
                        f"No column of {fact.table} is shown to be the amount of a row. What is it?"
                    ),
                    choices=(
                        Choice(
                            label=settled.headline,
                            roles={"measure_1": {"expr": column("f", settled.headline)}},
                        ),
                        *made,
                    ),
                )
            )

    # -- rows that carry no amount ------------------------------------------------
    for marker in _markers(fact, housekeeping, link.column if link else None):
        try:
            rows, came_to = await profiler.amounts_where_filled(
                fact.table, marker.name, [settled.headline]
            )
        except TableProfileError:
            continue
        if rows and came_to[settled.headline] == 0:
            settled.filters.append(
                {
                    "expr": f"{column('f', marker.name)} IS NULL",
                    "reason": {"en": "Rows with a value here carry no amount"},
                    "evidence": {"source": "data"},
                }
            )
            break

    # -- one currency or several ---------------------------------------------------
    holder, holder_alias = (document, "d") if document is not None else (fact, "f")
    unit = await _unit(
        profiler, column, profiles, housekeeping, holder, holder_alias, alias_for_join
    )
    if unit is not None:
        settled.unit, settled.unit_joins, by, several = unit
        if not several:
            settled.notes.append("every row is in one currency")
        else:
            sure = False
            asked = await _two_currencies(profiler, column, settled, made_of, compared, holder)
            if asked is None:
                asked = await _a_rate(profiler, column, settled, made_of, holder, holder_alias, by)
            if asked is not None:
                settled.questions.append(asked)
            else:
                settled.notes.append("amounts are in several currencies and no rate was found")
    elif not sure and made_of and compared is not None:
        # Several amounts add up to totals of their own and they are not one
        # amount in two currencies: which of them is meant is a choice.
        heads = [group[0] for group in _groups(list(made_of), compared.sums)][:4]
        settled.questions.append(
            Question(
                about="measure",
                ask="Which of these amounts is the one to show?",
                choices=tuple(
                    Choice(
                        label=name,
                        effect=f"comes to {compared.sums[name].normalize():f}",
                        roles={"measure_1": {"expr": column("f", name)}},
                        header={"alias": "d", "total": column("d", made_of[name])},
                    )
                    for name in heads
                ),
            )
        )
    if not sure:
        settled.unsure.add("measure")

    # -- which states of a document count -----------------------------------------
    states = await _states(
        profiler, column, profiles, housekeeping, holder, holder_alias, settled.unit,
        lines=fact if document is not None else None,
        # Not the column that leads to the document, nor one a condition already fixes.
        skip=[
            *([link.column] if link is not None else []),
            *(
                c.name
                for c in fact.columns
                if any(column("f", c.name) in found["expr"] for found in settled.filters)
            ),
        ],
    )  # fmt: skip
    if states is not None:
        settled.questions.append(states)
        settled.unsure.add("rows")
    return settled


async def _kind_that_adds_up(
    profiler: TableProfiler,
    fact: TableProfile,
    link: str,
    compared: LinesAgainstDocuments,
    where: tuple[Any, ...],
) -> tuple[str, Any] | None:
    """A column and a value such that the lines with that value add up, when all lines do not."""
    lines, _, _, document, key, _ = where
    nearest = sorted(compared.agreeing.items(), key=lambda item: -item[1])[:3]
    for (amount, total), _ in nearest:
        for kind in _kinds(fact, {link})[:COLUMNS_TRIED]:
            try:
                by = await profiler.lines_add_up_by(
                    lines, link, amount, document, key, total, kind.name
                )
            except TableProfileError:
                continue
            for value, (documents, agreeing) in by.items():
                if (
                    value is not None
                    and documents >= compared.documents / 2
                    and agreeing >= math.ceil(RECONCILED_SHARE * documents)
                ):
                    return kind.name, value
    return None


async def _formulas_that_add_up(
    profiler: TableProfiler,
    fact: TableProfile,
    housekeeping: frozenset[str],
    link: str,
    document: TableProfile,
    key: str,
    formulas: list[Formula],
    documents: int,
    notes: list[str],
) -> list[tuple[Formula, str, tuple[str, Any] | None]]:
    """The formulas that, added up over each document's lines, give one of its
    totals on nearly every document: over all the lines, or else over the lines
    with one value of a column (the goods of an invoice, not its deposit lines),
    which comes back with them."""
    totals = list(measures_of(document, housekeeping))
    if not formulas or not totals:
        return []

    def agreeing(compared: LinesAgainstDocuments) -> list[Formula]:
        found = []
        for formula in formulas:
            told = [compared.telling.get((formula.label, total), (0, 0)) for total in totals]
            if any(n and agree >= math.ceil(RECONCILED_SHARE * n) for n, agree in told):
                found.append(formula)
        return found

    where = (fact.table, link, formulas, document.table, key, totals)
    try:
        over_all = agreeing(await profiler.formulas_add_up(*where))
    except (TableProfileError, ValueError) as error:
        notes.append(f"worked-out amounts could not be compared: {error}")
        return []
    if over_all:
        return [(formula, "adds up to its document's total", None) for formula in over_all]
    # Every value that bears a formula out is weighed: the one whose lines most
    # documents have wins (an invoice's goods, not the deposit some of them carry).
    best: tuple[int, str, Any, list[Formula]] | None = None
    for kind in _kinds(fact, {link})[:COLUMNS_TRIED]:
        try:
            by = await profiler.formulas_add_up_by(*where, kind.name)
        except (TableProfileError, ValueError):
            continue
        for value, compared in by.items():
            if value is None or compared.documents < documents / 2:
                continue
            found = agreeing(compared)
            if found and (best is None or compared.documents > best[0]):
                best = (compared.documents, kind.name, value, found)
    if best is not None:
        _, name, value, found = best
        why = f"adds up to its document's total over the lines where {name} is {value}"
        return [(formula, why, (name, value)) for formula in found]
    return []


def _markers(
    fact: TableProfile, housekeeping: frozenset[str], link: str | None
) -> list[ColumnProfile]:
    """Columns few rows fill: where a row is marked as something other than a line."""
    rows = fact.rows_read
    return [
        c
        for c in fact.columns
        if c.kind in ("text", "integer")
        and not c.personal
        and c.name not in housekeeping
        and c.name not in fact.primary_key
        and c.name != link
        and 0 < (c.filled_share(rows) or 0) < 0.5
    ][:COLUMNS_TRIED]


async def _codes(profiler: TableProfiler, table: str, name: str) -> bool:
    try:
        values = await profiler.values(table, name, 12)
    except TableProfileError:
        return False
    seen = [v.value for v in values if v.value is not None]
    return bool(seen) and all(isinstance(v, str) and _CURRENCY.match(v) for v in seen)


async def _unit(
    profiler: TableProfiler,
    column: Column,
    profiles: Mapping[str, TableProfile],
    housekeeping: frozenset[str],
    holder: TableProfile,
    alias: str,
    alias_for_join: Callable[[], str],
) -> tuple[str, tuple[dict[str, Any], ...], str, bool] | None:
    """The currency of a row: its expression, the joins it needs, the column of
    ``holder`` it hangs on, and whether the rows read have more than one."""
    rows = holder.rows_read
    pointing = {reference.column for reference in holder.references}
    tried = 0
    for candidate in holder.columns:
        if (
            candidate.kind != "text"
            or candidate.personal
            or candidate.name in pointing
            or candidate.name in housekeeping
            or not 1 <= (candidate.distinct or 0) <= 30
            or (candidate.filled_share(rows) or 0) <= DATE_FILLED
        ):
            continue
        tried += 1
        if tried > COLUMNS_TRIED * 2:
            break
        if await _codes(profiler, holder.table, candidate.name):
            return column(alias, candidate.name), (), candidate.name, (candidate.distinct or 0) > 1
    # ... or a table of currencies it points at.
    for reference in holder.references:
        target = profiles.get(reference.table)
        through = holder.column(reference.column)
        if target is None or reference.column in housekeeping or target.rows > 500:
            continue
        if (through.filled_share(rows) or 0) <= DATE_FILLED:
            continue
        for named in target.columns:
            if (
                named.kind != "text"
                or named.personal
                or (named.distinct_share(target.rows_read) or 0) < 1
            ):
                continue
            if await _codes(profiler, target.table, named.name):
                joined = alias_for_join()
                join = {
                    "alias": joined,
                    "table": target.table,
                    "match": {reference.to_column: column(alias, reference.column)},
                    "evidence": {"source": "schema", "note": "declared foreign key"},
                }
                return (
                    column(joined, named.name),
                    (join,),
                    reference.column,
                    (through.distinct or 0) > 1,
                )
            break  # one naming column per table is enough to look at
    return None


async def _two_currencies(
    profiler: TableProfiler,
    column: Column,
    settled: Settled,
    made_of: Mapping[str, str],
    compared: LinesAgainstDocuments | None,
    holder: TableProfile,
) -> Question | None:
    """The same amount kept twice, once per document's currency and once in the company's."""
    if compared is None or settled.headline not in made_of:
        return None
    mine = made_of[settled.headline]
    rates = [
        c.name
        for c in holder.columns
        if c.kind == "number" and c.name not in made_of.values() and (c.distinct or 0) > 1
    ][: COLUMNS_TRIED * 2]
    for other in [
        a for a in settled.others if not _close(compared.sums[a], compared.sums[settled.headline])
    ][:4]:
        try:
            related = await profiler.totals_related(holder.table, mine, made_of[other], rates)
        except TableProfileError:
            continue
        for rate, (differing, times, divided) in related.items():
            needed = math.ceil(RECONCILED_SHARE * differing)
            if differing and max(times, divided) >= needed:
                way = "times" if times >= needed else "divided by"
                return Question(
                    about="measure",
                    ask=(
                        f"{settled.headline} and {other} are the same amount in two currencies "
                        f"({other} is {settled.headline} {way} {rate}). Which is the company's?"
                    ),
                    choices=tuple(
                        Choice(
                            label=name,
                            effect=f"comes to {compared.sums[name].normalize():f}",
                            # The company's own currency is one currency: no unit to mix.
                            roles={"measure_1": {"expr": column("f", name), "unit": None}},
                            header={"alias": "d", "total": column("d", made_of[name])},
                        )
                        for name in (settled.headline, other)
                    ),
                )
    return None


async def _a_rate(
    profiler: TableProfiler,
    column: Column,
    settled: Settled,
    made_of: Mapping[str, str],
    holder: TableProfile,
    alias: str,
    by: str,
) -> Question | None:
    """A rate on the document: 1 for some currency, something else for another."""
    rates = [
        c.name
        for c in holder.columns
        if c.kind == "number" and c.name not in made_of.values() and (c.distinct or 0) > 1
    ][: COLUMNS_TRIED * 2]
    if not rates:
        return None
    try:
        ranges = await profiler.ranges_by(holder.table, by, rates)
    except TableProfileError:
        return None
    for rate in rates:
        spans = [span[rate] for _, (_, span) in ranges.items() if span[rate][0] is not None]
        ones = [s for s in spans if Decimal(str(s[0])) == 1 == Decimal(str(s[1]))]
        if not ones or len(ones) == len(spans):
            continue
        amount, safe = (
            column("f", settled.headline),
            f"COALESCE(NULLIF({column(alias, rate)}, 0), 1)",
        )
        total = settled.total

        def choice(label: str, expr: str, said: str | None, converted: bool = True) -> Choice:
            # Brought to the company's currency, an amount is in one currency.
            role = {"expr": expr, "unit": None} if converted else {"expr": expr}
            return Choice(
                label=label,
                roles={"measure_1": role},
                header={"alias": "d", "total": said} if said else None,
            )

        return Question(
            about="measure",
            ask=(
                f"Amounts are in several currencies and {rate} is 1 for some of them. "
                "How is an amount brought to the company's currency?"
            ),
            choices=(
                choice("leave it as it is", amount, total, converted=False),
                choice(
                    f"divide by {rate}",
                    f"{amount} / {safe}",
                    f"{total} / {safe}" if total else None,
                ),
                choice(
                    f"multiply by {rate}",
                    f"{amount} * {safe}",
                    f"{total} * {safe}" if total else None,
                ),
            ),
        )
    return None


async def _states(
    profiler: TableProfiler,
    column: Column,
    profiles: Mapping[str, TableProfile],
    housekeeping: frozenset[str],
    holder: TableProfile,
    alias: str,
    unit: str | None,
    lines: TableProfile | None = None,
    skip: Sequence[str] = (),
) -> Question | None:
    """The column that says what state a document is in, and its values to choose among.

    Which column: the one documents across this schema have in common. A
    schema names its state the same way on its orders, its invoices and its
    movements, whatever that name is.
    """
    documents = [
        p for p in profiles.values() if measures_of(p, housekeeping) and dates_of(p, housekeeping)
    ]
    shared = Counter(
        c.name
        for p in documents
        for c in p.columns
        if c.kind in ("text", "integer") and 2 <= (c.distinct or 0) <= FEW_KINDS
    )
    pointing = {reference.column for reference in holder.references}
    declared = any(reference.declared for reference in holder.references)
    # A state repeats: a column different on most rows is a number of the document.
    # Where the column is asked for, not taken, one that does not repeat in the
    # rows read is still listed, after those that do.
    kinds = [
        c
        for c in _kinds(holder, pointing)
        if (unit is None or column(alias, c.name) != unit)
        and ((c.distinct_share(holder.rows_read) or 1) <= STATE_REPEATS or not declared)
    ]
    if not kinds:
        return None
    order = {c.name: i for i, c in enumerate(holder.columns)}
    kinds.sort(
        key=lambda c: (
            (c.distinct_share(holder.rows_read) or 1) > STATE_REPEATS,
            -shared[c.name],
            order[c.name],
        )
    )
    about = await _asked_of(profiler, column, holder, alias, kinds[:STATE_COLUMNS])
    if not about:
        return None
    if declared:
        # Where the database says what points where, what is left is the state.
        return about[0][1]
    # Where it does not, a column with a few values may as well be a customer's
    # number as a state, and the lines may have a say of their own (a kind of
    # line, beside a cancelled document): which columns is asked, not taken.
    if lines is not None:
        taken = {reference.column for reference in lines.references} | set(skip)
        own = [
            c
            for c in _kinds(lines, taken)
            if (c.distinct_share(lines.rows_read) or 1) <= STATE_REPEATS
        ]
        about += await _asked_of(profiler, column, lines, "f", own[:STATE_COLUMNS])
    if len(about) == 1:
        return about[0][1]
    return Question(
        about="rows",
        ask="Which of these columns say whether a row counts?",
        choices=tuple(
            Choice(
                label=name,
                effect=f"values: {', '.join(c.label for c in question.choices[:6])}",
                then=question,
            )
            for name, question in about
        ),
        assumed=(),
        several=True,
    )


async def _asked_of(
    profiler: TableProfiler,
    column: Column,
    table: TableProfile,
    alias: str,
    kinds: Sequence[ColumnProfile],
) -> list[tuple[str, Question]]:
    """For each of ``kinds``: its name beside its table's, and the question of which values count."""
    about: list[tuple[str, Question]] = []
    for kind in kinds:
        try:
            values = await profiler.values(table.table, kind.name, FEW_KINDS)
        except TableProfileError:
            continue
        values = tuple(v for v in values if v.value is not None)
        if len(values) < 2:
            continue
        total = sum(v.rows for v in values)
        about.append(
            (
                f"{kind.name} of {table.table}",
                Question(
                    about="rows",
                    ask=f"Which values of {kind.name} count?",
                    choices=tuple(
                        Choice(
                            label=str(v.value), effect=f"{v.rows} of {total} rows", value=v.value
                        )
                        for v in values
                    ),
                    values_of=column(alias, kind.name),
                    assumed=tuple(range(len(values))),
                ),
            )
        )
    return about
