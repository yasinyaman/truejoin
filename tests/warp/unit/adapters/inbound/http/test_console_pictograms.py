"""The pictograms vendored for the console are the ones a flow may name (domain/flows/icons.py)."""

import json
import re
import xml.etree.ElementTree as ET

from tests.warp.unit.adapters.inbound.http.test_console_guide import CONSOLE
from truejoin.domain.flows.icons import ICONS

VENDORED = CONSOLE / "vendor" / "icons"


def _drawn() -> dict[str, list]:
    """The shapes the console draws with, read out of pictograms.js."""
    text = (VENDORED / "pictograms.js").read_text(encoding="utf-8")
    body = text[text.index("{") : text.rindex("}") + 1]
    return json.loads(re.sub(r",\s*}$", "}", body))


def test_the_pictograms_are_the_names_a_flow_may_give_both_ways():
    files = {file.stem for file in VENDORED.glob("*.svg")}
    assert files == set(ICONS)
    assert list(_drawn()) == list(ICONS)
    assert "Apache License" in (VENDORED / "LICENSE").read_text(encoding="utf-8")
    assert "| `icons/` |" in (CONSOLE / "vendor" / "README.md").read_text(encoding="utf-8")


def test_a_pictogram_is_drawn_from_its_file_and_holds_shapes_only():
    for name, shapes in _drawn().items():
        root = ET.fromstring((VENDORED / f"{name}.svg").read_text(encoding="utf-8"))
        assert [tag for tag, _ in shapes] == [node.tag.split("}")[-1] for node in root], name
        for (tag, said), node in zip(shapes, root, strict=True):
            assert tag in ("path", "circle") and said, name
            assert all(node.get(key) == value for key, value in said.items()), name
            # No style and no colour of its own: both come from the console's stylesheet.
            assert not set(said) - {"d", "cx", "cy", "r", "transform"}, name
