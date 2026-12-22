"""Waiting for a source no longer than one is willing to."""

from __future__ import annotations

import asyncio
from collections.abc import Coroutine
from typing import Any

#: What was given up and has not ended yet: a task nobody refers to may be collected.
_given_up: set[asyncio.Task[Any]] = set()


async def in_time[T](asked: Coroutine[Any, Any, T], seconds: float) -> T:
    """What ``asked`` returns, or a ``TimeoutError`` once ``seconds`` have passed.

    ``asyncio.wait_for`` cancels and then waits for the cancelled to end, which a
    driver on a connection that went silent does not do: asyncpg first tells the
    server that it gives up, and waits to be heard. Here it is cancelled and left to
    end by itself, as it does when its connection is closed.
    """
    task = asyncio.create_task(asked)
    try:
        await asyncio.wait({task}, timeout=seconds)
    finally:
        if not task.done():
            _given_up.add(task)
            task.add_done_callback(_ended)
            task.cancel()
    if not task.done():
        raise TimeoutError
    return task.result()


def _ended(task: asyncio.Task[Any]) -> None:
    _given_up.discard(task)
    if not task.cancelled():
        # Looked at, so that the loop does not log it: its words may hold SQL or a value.
        task.exception()
