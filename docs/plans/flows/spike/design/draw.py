"""The flow screen as proposed (A2.0): node, edge, card, legend, drawn from what the routes answer.

    python3 docs/plans/flows/spike/design/draw.py OUT_DIR [CARBON_ICONS]

``CARBON_ICONS`` is an unpacked ``@carbon/icons`` (Apache-2.0; ``npm pack @carbon/icons``). The
repository does not carry it: with it one more sheet is drawn, the places with a pictogram each.

Reads ``data.json`` beside it (written by ``dump.py``: the answers of ``GET /flows/{name}`` and
``/metrics`` for the two sample worlds, nothing made up) and writes one HTML page a sheet. A
drawing of a proposal, not the screen: no code of the console is used but its fonts and colours.
"""

from __future__ import annotations

import html
import json
import sys
from pathlib import Path
from typing import Any

HERE = Path(__file__).parent
PLEX = (HERE / "../../../../../truejoin/adapters/inbound/http/console/vendor/plex").resolve()

# Carbon g10 and g100, by the names console.css gives them.
THEMES = {
    "light": dict(bg="#f4f4f4", panel="#ffffff", text="#161616", muted="#525252", line="#c6c6c6",
                  accent="#0f62fe", error="#da1e28", hover="#e8e8e8"),
    "dark": dict(bg="#161616", panel="#262626", text="#f4f4f4", muted="#c6c6c6", line="#525252",
                 accent="#78a9ff", error="#ff8389", hover="#333333"),
}  # fmt: skip

TR = {
    "tedarik": {"requested": "Talep", "approved": "Onay", "received": "Kabul", "stored": "Depo",
                "produced": "Üretim", "delivered": "Teslim", "returned": "İade"},
    "tedarik_places": {"vendor": "Satıcı", "warehouse": "Depo", "factory": "Fabrika",
                       "customer": "Müşteri", "returned": "İade"},
    "musteri": {"new": "Yeni", "open": "Açık", "quoted": "Teklif", "ordered": "Sipariş",
                "invoiced": "Fatura", "paid": "Ödeme", "lost": "Kayıp", "cancelled": "İptal"},
}  # fmt: skip
#: The pictogram of a place, by Carbon's own names.
ICONS = {"vendor": "delivery-truck", "warehouse": "inventory-management", "factory": "industry",
         "customer": "customer", "returned": "return"}  # fmt: skip
THING = {"tedarik": "sipariş", "tedarik_places": "sipariş", "musteri": "aday"}

SCALE, NODE_W, NODE_H, LEFT, TOP = 0.86, 108, 52, 28, 104
TOKEN = 1  # the objects one token stands for: the server says it, the legend writes it


def shown(figure: dict[str, Any] | None) -> str:
    """A figure as the screen writes it: the number, or that it is held back."""
    if figure is None:
        return "–"
    if figure.get("value") is None:
        return f"< {figure['below']}"
    value = figure["value"]
    if isinstance(value, float) and not value.is_integer():
        return f"{value:.1f}".replace(".", ",")
    return f"{int(value):,}".replace(",", ".")


def along(points: list[tuple[float, float]], t: float) -> tuple[float, float]:
    """The point at ``t`` of a line (two points) or a cubic curve (four)."""
    if len(points) == 2:
        (x1, y1), (x2, y2) = points
        return x1 + (x2 - x1) * t, y1 + (y2 - y1) * t
    u = 1 - t
    w = (u**3, 3 * u * u * t, 3 * u * t * t, t**3)
    return sum(k * p[0] for k, p in zip(w, points, strict=True)), sum(
        k * p[1] for k, p in zip(w, points, strict=True)
    )


def pictogram(folder: Path, name: str) -> str:
    """The paths of one of Carbon's 32 px icons, to be drawn in the text's colour."""
    text = (folder / "svg" / "32" / f"{name}.svg").read_text(encoding="utf-8")
    return text[text.index(">") + 1 : text.rindex("</svg>")]


