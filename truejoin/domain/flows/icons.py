"""The pictograms a flow's stages and places may be drawn with, by name.

The names are those of Carbon's icons (``@carbon/icons`` 11.94.0, Apache-2.0), each a file of
its ``svg/32``: what draws a flow holds the files, and this module only the names. A name that
is taken off makes every kept flow that uses it one that cannot be read, so names are added
and none is removed. The guide lists the same (``docs/docs/flows.md``, "Pictograms").
"""

from __future__ import annotations

#: In alphabetical order, each once.
ICONS: tuple[str, ...] = (
    "anchor",
    "box",
    "building",
    "calendar",
    "chart--line",
    "checkmark--outline",
    "close--outline",
    "customer",
    "delivery-truck",
    "document",
    "email",
    "enterprise",
    "group",
    "headset",
    "industry",
    "inventory-management",
    "location",
    "money",
    "package",
    "phone",
    "plane",
    "receipt",
    "return",
    "shopping--cart",
    "store",
    "task",
    "time",
    "tools",
    "user",
    "van",
    "wallet",
    "warning--alt",
)
