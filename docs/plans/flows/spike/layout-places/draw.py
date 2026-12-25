"""Draws a place view two ways, in the approved dashboard's manner, for the eye (L4).

    python3 docs/plans/flows/spike/layout-places/draw.py LAYOUT.json KEY OUT_DIR

``LAYOUT.json`` is what ``trial.py --fits`` wrote. Two sheets: the server's layout (rows and
lanes) with the moves routed (a skip is an arc above, a move to another lane runs along that
lane, a move back runs below, dashed), and dagre's with straight moves.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

W, H, PAD, LANE = 172.0, 100.0, 60.0, 120.0
CSS = """
svg{background:#1c1c1c;font-family:'IBM Plex Sans',system-ui,sans-serif}
.box{fill:#262626;stroke:#393939}.name{fill:#f4f4f4;font-size:14px;font-weight:600}
.stock{fill:#f4f4f4;font-size:30px}.band{fill:none;stroke:#6f6f6f;opacity:.75}
.back{fill:none;stroke:#78a9ff;stroke-dasharray:7 5}.n{fill:#f4f4f4;font-size:13px;font-weight:600;
paint-order:stroke;stroke:#1c1c1c;stroke-width:4px}.note{fill:#c6c6c6;font-size:13px}
"""


def sheet(title: str, graph: dict, at: dict[str, list[float]], routed: bool) -> str:
    order = graph["nodes"]
    low_y = min(p[1] for p in at.values())
    pos = {n: (PAD + p[0], 90 + PAD + p[1] - low_y) for n, p in at.items()}
    width = max(x for x, _ in pos.values()) + W + PAD
    height = max(y for _, y in pos.values()) + H + PAD + 70
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{width:.0f}" height="{height:.0f}"><style>{CSS}</style>',
           f'<text class="note" x="{PAD}" y="34">{title}</text>']  # fmt: skip
    into: dict[str, int] = {}
    for a, b in graph["moves"]:
        n = graph["objects"][f"{a}>{b}"]
        thick = n * 4 + 3
        (ax, ay), (bx, by) = pos[a], pos[b]
        back = order.index(a) > order.index(b)
        if not routed:
            if back:
                d = f"M{ax + W / 2},{ay + H} C{ax + W / 2},{ay + H + 70} {bx + W / 2},{by + H + 70} {bx + W / 2},{by + H}"
            else:
                d = f"M{ax + W},{ay + H / 2} L{bx},{by + H / 2}"
            lx, ly = (ax + W + bx) / 2, (ay + by + H) / 2 - thick / 2 - 6
        elif back:
            floor = max(ay, by) + H + 46
            d = f"M{ax + W * 0.35},{ay + H} C{ax + W * 0.35},{floor + 30} {bx + W * 0.5},{floor + 30} {bx + W * 0.5},{by + H}"
            lx, ly = (ax + bx + W) / 2, floor + 16
        elif ay == by and bx - ax <= 240:
            d = f"M{ax + W},{ay + H / 2} L{bx},{by + H / 2}"
            lx, ly = (ax + W + bx) / 2, ay + H / 2 - thick / 2 - 6
        elif ay == by:
            d = f"M{ax + W * 0.65},{ay} C{ax + W + 30},{ay - 110} {bx - 30},{by - 110} {bx + W * 0.35},{by}"
            lx, ly = (ax + bx + W) / 2, ay - 88
        else:  # to another lane: down out of the box, then along that lane into the box's side
            k = into.get(b, 0)
            into[b] = k + 1
            y = by + 22 + k * 22
            d = f"M{ax + W * 0.5},{ay + H} C{ax + W * 0.5},{y} {ax + W * 0.5 + 60},{y} {min(ax + W * 0.5 + 120, bx)},{y} L{bx},{y}"
            lx, ly = ax + W * 0.5 + 76, y - thick / 2 - 5
        out.append(f'<path class="{"back" if back else "band"}" d="{d}" stroke-width="{thick}"/>')
        out.append(f'<text class="n" x="{lx:.0f}" y="{ly:.0f}" text-anchor="middle">{n}</text>')
    for n in order:
        x, y = pos[n]
        out.append(f'<rect class="box" x="{x}" y="{y}" width="{W}" height="{H}"/>'
                   f'<text class="name" x="{x + 14}" y="{y + 28}">{n}</text>'
                   f'<text class="stock" x="{x + W - 14}" y="{y + H - 18}" text-anchor="end">{graph["stock"].get(n, 0)}</text>')  # fmt: skip
    out.append(
        f'<text class="note" x="{PAD}" y="{height - 22}">şerit: geçen nesne; kesikli mavi: geri dönen; kutudaki sayı: bekleyen</text></svg>'
    )
    return "\n".join(out)


def main() -> None:
    graphs = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    key, out = sys.argv[2], Path(sys.argv[3])
    graph = graphs[key]
    name = key.replace("/", "-")
    for way, routed, title in (
        ("Y1 (laid_out over places)", True, "sunucunun yerleşimi (Y1), geçişler yönlendirilmiş"),
        ("dagre", False, "dagre, geçişler düz"),
    ):
        path = out / f"{name}-{'server' if routed else 'dagre'}.svg"
        path.write_text(
            sheet(f"{key}: {title}", graph, graph[f"at {way}"], routed), encoding="utf-8"
        )
        print(path)


if __name__ == "__main__":
    main()