def sheet(
    world: str, got: dict[str, Any], theme: str, picked: str, icons: Path | None = None
) -> str:
    look, figures, c = got["look"], got["metrics"], THEMES[theme]
    names, stages = TR[world], [s["id"] for s in look["definition"]["stages"]]
    node_w, node_h, inset = (NODE_W + 34, NODE_H + 8, 46) if icons else (NODE_W, NODE_H, 10)
    wide = SCALE * (1.12 if icons else 1)
    layer = 240 * wide  # the distance of two neighbouring layers on this sheet
    at = {s: (LEFT + x * wide, TOP + y * SCALE * 1.25) for s, (x, y) in look["positions"].items()}
    order = {s: n for n, s in enumerate(stages)}
    moves = figures["transitions"]
    most = max((m["objects"].get("value") or 0) for m in moves) or 1
    width = int(max(x for x, _ in at.values()) + node_w + LEFT)
    height = int(max(y for _, y in at.values()) + node_h + 70)
    out: list[str] = []

    # -- edges, under the nodes --------------------------------------------------------
    for move in sorted(moves, key=lambda m: (order[m["from"]], order[m["to"]])):
        a, b = at[move["from"]], at[move["to"]]
        count = move["objects"].get("value")
        thick = 1.5 if count is None else 1.5 + 5.5 * count / most
        back = order[move["to"]] < order[move["from"]] and a[0] > b[0]
        same_lane, gap = a[1] == b[1], abs(b[0] - a[0])
        if back:  # against the definition's order: dashed, from the corner that faces it
            x1, y1 = a[0], a[1] if a[1] > b[1] else a[1] + node_h
            x2, y2 = b[0] + node_w / 2, b[1] + node_h + 8 if a[1] > b[1] else b[1] - 8
            points = [
                (x1, y1),
                (x1 - (x1 - x2) * 0.35, y1 - 34),
                (x2, y2 + 60 if a[1] > b[1] else y2 - 60),
                (x2, y2),
            ]
            lx, ly = along(points, 0.45)[0], along(points, 0.45)[1] - 9
        elif same_lane and gap > layer + 1:  # it skips a stage: an arc over the boxes between
            x1, x2, y = a[0] + node_w * 0.72, b[0] + node_w * 0.28, a[1]
            rise = 26 + 10 * (gap / layer - 2)
            points = [(x1, y), (x1 + 30, y - rise * 1.6), (x2 - 30, y - rise * 1.6), (x2, y - 7)]
            lx, ly = along(points, 0.5)[0], along(points, 0.5)[1] - 7
        elif same_lane:
            x1, x2, y = a[0] + node_w, b[0] - max(9.0, thick * 2.1) + 1, a[1] + node_h / 2
            points = [(x1, y), (x2, y)]
            lx, ly = (x1 + x2) / 2, y - 8 - thick / 2
        else:  # to the other lane: out of the corner, past whatever stands under the box
            down = b[1] > a[1]
            x1, y1 = a[0] + node_w, a[1] + node_h if down else a[1]
            x2, y2 = b[0] - max(9.0, thick * 2.1) + 1, b[1] + node_h / 2
            points = [(x1, y1), (x1 + 22, y2), (x1 + 44, y2), (x2, y2)]
            lx, ly = (
                ((x1 + 44 + x2) / 2, y2 - 8) if x2 - x1 > 120 else (x1 + 58, (y1 + y2) / 2 - 12)
            )
        kind = "edge back" if back else "edge"
        spelled = " ".join(f"{x:.0f},{y:.0f}" for x, y in points[1:])
        path = f"M{points[0][0]:.0f},{points[0][1]:.0f} {'L' if len(points) == 2 else 'C'}{spelled}"
        tip = f"tip{len(out)}"
        size = max(9.0, thick * 2.1)
        out.append(
            f'<marker id="{tip}" viewBox="0 0 8 8" refX="1.5" refY="4" markerWidth="{size:.1f}" markerHeight="{size:.1f}" '
            'markerUnits="userSpaceOnUse" orient="auto"><path class="tip" d="M0,0 L8,4 L0,8 z"/></marker>'
        )
        out.append(
            f'<path class="{kind}" d="{path}" stroke-width="{thick:.1f}" marker-end="url(#{tip})"/>'
        )
        for n in range(count // TOKEN if count else 0):  # a token is TOKEN objects, never a row
            x, y = along(points, (n + 1) / (count // TOKEN + 1))
            out.append(f'<circle class="token" cx="{x:.1f}" cy="{y:.1f}" r="3.4"/>')
        days = shown(move["median_days"])
        label = (
            f"{shown(move['objects'])} · {days} gün"
            if count is not None
            else shown(move["objects"])
        )
        out.append(
            f'<text class="on-edge" x="{lx:.0f}" y="{ly:.0f}" text-anchor="middle">{label}</text>'
        )

    # -- nodes -------------------------------------------------------------------------
    late = figures.get("late") or {}
    for stage in stages:
        x, y = at[stage]
        chosen = " picked" if stage == picked else ""
        stock = figures["stock"][stage]
        held = " held" if stock.get("value") is None else ""
        out.append(
            f'<g class="node{chosen}"><rect x="{x:.0f}" y="{y:.0f}" width="{node_w}" height="{node_h}"/>'
        )
        if icons:
            out.append(
                f'<g class="pict" transform="translate({x + 10:.0f},{y + (node_h - 28) / 2:.0f}) scale(0.875)">{pictogram(icons, ICONS[stage])}</g>'
            )
        out.append(f'<text class="name" x="{x + inset:.0f}" y="{y + 21:.0f}">{names[stage]}</text>')
        out.append(
            f'<text class="stock{held}" x="{x + node_w - 10:.0f}" y="{y + node_h - 12:.0f}" text-anchor="end">{shown(stock)}</text>'
        )
        share = (late.get(stage) or {}).get("share")
        if share and share.get("value"):
            out.append(
                f'<text class="late" x="{x + inset:.0f}" y="{y + node_h - 12:.0f}">geç %{round(share["value"] * 100)}</text>'
            )
        out.append("</g>")

    svg = (
        f'<svg class="graph" viewBox="0 0 {width} {height}" width="{width}" height="{height}" role="img">'
        + "".join(out)
        + "</svg>"
    )

    # -- the card of the picked stage ---------------------------------------------------
    measure, amounts = next(iter(figures["measures"].items()))
    rows = [
        ("Bekleyen", shown(figures["stock"][picked])),
        ("Giren", shown(figures["inflow"][picked])),
        ("Çıkan", shown(figures["outflow"][picked])),
        ("Tutar", shown(amounts["amount"][picked])),
    ]
    if picked in late:
        rows.append(
            (
                "Geç",
                f"%{round((late[picked]['share'].get('value') or 0) * 100)} · {shown(late[picked]['judged'])} belgede",
            )
        )
    evidence = next(s for s in look["definition"]["stages"] if s["id"] == picked)["evidence"][
        "source"
    ]
    card = (
        f'<aside class="card"><h3>{names[picked]}</h3>'
        + "".join(f"<div><span>{k}</span><b>{html.escape(v)}</b></div>" for k, v in rows)
        + f'<div class="foot"><span>Kanıt</span><b>{evidence}</b></div></aside>'
    )

    # -- legend and the same figures as a table ------------------------------------------
    counted = any(m["objects"].get("value") for m in moves)
    line = '<svg width="46" height="12"><line class="edge{back}" x1="0" y1="6" x2="46" y2="6" stroke-width="{w}"/></svg>'
    parts = []
    if counted:  # nothing to scale by where every figure is held back
        parts += [
            f'<span><svg width="12" height="12"><circle class="token" cx="6" cy="6" r="3.4"/></svg> {TOKEN} {THING[world]}</span>',
            f"<span>{line.format(back='', w=1.5)} 1</span>",
            f"<span>{line.format(back='', w=7)} {most} {THING[world]}</span>",
            f"<span>çizgide: geçen {THING[world]} · ortanca gün</span>",
        ]
    if any(order[m["to"]] < order[m["from"]] and at[m["from"]][0] > at[m["to"]][0] for m in moves):
        parts.append(f"<span>{line.format(back=' back', w=1.5)} geri dönüş</span>")
    if figures["least"] > 1:
        parts.append(
            f'<span class="held">&lt; {figures["least"]}</span><span>eşiğin altında</span>'
        )
    legend = '<div class="legend">' + "".join(parts) + "</div>"
    body = "".join(
        f"<tr><th>{names[s]}</th><td>{shown(figures['stock'][s])}</td><td>{shown(figures['inflow'][s])}</td>"
        f"<td>{shown(figures['outflow'][s])}</td><td>{shown(amounts['amount'][s])}</td></tr>"
        for s in stages
    )
    table = (
        "<table><thead><tr><th>Aşama</th><th>Bekleyen</th><th>Giren</th><th>Çıkan</th>"
        f"<th>Tutar</th></tr></thead><tbody>{body}</tbody></table>"
    )
    window = f"{figures['from'][:10]} – {figures['to'][:10]}"
    head = (
        f"<header><h2>{look['name']}</h2><span>{figures['database']}</span><span>{window}</span>"
        f"<span>{shown(figures['counted'])} {THING[world]}</span></header>"
    )
    css = f"""
@font-face {{ font-family: "IBM Plex Sans"; font-weight: 400; src: url("{PLEX.as_uri()}/IBMPlexSans-Regular.woff2"); }}
@font-face {{ font-family: "IBM Plex Sans"; font-weight: 600; src: url("{PLEX.as_uri()}/IBMPlexSans-SemiBold.woff2"); }}
html {{ background: {c["bg"]}; }}
body {{ margin: 0; padding: 24px 28px 28px; width: {width}px; color: {c["text"]};
  font: 400 14px/1.43 "IBM Plex Sans", system-ui, sans-serif; letter-spacing: 0.16px; }}
header {{ display: flex; align-items: baseline; gap: 20px; margin-bottom: 14px; }}
header h2 {{ margin: 0; font-size: 20px; font-weight: 400; }}
header span {{ color: {c["muted"]}; }}
.stage {{ display: flex; gap: 16px; align-items: flex-start; }}
svg.graph {{ display: block; background: {c["panel"]}; border: 1px solid {c["line"]}; }}
.node rect {{ fill: {c["panel"]}; stroke: {c["line"]}; stroke-width: 1.5; }}
.node.picked rect {{ stroke: {c["accent"]}; stroke-width: 2.5; }}
.pict {{ fill: {c["muted"]}; }}
.node .name {{ fill: {c["text"]}; font-weight: 600; font-size: 13px; }}
.node .stock {{ fill: {c["text"]}; font-size: 20px; }}
.node .stock.held, .held {{ fill: {c["muted"]}; color: {c["muted"]}; font-size: 14px; }}
.node .late {{ fill: {c["error"]}; font-size: 12px; }}
.edge {{ stroke: {c["muted"]}; fill: none; }}
.edge.back {{ stroke-dasharray: 5 4; }}
.tip {{ fill: {c["muted"]}; }}
.token {{ fill: {c["accent"]}; }}
.on-edge {{ fill: {c["muted"]}; font-size: 12px; paint-order: stroke; stroke: {c["panel"]}; stroke-width: 5px; }}
.card {{ display: flex; gap: 28px; align-items: baseline; width: fit-content; background: {c["panel"]};
  border: 1px solid {c["line"]}; padding: 10px 14px; margin-bottom: 18px; }}
.card h3 {{ margin: 0; font-size: 14px; font-weight: 600; }}
.card div {{ display: flex; flex-direction: column; }}
.card span {{ color: {c["muted"]}; font-size: 12px; }}
.card b {{ font-weight: 400; }}
.legend {{ display: flex; flex-wrap: wrap; gap: 4px 18px; align-items: center; margin: 10px 0 14px; color: {c["muted"]}; font-size: 12px; }}
.legend span {{ display: inline-flex; align-items: center; gap: 6px; }}
table {{ border-collapse: collapse; background: {c["panel"]}; }}
th, td {{ padding: 7px 16px; border-bottom: 1px solid {c["line"]}; text-align: right; font-weight: 400; }}
thead th {{ font-weight: 600; background: {c["hover"]}; }}
th:first-child {{ text-align: left; }}
td {{ font-variant-numeric: tabular-nums; }}
"""
    return (
        f'<!doctype html><html lang="tr"><meta charset="utf-8"><title>{look["name"]}</title><style>{css}</style>'
        f"<body>{head}{svg}{legend}{card}{table}</body></html>"
    )


def main() -> None:
    out = Path(sys.argv[1])
    out.mkdir(parents=True, exist_ok=True)
    data = json.loads((HERE / "data.json").read_text(encoding="utf-8"))
    sheets = [
        ("tedarik", "tedarik", "light", "received"),
        ("tedarik", "tedarik", "dark", "received"),
        ("tedarik-yerler", "tedarik_places", "light", "warehouse"),
        ("musteri", "musteri", "light", "ordered"),
        ("musteri-esik", "musteri_least5", "light", "ordered"),
    ]
    icons = Path(sys.argv[2]) if len(sys.argv) > 2 else None
    if icons:
        sheets.append(("tedarik-yerler-simge", "tedarik_places", "light", "warehouse"))
        sheets.append(("tedarik-yerler-simge", "tedarik_places", "dark", "warehouse"))
    for name, key, theme, picked in sheets:
        world = key if key in TR else key.split("_")[0]
        page = sheet(world, data[key], theme, picked, icons if "simge" in name else None)
        (out / f"{name}-{theme}.html").write_text(page, encoding="utf-8")
        print(out / f"{name}-{theme}.html")


if __name__ == "__main__":
    main()
