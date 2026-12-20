"""What a row's amount may be made of when no column keeps it."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Formula:
    """A price times a quantity, as an invoice line works it out.

    The quantity may be what is left after taking another column away (gross
    weight less the crate's), the product may be per so many units (a price per
    hundred litres), and a rate may come off it, kept as a fraction (0.05) or as
    a percentage (5). Only column names are held: the SQL is written by whoever
    quotes them.
    """

    price: str
    quantity: str
    less: str | None = None
    per: str | None = None
    rate: str | None = None
    percent: bool = False

    @property
    def columns(self) -> tuple[str, ...]:
        return tuple(
            name
            for name in (self.price, self.quantity, self.less, self.per, self.rate)
            if name is not None
        )

    @property
    def label(self) -> str:
        quantity = f"({self.quantity} − {self.less})" if self.less else self.quantity
        said = f"{self.price} × {quantity}"
        if self.per:
            said += f" ÷ {self.per}"
        if self.rate:
            said += f", less {self.rate}" + (" %" if self.percent else "")
        return said

    def sql(self, column: Callable[[str], str]) -> str:
        """The formula in SQL, each column as ``column`` writes it."""
        quantity = column(self.quantity)
        if self.less:
            quantity = f"({quantity} - COALESCE({column(self.less)}, 0))"
        said = f"{column(self.price)} * {quantity}"
        if self.per:
            said += f" / NULLIF({column(self.per)}, 0)"
        if self.rate:
            rate = f"COALESCE({column(self.rate)}, 0)"
            said += f" * (1 - {rate} / 100)" if self.percent else f" * (1 - {rate})"
        return said
