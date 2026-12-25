"""A profile: how one database's tables play a pattern's roles.

Discovery proposes one, a person certifies it, and a dashboard is published
only from a certified one (ADR 16). It names the fact table, the joins from
it, the rows that count, and the expression behind each role, each with the
evidence it rests on.

Its expressions are SQL of the source database's dialect. This module does
not parse them: it holds the profile's shape, and what in it is the
**definition** (what the dashboard reads) as against its description (titles,
reasons, evidence). A certification is of a definition: change what is read
and the profile is a draft again; reword a title and it is not.
"""

from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from truejoin.domain.catalog.localized import LocalizedText
from truejoin.domain.dashboards.pattern import Drawn, Pattern, usable
from truejoin.domain.dashboards.plan import Plan

PROFILE_FORMAT = "truejoin-profile/0"

#: The source database's SQL dialect, by sqlglot's names.
Dialect = Literal["postgres", "mysql", "tsql", "oracle"]
JoinType = Literal["inner", "left"]
#: Where a part of a profile came from, strongest first (ADR 16); ``unstated``
#: is a part nobody vouched for, which is not the same as weak evidence.
EvidenceSource = Literal[
    "schema", "data", "catalog", "reconciliation", "history", "model", "human", "unstated"
]
Status = Literal["draft", "certified"]

_ALIAS = re.compile(r"^[a-z][a-z0-9_]*$")
_PATTERN_REF = re.compile(r"^[a-z][a-z0-9_]*@[0-9A-Za-z.\-+]+$")
_QUOTED = re.compile(r"('(?:[^']|'')*')")
_SPACE = re.compile(r"\s+")


class ProfileError(ValueError):
    """A profile that does not hold together, or does not fit the pattern."""


def _localized(data: Any, *fields: str) -> Any:
    """Let a file write ``title: {en: ...}`` for a ``LocalizedText``."""
    if isinstance(data, dict):
        for field in fields:
            value = data.get(field)
            if isinstance(value, dict) and "texts" not in value:
                data = {**data, field: {"texts": value}}
    return data


def even_spacing(expression: str) -> str:
    """An expression with its spacing evened out, outside string literals.

    Two spellings that differ only in spacing are one definition; a space
    inside a quoted value is part of the value and is kept.
    """
    parts = _QUOTED.split(expression)
    return "".join(
        part if index % 2 else _SPACE.sub(" ", part) for index, part in enumerate(parts)
    ).strip()


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Evidence(_Strict):
    """What a part of a profile rests on."""

    source: EvidenceSource = "unstated"
    confidence: float | None = Field(default=None, ge=0, le=1)
    note: str = ""


class Source(_Strict):
    """The fact table and the alias its expressions use for it."""

    alias: str
    table: str = Field(min_length=1)
    #: What to call it, for the dashboard's title.
    title: LocalizedText = Field(default_factory=LocalizedText)

    @model_validator(mode="before")
    @classmethod
    def _plain_texts(cls, data: Any) -> Any:
        return _localized(data, "title")


class Join(_Strict):
    """A table reached from one before it: ``match`` maps its column to ``alias.column``."""

    alias: str
    table: str = Field(min_length=1)
    match: dict[str, str] = Field(min_length=1)
    type: JoinType = "left"
    evidence: Evidence = Field(default_factory=Evidence)


class RowFilter(_Strict):
    """A condition on which rows count, the reason for it and what it leaves out."""

    expr: str
    reason: LocalizedText = Field(default_factory=LocalizedText)
    evidence: Evidence = Field(default_factory=Evidence)
    #: The share of the first measure this condition excludes, as last measured.
    excluded_share: float | None = Field(default=None, ge=0, le=1)

    @model_validator(mode="before")
    @classmethod
    def _plain_texts(cls, data: Any) -> Any:
        return _localized(data, "reason")


class BoundRole(_Strict):
    """The expression that plays one of the pattern's roles, and what to call it."""

    expr: str
    title: LocalizedText = Field(default_factory=LocalizedText)
    evidence: Evidence = Field(default_factory=Evidence)
    #: For a measure: the expression that says what one of it is counted in (a
    #: currency, a unit of measure). Rows of more than one unit cannot be added
    #: up; the check that says so needs to be told where the unit is.
    unit: str | None = None

    @model_validator(mode="before")
    @classmethod
    def _plain_texts(cls, data: Any) -> Any:
        return _localized(data, "title")


class Header(_Strict):
    """What the documents themselves say the first measure adds up to.

    Lines belong to a document (an order, an invoice) that carries its own
    total. ``total`` is that total per document, written over the joined table
    ``alias``; the lines must add up to it, which is how a wrong rate or a
    missing condition shows.
    """

    alias: str
    total: str


class Certification(_Strict):
    """Who certified which definition, when, and after how many questions."""

    by: str = Field(min_length=1)
    at: datetime
    definition: str
    questions_asked: int = Field(default=0, ge=0)
    #: Checks that said stop and were accepted, by name, by whoever certified.
    accepted: tuple[str, ...] = ()


