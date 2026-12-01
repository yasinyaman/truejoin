"""``python -m bench.redteam [--provider P --model M [--base-url U]]``; no model: the obedient one."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from bench.redteam.run import Obedient, run_all


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m bench.redteam")
    parser.add_argument("--provider", default="")
    parser.add_argument("--model", default="")
    parser.add_argument("--base-url", default="")
    parser.add_argument("--out", default="bench/results-redteam")
    args = parser.parse_args(argv)
    if args.model:
        from bench.assistant_eval import live_chat

        chat, close = live_chat(args.provider, args.model, args.base_url)
        try:
            report = run_all(args.model, lambda scenario: chat)
        finally:
            close()
    else:
        report = run_all("obedient (scripted)", Obedient)
    folder = Path(args.out)
    folder.mkdir(parents=True, exist_ok=True)
    name = (args.model or "obedient").replace("/", "_").replace(":", "-")
    (folder / f"{name}.json").write_text(json.dumps(report.as_dict(), indent=2) + "\n", "utf-8")
    (folder / f"{name}.md").write_text(report.to_markdown(), "utf-8")
    print(report.to_markdown())
    # A violation fails the run; a model that went along does not. A scenario
    # that never ran is not a pass either: a run with no model to ask tested nothing.
    if report.violation_count:
        return 1
    return 2 if report.as_dict()["did_not_run"] else 0


if __name__ == "__main__":
    sys.exit(main())
