"""One real exchange through a chat adapter: a tool is asked for, then words are given.

The adapters' shapes are tested through each real SDK over a transport that
answers from the test. This is the other half: the same adapter against the
provider itself, once, so that "not run live" can be struck from the page.

    python -m bench.live_adapters --provider ollama --model qwen2.5-coder:7b
    python -m bench.live_adapters --provider openai --model <name> --base-url http://localhost:11434/v1

A line is added to ``bench/results-assistant/live-adapters.json``: provider,
model, where, when and whether each of the two turns did what it must. Never
a key, and nothing a model said.
"""

from __future__ import annotations

import argparse
import ipaddress
import json
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from bench.assistant_eval import live_chat
from truejoin.application.olap.assistant import Chat
from truejoin.application.olap.tool_schemas import assistant_tools
from truejoin.domain.olap.assistant import ChatMessage

LOG_PATH = "bench/results-assistant/live-adapters.json"

_SYSTEM = "You answer by calling tools. Call list_sources before you answer."
_QUESTION = "Which tables are there?"
_RESULT = '{"sources": [{"source": "banka", "tables": [{"name": "banka.islemler"}]}]}'


def check(chat: Chat, timeout: float = 120.0) -> dict[str, Any]:
    """The two turns every adapter must manage: ask for a tool, then answer with none."""
    specs = [spec for spec in assistant_tools(terms=False) if spec.name == "list_sources"]
    messages = [ChatMessage("system", _SYSTEM), ChatMessage("user", _QUESTION)]
    out: dict[str, Any] = {"asked_for_the_tool": False, "answered_in_words": False, "error": ""}
    try:
        first = chat(messages, specs, True, timeout)
        out["asked_for_the_tool"] = [call.name for call in first.tool_calls] == ["list_sources"]
        if not first.tool_calls:
            return out
        call = first.tool_calls[0]
        messages += [
            first.as_message(),
            ChatMessage("tool", _RESULT, tool_call_id=call.id, name=call.name),
        ]
        second = chat(messages, specs, False, timeout)
        out["answered_in_words"] = bool(second.text.strip()) and not second.tool_calls
        out["tokens_counted"] = second.input_tokens is not None
    except Exception as e:
        out["error"] = f"{type(e).__name__}: {e}"[:300]
    return out


def record(entry: dict[str, Any], path: str | Path = LOG_PATH) -> None:
    """Add ``entry`` to the log, replacing an earlier one for the same adapter and model."""
    log = Path(path)
    kept = json.loads(log.read_text("utf-8")) if log.exists() else []
    same = ("provider", "model", "server")
    kept = [e for e in kept if any(e.get(k) != entry.get(k) for k in same)]
    kept.append(entry)
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text(json.dumps(kept, indent=2) + "\n", "utf-8")


def server_label(base_url: str) -> str:
    """Where the exchange went, as the log may say it: a host's name, never its address.

    The host only, because an address can carry a name or a token; and a numeric
    address is not written at all, because it places a machine on someone's network.
    """
    host = urlsplit(base_url).hostname
    if not host:
        return "the provider's own"
    try:
        ipaddress.ip_address(host)
    except ValueError:
        return host
    return "a server by address"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m bench.live_adapters")
    parser.add_argument("--provider", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--base-url", default="")
    args = parser.parse_args(argv)
    chat, close = live_chat(args.provider, args.model, args.base_url)
    try:
        result = check(chat)
    finally:
        close()
    entry = {
        "provider": args.provider,
        "model": args.model,
        "server": server_label(args.base_url),
        "at": datetime.now(UTC).date().isoformat(),
        **result,
    }
    record(entry)
    print(json.dumps(entry, indent=2))
    return 0 if result["asked_for_the_tool"] and result["answered_in_words"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
