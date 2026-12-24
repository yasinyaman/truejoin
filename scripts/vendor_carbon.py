"""Bring Carbon into the console: its web components, and the pictograms flows are drawn with.

    python scripts/vendor_carbon.py truejoin/adapters/inbound/http/console/vendor/carbon \
        ui-shell button text-input textarea select checkbox radio-button tag notification modal toggle

fetches component entry bundles and every chunk they import, into one directory. The console
loads the entries from /ui/vendor/carbon/<entry>.min.js; the chunks are what they import.
Remove the old files first when changing the version.

    npm pack @carbon/icons@11.94.0 && mkdir icons && tar -xzf carbon-icons-11.94.0.tgz -C icons
    uv run --frozen python scripts/vendor_carbon.py --icons icons/package \
        truejoin/adapters/inbound/http/console/vendor/icons

copies from an unpacked ``@carbon/icons`` the file of each name in ``domain/flows/icons.py``
(``svg/32``) and the licence, and writes ``pictograms.js``, the shapes in them as data: the
console's content policy loads no image, and a screen puts no markup into a page.
"""

import json
import re
import shutil
import sys
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

#: The version the console is drawn with; another is refused, so that the README stays true.
ICONS_VERSION = "11.94.0"
#: What a pictogram is made of. Anything else in a file (a style, a script, a link) is refused.
SHAPES = {"path", "circle"}
GEOMETRY = {"d", "cx", "cy", "r", "transform"}


def shapes(file: Path) -> list[list[object]]:
    """The shapes of one pictogram: ``[tag, attributes]`` each, in the file's order."""
    root = ET.parse(file).getroot()
    if root.get("viewBox") != "0 0 32 32":
        raise SystemExit(f"{file.name}: not drawn on 32 by 32")
    found: list[list[object]] = []
    for node in root:
        tag = node.tag.split("}")[-1]
        if tag not in SHAPES or len(node):
            raise SystemExit(f"{file.name}: holds a <{tag}>, which is not drawn")
        found.append([tag, {k: v for k, v in node.attrib.items() if k in GEOMETRY}])
    return found


def icons(package: Path, out: Path) -> None:
    from truejoin.domain.flows.icons import ICONS

    version = json.loads((package / "package.json").read_text(encoding="utf-8"))["version"]
    if version != ICONS_VERSION:
        raise SystemExit(f"@carbon/icons {version}, not {ICONS_VERSION}")
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    shutil.copyfile(package / "LICENSE", out / "LICENSE")
    for name in ICONS:
        shutil.copyfile(package / "svg" / "32" / f"{name}.svg", out / f"{name}.svg")
    drawn = {name: shapes(out / f"{name}.svg") for name in ICONS}
    lines = ",\n".join(f"  {json.dumps(name)}: {json.dumps(drawn[name])}" for name in ICONS)
    (out / "pictograms.js").write_text(
        '"use strict";\n'
        f"// The shapes of @carbon/icons {ICONS_VERSION} (Apache-2.0, LICENSE beside this file) that a flow\n"
        "// may be drawn with, each from the .svg of its name. Written by scripts/vendor_carbon.py.\n"
        f"const PICTOGRAMS = {{\n{lines},\n}};\n",
        encoding="utf-8",
    )
    print(len(ICONS), "pictograms", sum(f.stat().st_size for f in out.iterdir()), "bytes")


if sys.argv[1:2] == ["--icons"]:
    icons(Path(sys.argv[2]), Path(sys.argv[3]))
    raise SystemExit

BASE = "https://1.www.s81c.com/common/carbon/web-components/version/v2.66.0/"
out = Path(sys.argv[1])
entries = sys.argv[2:]
out.mkdir(parents=True, exist_ok=True)
IMPORT = re.compile(r"""(?:from|import)\s*\(?\s*["'](\./[^"']+\.js)["']""")
todo, seen = [f"{e}.min.js" for e in entries], set()
while todo:
    name = todo.pop()
    if name in seen:
        continue
    seen.add(name)
    with urllib.request.urlopen(BASE + name, timeout=30) as r:
        text = r.read().decode("utf-8")
    (out / name).write_text(text, encoding="utf-8")
    todo += [m[2:] for m in IMPORT.findall(text) if m[2:] not in seen]
print(len(seen), "files", sum((out / n).stat().st_size for n in seen), "bytes")
