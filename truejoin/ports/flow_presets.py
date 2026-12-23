"""Port: named sets of counting rules, for flow definitions to start from.

A definition may name one (``preset: production``) and write over it. It is looked up when
the flow is checked and when it is certified, and not again: what is certified holds the
rules themselves.
"""

from collections.abc import Mapping
from typing import Any, Protocol


class FlowPresets(Protocol):
    def rules_of(self, name: str) -> Mapping[str, Any] | None:
        """The rules the preset ``name`` sets; None when there is no such preset.

        As they are written: whoever asks holds them to the settings there are.
        """
        ...
