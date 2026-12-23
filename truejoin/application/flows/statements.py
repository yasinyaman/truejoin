"""The statements of the kept flows, written once for a definition.

Writing them is tenths of a second of work, and a kept flow is read again and again. What
is here belongs to one ``Flows`` service, which is made anew when a setting changes: nothing
outlives the service, its compiler or its dialects.
"""

from __future__ import annotations

import asyncio
import threading
from collections.abc import Iterable

from truejoin.domain.flows.flow import Flow, View
from truejoin.ports.flow_sql import CompiledFlow, FlowSqlCompiler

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
        #: Held while one is written, by a worker thread and never by the loop.
        self._writing = threading.Lock()

    def __len__(self) -> int:
        return len(self._made)

    async def of(self, flow: Flow, by: View = "stage") -> CompiledFlow:
        """The statements of ``flow`` in one view. One that says no place has only one.

        Raises:
            FlowSqlError: When it cannot be written; it is tried again next time.
        """
        key = _key(flow, by if flow.says_places else "stage")
        made = self._made.get(key)
        return made if made is not None else await asyncio.to_thread(self._write, key, flow)

    def _write(self, key: Key, flow: Flow) -> CompiledFlow:
        with self._writing:
            made = self._made.get(key)  # by another read, while this one waited
            if made is None:
                made = self._compiler.compile(flow, by=key[-1])
                while len(self._made) >= self._most:
                    del self._made[next(iter(self._made))]
                self._made[key] = made
            return made

    def keep_only(self, flows: Iterable[Flow]) -> None:
        """Forget the statements of every definition that is not among ``flows``."""
        views: tuple[View, ...] = ("stage", "place")
        keys = {_key(flow, by) for flow in flows for by in views}
        with self._writing:
            for gone in self._made.keys() - keys:
                del self._made[gone]


def _key(flow: Flow, by: View) -> Key:
    return flow.definition, flow.dialect, by
