"""One real run of the assistant as a picture of its spans.

    python -m bench.trace_picture --provider anthropic --model claude-opus-5-5

Asks one question of the bench's bank tables with tracing on, keeps the spans
in memory, and draws them as a waterfall: the run, each turn of the model, the
tool calls under the turn that asked for them, with the attributes each span
carries. It writes a page; ``docs/docs/assets/assistant-trace.png`` is that
page as a headless browser shows it, not a screenshot of a trace viewer. Any
OTLP collector shows the same spans.
"""

from __future__ import annotations

import argparse
import html
from pathlib import Path
from typing import Any

from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from bench import assistant_eval as arm
from truejoin.adapters.outbound.tracing.otel import OtelTracer
from truejoin.application.olap.assistant import AssistantService
from truejoin.application.olap.tool_schemas import assistant_tools

QUESTION = "What is the total amount of successful transactions per region?"
_COLOURS = {"assistant.run": "#0f62fe", "assistant.turn": "#8a3ffc", "assistant.tool": "#007d79"}


def to_html(spans: list[Any], title: str) -> str:
    """The spans as rows of a waterfall, parents before their children."""
    start = min(span.start_time for span in spans)
    total = max(span.end_time for span in spans) - start or 1
    children: dict[int | None, list[Any]] = {}
    for span in spans:
        children.setdefault(span.parent.span_id if span.parent else None, []).append(span)
    rows: list[str] = []

    def walk(parent: int | None, depth: int) -> None:
        for span in sorted(children.get(parent, []), key=lambda s: s.start_time):
            left = (span.start_time - start) / total * 100
            width = max((span.end_time - span.start_time) / total * 100, 0.4)
            told = ", ".join(
                f"{key.removeprefix('truejoin.assistant.')}={value}"
                for key, value in sorted(span.attributes.items())
                if not key.endswith("request_id")
            )
            ms = (span.end_time - span.start_time) / 1e6
            rows.append(
                f'<div class="row"><div class="name" style="padding-left:{depth * 18}px">'
                f"{html.escape(span.name)}</div>"
                f'<div class="lane"><div class="bar" style="left:{left:.2f}%;width:{width:.2f}%;'
                f'background:{_COLOURS.get(span.name, "#525252")}"></div></div>'
                f'<div class="ms">{ms:,.0f} ms</div>'
                f'<div class="told">{html.escape(told)}</div></div>'
            )
            walk(span.context.span_id, depth + 1)

    walk(None, 0)
    return f"""<!doctype html><meta charset="utf-8"><title>{html.escape(title)}</title>
<style>
body{{font:13px/1.4 'IBM Plex Sans',system-ui,sans-serif;margin:24px;color:#161616;background:#fff;width:1180px}}
h1{{font-size:16px;font-weight:600;margin:0 0 4px}} p{{margin:0 0 16px;color:#525252}}
.row{{display:grid;grid-template-columns:150px 330px 70px 1fr;gap:10px;align-items:center;
border-top:1px solid #e0e0e0;padding:5px 0}}
.name{{font-family:'IBM Plex Mono',monospace;font-size:12px}}
.lane{{position:relative;height:14px;background:#f4f4f4}} .bar{{position:absolute;top:0;bottom:0}}
.ms{{text-align:right;font-variant-numeric:tabular-nums}}
.told{{font-family:'IBM Plex Mono',monospace;font-size:11px;color:#393939}}
</style>
<h1>{html.escape(title)}</h1>
<p>One question, one trace: {len(spans)} spans. Drawn from the spans as exported; no question,
answer, argument or SQL is on any of them.</p>
{"".join(rows)}"""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m bench.trace_picture")
    parser.add_argument("--provider", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--base-url", default="")
    parser.add_argument("--out", default="docs/docs/assets/assistant-trace")
    args = parser.parse_args(argv)

    exporter = InMemorySpanExporter()
    provider = TracerProvider()
    provider.add_span_processor(SimpleSpanProcessor(exporter))
    trail = arm.Trail()
    engine = arm.build_engine(trail)
    chat, close = arm.live_chat(args.provider, args.model, args.base_url)
    try:
        service = AssistantService(
            engine.tools,
            chat,
            assistant_tools(terms=True),
            provider=args.provider,
            model=args.model,
            audit=trail,
            tracer=OtelTracer(provider),
        )
        list(service.run(QUESTION))
    finally:
        close()
        engine.close()
    spans = list(exporter.get_finished_spans())
    page = Path(args.out).with_suffix(".html")
    page.write_text(to_html(spans, f"The assistant's trace: {args.provider}/{args.model}"), "utf-8")
    print(f"wrote {page} from {len(spans)} spans")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