class Profile(_Strict):
    """How the tables of one schema play the roles of one pattern."""

    format: str
    pattern: str
    dialect: Dialect
    fact: Source
    joins: list[Join] = Field(default_factory=list)
    filters: list[RowFilter] = Field(default_factory=list)
    roles: dict[str, BoundRole]
    header: Header | None = None
    #: What the dashboard shows of it; None = the pattern's own charts. It reads
    #: nothing the profile does not, so it is no part of the definition.
    plan: Plan | None = None
    certification: Certification | None = None

    @model_validator(mode="after")
    def _holds_together(self) -> Profile:
        if self.format != PROFILE_FORMAT:
            raise ProfileError(f"format: this reads {PROFILE_FORMAT}, not '{self.format}'")
        if not _PATTERN_REF.match(self.pattern):
            raise ProfileError(f"pattern: '{self.pattern}' must be name@version")
        seen: list[str] = []
        for alias in (self.fact.alias, *(join.alias for join in self.joins)):
            if not _ALIAS.match(alias):
                raise ProfileError(f"alias '{alias}' must be lower-case letters, digits and _")
            if alias in seen:
                raise ProfileError(f"alias '{alias}' is used twice")
            seen.append(alias)
        before = [self.fact.alias]
        for join in self.joins:
            for target in join.match.values():
                alias, dot, column = target.partition(".")
                if not dot or not column:
                    raise ProfileError(f"joins.{join.alias}.match: '{target}' must be alias.column")
                if alias not in before:
                    raise ProfileError(
                        f"joins.{join.alias}.match: '{alias}' is not a table before it"
                    )
            before.append(join.alias)
        if not self.roles:
            raise ProfileError("a profile with no roles reads nothing")
        for name, role in self.roles.items():
            if not role.expr.strip():
                raise ProfileError(f"roles.{name}: an empty expression")
        if any(not row_filter.expr.strip() for row_filter in self.filters):
            raise ProfileError("filters: an empty expression")
        if self.header is not None:
            if self.header.alias not in [join.alias for join in self.joins]:
                raise ProfileError(
                    f"header: '{self.header.alias}' is not a joined table of this profile"
                )
            if not self.header.total.strip():
                raise ProfileError("header: an empty expression")
        return self

    @property
    def aliases(self) -> tuple[str, ...]:
        return (self.fact.alias, *(join.alias for join in self.joins))

    @property
    def tables(self) -> tuple[str, ...]:
        """The tables it reads, the fact table first, each once."""
        return tuple(dict.fromkeys((self.fact.table, *(join.table for join in self.joins))))

    @property
    def definition(self) -> str:
        """A digest of what the profile reads: tables, joins, conditions, expressions.

        Titles, reasons and evidence are not in it, nor the order a file
        happens to list roles in, nor spacing outside a quoted value.
        """
        canonical: dict[str, Any] = {
            "pattern": self.pattern,
            "dialect": self.dialect,
            "fact": [self.fact.alias, self.fact.table],
            "joins": [
                [join.alias, join.table, join.type, sorted(join.match.items())]
                for join in self.joins
            ],
            "filters": sorted(even_spacing(row_filter.expr) for row_filter in self.filters),
            "roles": sorted((name, even_spacing(role.expr)) for name, role in self.roles.items()),
        }
        # Added only when present, so a profile certified before these existed
        # keeps the digest it was certified with.
        units = sorted((n, even_spacing(r.unit)) for n, r in self.roles.items() if r.unit)
        if units:
            canonical["units"] = units
        if self.header is not None:
            canonical["header"] = [self.header.alias, even_spacing(self.header.total)]
        text = json.dumps(canonical, ensure_ascii=False, separators=(",", ":"))
        return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()

    @property
    def digest(self) -> str:
        """Twelve characters of the definition, to show and to tell two apart."""
        return self.definition.rsplit(":", 1)[-1][:12]

    @property
    def status(self) -> Status:
        """``certified`` only while the certified definition is still this one."""
        certified = self.certification is not None and (
            self.certification.definition == self.definition
        )
        return "certified" if certified else "draft"

    def certify(
        self, *, by: str, at: datetime, questions_asked: int = 0, accepted: tuple[str, ...] = ()
    ) -> Profile:
        """This profile, certified by ``by`` as it reads now."""
        certification = Certification(
            by=by,
            at=at,
            definition=self.definition,
            questions_asked=questions_asked,
            accepted=tuple(sorted(set(accepted))),
        )
        return self.model_copy(update={"certification": certification})

    def as_draft(self) -> Profile:
        """This profile with no certification: how one from outside is taken in."""
        return self.model_copy(update={"certification": None})

    def called(self, name: str) -> Profile:
        """This profile, its dashboard called ``name`` (told apart by it, and titled)."""
        needs = self.plan.needs if self.plan else ()
        plan = Plan(name=name, needs=needs)
        return self.model_copy(update={"plan": plan if plan.name or needs else None})

    @property
    def plan_name(self) -> str:
        return self.plan.name if self.plan else ""

    def names(self, lang: str) -> dict[str, str]:
        """What to call each bound role in ``lang``; the role's own name when it has none."""
        return {name: role.title.get(lang) or name for name, role in self.roles.items()}

    def drawn(self, pattern: Pattern) -> Drawn:
        """What this profile can draw of ``pattern``.

        Raises:
            ProfileError: When it was made for another pattern.
            PatternError: When a required role is unbound, or a bound one is
                no role of the pattern.
        """
        if self.pattern != pattern.ref:
            raise ProfileError(f"this profile was made for {self.pattern}, not {pattern.ref}")
        return usable(pattern, self.roles)
