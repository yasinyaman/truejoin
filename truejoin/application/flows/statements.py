"""The statements of the kept flows, written once for a definition.

Writing them is tenths of a second of work, and a kept flow is read again and again. What
is here belongs to one ``Flows`` service, which is made anew when a setting changes: nothing
outlives the service, its compiler or its dialects.
"""

from __future__ import annotations

import asyncio
import threading
from collections.abc import Callable, Iterable

from truejoin.domain.flows.flow import Flow, View
from truejoin.ports.flow_sql import CompiledFlow, FlowSqlCompiler, HistoryRead

#: How many flows' statements one service keeps, each view of a flow by itself. An
#: installation has a handful of flows; one that has more than this writes the oldest again
#: when they are asked for.
STATEMENTS_KEPT = 100

#: A definition, by all of its digest and its dialect: the twelve characters people are shown
#: can be made to be the same for two. And which view of it.
Key = tuple[str, str, View]


class Statements:
    """Compiles a flow when nobody has yet, off the event loop, and keeps the result."""

    def __init__(self, compiler: FlowSqlCompiler, most: int = STATEMENTS_KEPT) -> None:
        self._compiler = compiler
        self._most = most
        self._made: dict[Key, CompiledFlow] = {}
        #: By how many moments too. Apart, and as many at the most: whoever asks for a history
        #: of one length after another writes no other flow's figures again.
        self._histories: dict[tuple[Key, int], HistoryRead] = {}
        #: Held while one is written, by a worker thread and never by the loop.
        self._writing = threading.Lock()

    def __len__(self) -> int:
        return len(self._made) + len(self._histories)

    async def of(self, flow: Flow, by: View = "stage") -> CompiledFlow:
        """The statements of ``flow`` in one view. One that says no place has only one.

        Raises:
            FlowSqlError: When it cannot be written; it is tried again next time.
        """
        key = _key(flow, _view(flow, by))
        return await self._kept(self._made, key, lambda: self._compiler.compile(flow, by=key[-1]))

    async def history(self, flow: Flow, count: int, by: View = "stage") -> HistoryRead:
        """The statement of a history of ``count`` moments, in one view.

        Raises:
            FlowSqlError: As :meth:`of`; or the flow has no history.
        """
        view = _view(flow, by)
        return await self._kept(
            self._histories,
            (_key(flow, view), count),
            lambda: self._compiler.history(flow, count, view),
        )

    async def _kept[K, V](self, made: dict[K, V], key: K, write: Callable[[], V]) -> V:
        found = made.get(key)
        return (
            found if found is not None else await asyncio.to_thread(self._write, made, key, write)
        )

    def _write[K, V](self, made: dict[K, V], key: K, write: Callable[[], V]) -> V:
        with self._writing:
            found = made.get(key)  # by another read, while this one waited
            if found is None:
                found = write()
                while len(made) >= self._most:
                    del made[next(iter(made))]
                made[key] = found
            return found

    def keep_only(self, flows: Iterable[Flow]) -> None:
        """Forget the statements of every definition that is not among ``flows``."""
        views: tuple[View, ...] = ("stage", "place")
        keys = {_key(flow, by) for flow in flows for by in views}
        with self._writing:
            for gone in self._made.keys() - keys:
                del self._made[gone]
            for past in [past for past in self._histories if past[0] not in keys]:
                del self._histories[past]


def _view(flow: Flow, by: View) -> View:
    return by if flow.says_places else "stage"


def _key(flow: Flow, by: View) -> Key:
    return flow.definition, flow.dialect, by
