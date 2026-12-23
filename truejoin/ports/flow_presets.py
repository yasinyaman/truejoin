"""Port: the presets a flow's definition may name, the package's and the firm's.

They are asked for when a flow is checked, when it is certified and when somebody lists
them, and not when one is read: what is certified holds the rules themselves.
"""

from typing import Protocol

from truejoin.domain.flows.presets import Presets


class FlowPresets(Protocol):
    def found(self) -> Presets:
        """Every preset there is **now**, and every file that gives none, with the reason.

        Reads files: a caller on the server's loop asks from a thread. Raises nothing for
        a file or a folder that cannot be read.
        """
        ...
