"""A flow: where the objects of one database stand, stage by stage.

Discovery proposes one, a person certifies it, and figures are shown only from
a certified one. It names the one object it follows (what is counted, once,
wherever it stands), the other objects and how each reaches the followed one,
and the stages in the order an object passes through them, each with the place
the moment of entering it is read from. The moves between stages are not
written: they are worked out from the data.

Its conditions and measures are SQL of the source database's dialect. This
module does not parse them (the domain may not import a parser): an expression
that is no scalar over its own table is refused by what writes the SQL. What
is held here is the flow's shape, and what in it is the **definition** (what
the figures are read from) as against its narration (titles, reasons,
evidence, where a stage is drawn, which dashboard it opens, the name of the
preset its rules came from). As with a
profile, a certification is of a definition: change what is read and the flow
is a draft again; move a stage on the screen and it is not.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, model_validator

from truejoin.domain.catalog.localized import LocalizedText

# The profile's own rule for spacing, so the two kinds of certification agree on it.
from truejoin.domain.dashboards.profile import (
    Certification,
    Dialect,
    Evidence,
    Status,
    even_spacing,
)
from truejoin.domain.flows.clock import SAYS_CLOCK, FlowClock
from truejoin.domain.flows.icons import ICONS
from truejoin.domain.flows.presets import is_preset_name, no_name
from truejoin.domain.flows.rules import (
    DEFAULTS,
    Rules,
    RulesError,
    counted_by,
    not_default,
    quoted,
    said_rules,
)

FLOW_FORMAT = "truejoin-flow/0"

#: Where the moment of entering a stage is read from: a date of the followed
#: object, a date of another object, a log of changes, or nowhere (only
#: today's state is kept).
StageKind = Literal["milestones", "chain", "history", "snapshots"]

#: What a flow's figures are given by: its stages, or the places they are gathered into.
View = Literal["stage", "place"]

#: The fields each kind of stage is read from; it takes no others.
_FIELDS: dict[StageKind, tuple[str, ...]] = {
    "milestones": ("at",),
    "chain": ("at",),
    "history": ("log", "becomes"),
    "snapshots": ("where",),
}
_NAME = re.compile(r"[a-z][a-z0-9_]*")


class FlowError(ValueError):
    """A flow that does not hold together."""


def _short_evidence(value: Any) -> Any:
    """Let a file write ``evidence: human`` for ``evidence: {source: human}``."""
    return {"source": value} if isinstance(value, str) else value


def _short_text(value: Any) -> Any:
    """Let a file write ``title: {en: ...}`` for a ``LocalizedText``."""
    return {"texts": value} if isinstance(value, dict) and "texts" not in value else value


def _a_presets_name(value: Any) -> Any:
    if value is not None and not is_preset_name(value):
        raise ValueError(no_name(value))
    return value


Vouched = Annotated[Evidence, BeforeValidator(_short_evidence)]
Text = Annotated[LocalizedText, BeforeValidator(_short_text)]
#: Some of the counting rules' settings, each with one of its values.
SaidRules = Annotated[dict[str, str | int], BeforeValidator(said_rules)]
#: Columns of one table by the columns of another they equal.
Match = Annotated[dict[str, str], Field(min_length=1)]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class Condition(_Strict):
    """A condition on which rows of a table count, and the reason for it."""

    expr: str
    reason: Text = Field(default_factory=LocalizedText)
    evidence: Vouched = Field(default_factory=Evidence)


class FlowObject(_Strict):
    """Something that passes through the flow, or that moves what does: a table's rows that count.

    ``via`` holds its routes to the followed object, each a list of links
    walked one after another. A route is written and never guessed: the
    shortest one can be the wrong one, and two can both be right.
    """

    table: str = Field(min_length=1)
    key: str = Field(min_length=1)
    title: Text = Field(default_factory=LocalizedText)
    counts: list[Condition] = Field(default_factory=list)
    via: list[list[str]] = Field(default_factory=list)


class Through(_Strict):
    """A table between two objects: its columns that name the one, and the other.

    ``share`` is its column that says what a line weighs when a record is
    divided among the ones its lines lead to. Without it each line weighs 1.
    """

    table: str = Field(min_length=1)
    from_: Match = Field(alias="from")
    to: Match
    share: str | None = Field(default=None, min_length=1)


class Link(_Strict):
    """How two objects are tied: ``match`` maps a column of ``from`` to one of ``to``.

    Where a table of lines stands between them, ``through`` names it instead.
    Walked from its ``to`` end, the ``from`` rows that name a record are its
    lines, and ``share`` is their column that says what each weighs.
    """

    from_: str = Field(alias="from")
    to: str
    match: Match | None = None
    share: str | None = Field(default=None, min_length=1)
    through: Through | None = None
    evidence: Vouched = Field(default_factory=Evidence)


class Log(_Strict):
    """A table of changes: which object a row is about, when, and what a value was and became."""

    table: str = Field(min_length=1)
    of: str
    match: Match
    at: str = Field(min_length=1)
    old: str = Field(min_length=1)
    new: str = Field(min_length=1)
    counts: list[Condition] = Field(default_factory=list)


class Stage(_Strict):
    """What an object can stand in, and where the moment of entering it is read from.

    Stages that say the same ``place`` are one in the place view: an object enters it once,
    with the first of its stages it comes to, and going from one of them to another is no
    move there. One that says none is a place of its own, called by its id.
    """

    id: str
    object: str
    kind: StageKind
    title: Text = Field(default_factory=LocalizedText)
    #: ``milestones`` and ``chain``: the column of the object's table that holds the moment.
    at: str | None = Field(default=None, min_length=1)
    #: ``history``: the log, and the new value that means this stage.
    log: str | None = None
    becomes: str | None = None
    #: ``snapshots``: the condition that holds for an object standing here now.
    where: str | None = None
    place: str | None = None
    evidence: Vouched = Field(default_factory=Evidence)


class ObjectColumn(_Strict):
    """A column, and the object it belongs to."""

    object: str
    column: str = Field(min_length=1)


class FlowMeasure(_Strict):
    """What is added up over the objects in a stage, and the expression of its unit.

    Read from another object than the followed one, its documents count from a
    date on: the first of ``at`` that gives one.
    """

    object: str
    expr: str
    unit: str | None = None
    at: list[ObjectColumn] = Field(default_factory=list)
    title: Text = Field(default_factory=LocalizedText)


class Late(_Strict):
    """A stage entered after a date was entered late: the first of ``after`` that gives one."""

    stage: str
    after: list[ObjectColumn] = Field(min_length=1)
    evidence: Vouched = Field(default_factory=Evidence)


class Layout(_Strict):
    """Where each stage is drawn, and each place when the flow says any; and with what.

    Display and no part of the definition: a flow drawn otherwise stays certified.
    """

    positions: dict[str, tuple[float, float]] = Field(default_factory=dict)
    #: By the places' names, a stage that says none being one by its id.
    place_positions: dict[str, tuple[float, float]] = Field(default_factory=dict)
    #: A stage's id or a place's name, and its pictogram (``domain/flows/icons.py``).
    icons: dict[str, str] = Field(default_factory=dict)


class Drill(_Strict):
    """The profile whose dashboard a stage opens."""

    profile: str = Field(min_length=1)


class Flow(_Strict):
    """Where the objects of one schema stand, and how each stage is read."""

    format: str
    name: str = Field(min_length=1)
    dialect: Dialect
    title: Text = Field(default_factory=LocalizedText)
    follows: str
    #: The named rules ``rules`` is written over, looked up when the flow is certified.
    preset: Annotated[str | None, BeforeValidator(_a_presets_name)] = None
    #: What it is counted by where that is not the default (``domain/flows/rules.py``). A
    #: certified flow that says any, or names a preset, says them all.
    rules: SaidRules = Field(default_factory=dict)
    #: Whose days its days are, where that is not the clock its database keeps.
    clock: FlowClock | None = None
    objects: dict[str, FlowObject]
    links: dict[str, Link] = Field(default_factory=dict)
    logs: dict[str, Log] = Field(default_factory=dict)
    #: In the order an object passes through them: a date or another object's
    #: row only moves it forward in this order, and only a log moves it back.
    stages: list[Stage]
    #: The stage the flow is there to reach. What is written before it is on its way there;
    #: a return or a loss, which is not, is written after it.
    goal: str | None = None
    measures: dict[str, FlowMeasure] = Field(default_factory=dict)
    late: list[Late] = Field(default_factory=list)
    layout: Layout = Field(default_factory=Layout)
    drill: dict[str, Drill] = Field(default_factory=dict)
    certification: Certification | None = None

    @model_validator(mode="after")
    def _holds_together(self) -> Flow:
        if self.format != FLOW_FORMAT:
            raise FlowError(f"format: this reads {FLOW_FORMAT}, not '{self.format}'")
        ids = [stage.id for stage in self.stages]
        named: dict[str, list[str]] = {
            "objects": list(self.objects),
            "links": list(self.links),
            "logs": list(self.logs),
            "stages": ids,
            "measures": list(self.measures),
        }
        for place, names in named.items():
            for name in names:
                _named(place, name)
        self._object(self.follows, "follows")
        for name, one in self.objects.items():
            _written(f"objects.{name}.counts", *(condition.expr for condition in one.counts))
        self._check_links()
        for name, log in self.logs.items():
            self._object(log.of, f"logs.{name}")
            _written(f"logs.{name}.counts", *(condition.expr for condition in log.counts))
        if not self.stages:
            raise FlowError("a flow with no stages shows nothing")
        for stage in self.stages:
            if ids.count(stage.id) > 1:
                raise FlowError(f"stages: '{stage.id}' is used twice")
            self._check_stage(stage)
            if stage.place is not None:
                _named(f"stages.{stage.id}.place", stage.place)
                if stage.place in ids:
                    raise FlowError(
                        f"stages.{stage.id}.place: '{stage.place}' is the id of a stage, and "
                        "would be read as either"
                    )
        self._check_kinds()
        self._check_clock()
        self._check_goal(ids)
        self._check_routes()
        for name, measure in self.measures.items():
            self._object(measure.object, f"measures.{name}")
            _written(f"measures.{name}", measure.expr, measure.unit)
            self._check_moment(name, measure)
        for late in self.late:
            if late.stage not in ids:
                raise FlowError(f"late: no stage '{late.stage}'")
            if sum(other.stage == late.stage for other in self.late) > 1:
                raise FlowError(f"late.{late.stage}: written twice, and a stage has one share")
            for after in late.after:
                self._object(after.object, f"late.{late.stage}")
            if any(stage.id == late.stage and stage.kind == "snapshots" for stage in self.stages):
                raise FlowError(f"late.{late.stage}: snapshots have no moment to be late at")
        self._check_icons()
        return self

    def _check_clock(self) -> None:
        if self.clock is None:
            return
        if self.dialect not in SAYS_CLOCK:
            raise FlowError(
                f"clock: a flow written for {self.dialect} cannot say one yet, only one for "
                f"{', '.join(sorted(SAYS_CLOCK))}"
            )
        if all(stage.kind == "snapshots" for stage in self.stages):
            raise FlowError("clock: a flow of today's states reads no date")

    def _object(self, name: str, place: str) -> None:
        if name not in self.objects:
            raise FlowError(f"{place}: no object '{name}'")

    def _check_icons(self) -> None:
        for name, icon in self.layout.icons.items():
            if name not in self.drawn:
                raise FlowError(f"layout.icons: {quoted(name)} is no stage and no place")
            if icon not in ICONS:
                raise FlowError(
                    f"layout.icons.{name}: there is no pictogram {quoted(icon)}; the guide to "
                    'flows lists them (docs/docs/flows.md, "Pictograms")'
                )

    def _check_links(self) -> None:
        for name, link in self.links.items():
            place = f"links.{name}"
            self._object(link.from_, place)
            self._object(link.to, place)
            if link.from_ == link.to:
                raise FlowError(f"{place}: ties '{link.to}' to itself")
            if (link.match is None) == (link.through is None):
                raise FlowError(f"{place}: needs either match or through")
            if link.through is not None and link.share is not None:
                raise FlowError(f"{place}: the share of a line stands in through, with its table")

    def _check_stage(self, stage: Stage) -> None:
        place = f"stages.{stage.id}"
        self._object(stage.object, place)
        for field in ("at", "log", "becomes", "where"):
            given = getattr(stage, field) is not None
            if field in _FIELDS[stage.kind] and not given:
                raise FlowError(f"{place}: {stage.kind} needs {field}")
            if field not in _FIELDS[stage.kind] and given:
                raise FlowError(f"{place}: {stage.kind} takes no {field}")
        if stage.kind == "chain":
            if stage.object == self.follows:
                raise FlowError(
                    f"{place}: chain is a date of another object than '{self.follows}', "
                    "whose own dates are milestones"
                )
        elif stage.kind == "history":
            log = self.logs.get(stage.log or "")
            if log is None:
                raise FlowError(f"{place}: no log '{stage.log}'")
            if log.of != stage.object:
                raise FlowError(
                    f"{place}: log '{stage.log}' is about '{log.of}', not '{stage.object}'"
                )
        elif stage.object != self.follows:
            raise FlowError(
                f"{place}: {stage.kind} are read from the followed object, '{self.follows}', only"
            )
        _written(place, stage.where)

    def _check_moment(self, name: str, measure: FlowMeasure) -> None:
        """Every document a measure adds up has a moment it counts from.

        The followed object needs none: it is counted where it stands, and it
        stands somewhere from the moment it enters its first stage.
        """
        place = f"measures.{name}"
        if measure.object == self.follows:
            if measure.at:
                raise FlowError(
                    f"{place}: takes no at: '{self.follows}' is what is followed, and is there "
                    "from the moment it enters its first stage"
                )
            return
        if not measure.at:
            raise FlowError(
                f"{place}: '{measure.object}' is not the followed object: at must say "
                "which date its documents count from"
            )
        routes = [self._walk(measure.object, route) for route in self.objects[measure.object].via]
        for entry in measure.at:
            self._object(entry.object, f"{place}.at")
            if not all(entry.object in passed for passed in routes):
                raise FlowError(
                    f"{place}.at: '{entry.object}' is not on every route of '{measure.object}' "
                    f"to '{self.follows}'"
                )

    def _check_kinds(self) -> None:
        """A stage with no moment stands in a flow of its own.

        Beside one that has a moment, an object would stand in both at once.
        """
        today = [stage.id for stage in self.stages if stage.kind == "snapshots"]
        dated = [stage.id for stage in self.stages if stage.kind != "snapshots"]
        if today and dated:
            raise FlowError(
                f"stages.{today[0]}: snapshots stand in a flow of their own, not beside '{dated[0]}'"
            )

    def _check_goal(self, ids: list[str]) -> None:
        if self.goal is None:
            return
        if self.goal not in ids:
            raise FlowError(f"goal: no stage {quoted(self.goal)}")
        if any(stage.kind == "snapshots" for stage in self.stages):  # and so all of them
            raise FlowError(
                f"goal: snapshots keep no moment of entering a stage, so nothing reaches '{self.goal}'"
            )

    def _check_routes(self) -> None:
        needed = {
            self.follows,
            *(stage.object for stage in self.stages),
            *(measure.object for measure in self.measures.values()),
            *(after.object for late in self.late for after in late.after),
        }
        for name, one in self.objects.items():
            if name != self.follows and not one.via:
                raise FlowError(f"objects.{name}: no route to '{self.follows}'")
            for route in one.via:
                needed.update(self._walk(name, route)[1:])
        for name in self.objects:
            if name not in needed:
                raise FlowError(
                    f"objects.{name}: of no use: no stage, no route through it, "
                    "and no measure or late date reads it"
                )

    def _walk(self, name: str, route: list[str]) -> list[str]:
        """The objects a route passes, from ``name`` to the followed one."""
        place = f"objects.{name}.via"
        passed = [name]
        for step in route:
            link = self.links.get(step)
            if link is None:
                raise FlowError(f"{place}: no link '{step}'")
            if passed[-1] not in (link.from_, link.to):
                raise FlowError(f"{place}: '{step}' does not touch '{passed[-1]}'")
            reached = link.to if passed[-1] == link.from_ else link.from_
            if reached in passed:
                raise FlowError(f"{place}: a route comes back to '{reached}'")
            passed.append(reached)
        if passed[-1] != self.follows:
            raise FlowError(f"{place}: a route ends at '{passed[-1]}', not at '{self.follows}'")
        return passed

    @property
    def tables(self) -> tuple[str, ...]:
        """The tables it reads, the followed object's first, each once."""
        return tuple(
            dict.fromkeys(
                (
                    self.objects[self.follows].table,
                    *(one.table for one in self.objects.values()),
                    *(link.through.table for link in self.links.values() if link.through),
                    *(log.table for log in self.logs.values()),
                )
            )
        )

    @property
    def before_goal(self) -> tuple[str, ...]:
        """The stages written before its goal, in their order; none when it says no goal."""
        ids = self.stands_in("stage")
        return () if self.goal is None else ids[: ids.index(self.goal)]

    @property
    def says_places(self) -> bool:
        return any(stage.place is not None for stage in self.stages)

    @property
    def places(self) -> dict[str, tuple[str, ...]]:
        """Its places in the order of their first stages, each with the stages in it."""
        found: dict[str, tuple[str, ...]] = {}
        for stage in self.stages:
            place = stage.place or stage.id
            found[place] = (*found.get(place, ()), stage.id)
        return found

    @property
    def drawn(self) -> tuple[str, ...]:
        """What a pictogram can be given to: its stages, then its places, each name once."""
        return tuple(dict.fromkeys((*self.stands_in("stage"), *self.places)))

    def stands_in(self, by: View) -> tuple[str, ...]:
        """What an object stands in, in order: the stages, or the places."""
        return tuple(self.places) if by == "place" else tuple(stage.id for stage in self.stages)

    @property
    def definition(self) -> str:
        """A digest of what the flow's figures are read from.

        The stages are in it in their order, which is part of what they mean.
        The order a file happens to list the rest in is not, nor spacing
        outside a quoted value, nor the flow's name, titles, reasons,
        evidence, layout and drill. Of its rules, those that are not the
        default are, so that a flow that sets none has the digest it had
        before there were any; and so are the places its stages say, and its goal
        and its clock when it says one. The preset's name is not: it says where the
        rules came from, and stands in only while they were not looked up.
        """
        canonical: dict[str, Any] = {
            "dialect": self.dialect,
            "follows": self.follows,
            "objects": {
                name: [one.table, one.key, _conditions(one.counts), sorted(one.via)]
                for name, one in self.objects.items()
            },
            "links": {
                name: [link.from_, link.to, link.match, link.share, _through(link.through)]
                for name, link in self.links.items()
            },
            "logs": {
                name: [
                    log.table, log.of, log.match, log.at, log.old, log.new,
                    _conditions(log.counts),
                ]
                for name, log in self.logs.items()
            },
            "stages": [
                [
                    stage.id, stage.object, stage.kind, stage.at, stage.log, stage.becomes,
                    None if stage.where is None else even_spacing(stage.where),
                ]
                for stage in self.stages
            ],
            "measures": {
                name: [
                    measure.object, even_spacing(measure.expr),
                    None if measure.unit is None else even_spacing(measure.unit),
                    _in_turn(measure.at),
                ]
                for name, measure in self.measures.items()
            },
            "late": sorted([late.stage, _in_turn(late.after)] for late in self.late),
        }  # fmt: skip
        rules = not_default(self.rules)
        if rules:
            canonical["rules"] = rules
        if self._unlooked:
            canonical["preset"] = self.preset
        if self.says_places:
            canonical["places"] = {s.id: s.place for s in self.stages if s.place is not None}
        if self.goal is not None:
            canonical["goal"] = self.goal
        if self.clock is not None:
            canonical["clock"] = [self.clock.day, self.clock.columns]
        text = json.dumps(canonical, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()

    @property
    def dates(self) -> tuple[tuple[str, str], ...]:
        """Every column a moment is read from, with its table, each once."""
        table = {name: one.table for name, one in self.objects.items()}
        read = [(table[s.object], s.at) for s in self.stages if s.at is not None]
        read += [(self.logs[s.log].table, self.logs[s.log].at) for s in self.stages if s.log]
        said = [date for measure in self.measures.values() for date in measure.at]
        said += [date for late in self.late for date in late.after]
        return tuple(dict.fromkeys([*read, *((table[d.object], d.column) for d in said)]))

    @property
    def _unlooked(self) -> bool:
        """Whether it names a preset and does not say every rule itself."""
        return self.preset is not None and self.rules.keys() != DEFAULTS.keys()

    @property
    def counted_by(self) -> Rules:
        """The value of every setting.

        Raises:
            FlowError: Its preset has not been looked up (:meth:`resolved`).
        """
        if self._unlooked:
            raise FlowError(f"preset: '{self.preset}' has not been looked up")
        return counted_by(self.rules)

    def resolved(self, preset: Mapping[str, Any] | None = None) -> Flow:
        """This flow saying every rule: the defaults, then ``preset``'s, then its own.

        ``preset`` is what the preset it names sets; None when there is none of that
        name. A flow that names none and says no rule is left as it is.

        Raises:
            FlowError: There is no such preset, or it sets what no flow may.
        """
        if self.preset is None:
            if not self.rules:
                return self
            named: dict[str, str | int] = {}
        elif preset is None:
            raise FlowError(
                f"preset: there is no preset called '{self.preset}' here; write its rules under "
                "rules instead, and leave preset out"
            )
        else:
            try:
                named = said_rules(preset, f"preset '{self.preset}'")
            except RulesError as error:
                raise FlowError(str(error)) from None
        return self.model_copy(update={"rules": {**DEFAULTS, **named, **self.rules}})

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
    ) -> Flow:
        """This flow, certified by ``by`` as it reads now.

        Raises:
            FlowError: Its preset has not been looked up: what it counts by is not known.
        """
        _ = self.counted_by
        certification = Certification(
            by=by,
            at=at,
            definition=self.definition,
            questions_asked=questions_asked,
            accepted=tuple(sorted(set(accepted))),
        )
        return self.model_copy(update={"certification": certification})

    def as_draft(self) -> Flow:
        """This flow with no certification: how one from outside is taken in."""
        return self.model_copy(update={"certification": None})


def _named(place: str, name: str) -> None:
    # The whole of it: a `$` lets a line break follow.
    if not _NAME.fullmatch(name):
        raise FlowError(f"{place}: {quoted(name)} must be lower-case letters, digits and _")


def _written(place: str, *expressions: str | None) -> None:
    """Refuse an expression that is given and says nothing."""
    if any(expression is not None and not expression.strip() for expression in expressions):
        raise FlowError(f"{place}: an empty expression")


def _conditions(counts: list[Condition]) -> list[str]:
    """Conditions that all have to hold: their order says nothing."""
    return sorted(even_spacing(condition.expr) for condition in counts)


def _through(through: Through | None) -> list[Any] | None:
    if through is None:
        return None
    return [through.table, through.from_, through.to, through.share]


def _in_turn(dates: list[ObjectColumn]) -> list[list[str]]:
    """Dates tried one after another: their order is part of what they mean."""
    return [[date.object, date.column] for date in dates]
