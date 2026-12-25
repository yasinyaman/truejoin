"""The statements of the kept flows written before anybody asks for them.

A service is made anew when the server starts and when a setting changes, and has written
nothing yet: whoever asked first waited for the SQL of every flow. This writes it as soon as
the server answers, and steps aside while somebody is asking the flows for something. It asks
no database. How it was tried: ``docs/plans/flows/spike/warm-start/``.
"""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager

from truejoin.application.flows.statements import Statements
from truejoin.domain.flows.flow import View
from truejoin.ports.flow_sql import FlowSqlError
from truejoin.ports.flow_store import StoredFlow

logger = logging.getLogger(__name__)

#: Seconds between two looks at whether somebody is still asking.
LOOK_AGAIN = 0.05


class Ahead:
    """One service's writing ahead. Touched on the server's loop alone."""

    def __init__(self, kept: Callable[[], Sequence[StoredFlow]], statements: Statements) -> None:
        self._kept = kept
        self._statements = statements
        self._asking = 0

    @contextmanager
    def asking(self) -> Iterator[None]:
        """Somebody asks the flows for something: nothing new is written ahead meanwhile."""
        self._asking += 1
        try:
            yield
        finally:
            self._asking -= 1

    async def _clear(self) -> None:
        while self._asking:
            await asyncio.sleep(LOOK_AGAIN)

    async def write(self) -> None:
        """Every kept flow's statements, once. What cannot be written is left to be told to
        whoever asks for it: nothing is raised but a cancellation."""
        try:
            await self._write()
        except Exception as error:  # noqa: BLE001 - nobody waits for this, and a read does it again
            logger.warning(
                "Flows: the statements were not written ahead (%s)", type(error).__name__
            )

    async def _write(self) -> None:
        await self._clear()
        start, wrote = time.perf_counter(), 0
        kept = await asyncio.to_thread(self._kept)
        # What a list asks of every flow comes before any flow's places.
        turns: list[tuple[StoredFlow, View]] = [(stored, "stage") for stored in kept]
        turns += [(stored, "place") for stored in kept if stored.flow.says_places]
        # No more than are kept: one more would drop the first.
        for stored, by in turns[: self._statements.most]:
            await self._clear()
            try:
                await self._statements.of(stored.flow, by)
            except FlowSqlError:
                continue
            wrote += 1
        if wrote:
            logger.info(
                "Flows: %d statements written ahead in %.1f s", wrote, time.perf_counter() - start
            )
