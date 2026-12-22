"""Waiting for a source: what it answers, what it fails with, and what is given up."""

from __future__ import annotations

import asyncio
import gc

import pytest

from truejoin.application.flows.patience import in_time


async def test_an_answer_and_an_error_come_through() -> None:
    async def answer() -> int:
        return 7

    async def fail() -> int:
        raise ValueError("no")

    assert await in_time(answer(), 1) == 7
    with pytest.raises(ValueError, match="no"):
        await in_time(fail(), 1)


async def test_what_fails_after_it_was_given_up_is_not_logged(caplog) -> None:
    # The loop logs an error nobody looked at, and a driver's words may hold SQL.
    ended = asyncio.Event()

    async def late() -> None:
        try:
            await asyncio.Event().wait()
        finally:
            ended.set()
            raise RuntimeError("SELECT ... the row 4711")

    with pytest.raises(TimeoutError):
        await in_time(late(), 0.01)
    await ended.wait()
    await asyncio.sleep(0)
    gc.collect()
    assert caplog.text == ""


async def test_a_wait_that_is_cancelled_gives_up_what_it_waited_for() -> None:
    ended = asyncio.Event()

    async def asked() -> None:
        try:
            await asyncio.Event().wait()
        finally:
            ended.set()

    waiting = asyncio.create_task(in_time(asked(), 60))
    await asyncio.sleep(0.01)
    waiting.cancel()
    with pytest.raises(asyncio.CancelledError):
        await waiting
    await asyncio.wait_for(ended.wait(), 1)
