"""What a certification passed by: the rules it was counted by and the shares its checks went by.

A record of the certification, kept beside the flow and told to the audit trail. The flow says
its rules itself; the shares are a setting of the installation and are said nowhere else, and
raised they let a definition pass that would have been stopped.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from truejoin.domain.flows.checks import Shares
from truejoin.domain.flows.flow import Flow
from truejoin.domain.flows.presets import is_preset_name
from truejoin.domain.flows.rules import not_default, said_rules

_KEYS = {"preset", "rules", "shares"}
_SHARES = {"warn_share", "stop_share"}


@dataclass(frozen=True, slots=True)
class PassedBy:
    #: The preset the definition named, by its name only.
    preset: str | None
    #: The rules that are not the default, and no other.
    rules: Mapping[str, str | int]
    #: Kept also when they are the default, which another version may set otherwise.
    shares: Shares

    @classmethod
    def of(cls, flow: Flow, shares: Shares) -> PassedBy:
        """What a resolved ``flow`` passes by where its checks go by ``shares``."""
        return cls(flow.preset, not_default(flow.rules), shares)

    def written(self) -> dict[str, Any]:
        """As :func:`passed_in` reads it back."""
        return {
            "preset": self.preset,
            "rules": dict(self.rules),
            "shares": {
                "warn_share": float(self.shares.warn),
                "stop_share": float(self.shares.stop),
            },
        }


def passed_in(written: Any) -> PassedBy | None:
    """What :meth:`PassedBy.written` wrote; None for whatever else is there."""
    if not isinstance(written, Mapping) or written.keys() != _KEYS:
        return None
    preset, shares = written["preset"], written["shares"]
    if not isinstance(shares, Mapping) or shares.keys() != _SHARES:
        return None
    # By its type: True is 1 to Python.
    if not all(type(share) in (int, float) for share in shares.values()):
        return None
    if preset is not None and not is_preset_name(preset):
        return None
    try:
        return PassedBy(
            preset,
            not_default(said_rules(written["rules"])),
            Shares(Decimal(str(shares["warn_share"])), Decimal(str(shares["stop_share"]))),
        )
    except ValueError:
        return None
