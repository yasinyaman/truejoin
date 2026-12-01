"""Tracing port: spans of the built-in assistant's run, for whoever watches latency.

A span carries numbers and names a report can count by: how long, how many
tokens, which tool, how it ended. The rule is the audit trail's: never a
question, an answer, an argument, SQL or a value.

A parent is passed, never taken from where the code happens to be running: a
run is a generator that one thread starts and another may finish.
"""

from __future__ import annotations

from typing import Protocol

#: What an attribute may be: a number, a flag, or a short name the code itself chose.
Attribute = str | int | float | bool | None


class Span(Protocol):
    """One timed piece of work, open until it is ended."""

    def set(self, **attributes: Attribute) -> None:
        """Add attributes; one that is None is left out."""
        ...

    def end(self) -> None:
        """Close the span; closing it twice is harmless."""
        ...


class Tracer(Protocol):
    """Opens spans."""

    def start(self, name: str, parent: Span | None = None, **attributes: Attribute) -> Span:
        """Open a span under ``parent``, or as the start of a trace."""
        ...


class NullSpan:
    """A span nobody keeps."""

    def set(self, **attributes: Attribute) -> None:
        """Discard the attributes."""

    def end(self) -> None:
        """Nothing to close."""


class NullTracer:
    """Traces nothing (tracing is off).

    Beside the port, as the null audit sink is: no I/O, and the application
    needs a default without importing an adapter.
    """

    def start(self, name: str, parent: Span | None = None, **attributes: Attribute) -> Span:
        """A span that keeps nothing."""
        return NullSpan()
