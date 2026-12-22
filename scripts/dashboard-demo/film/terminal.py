"""Run a part's commands in a real shell and keep what the terminal showed.

    python3 scripts/dashboard-demo/film/terminal.py setup demo-out/film/setup.cast
    python3 scripts/dashboard-demo/film/terminal.py rename demo-out/film/rename.cast

Each command is typed into bash in a pseudo-terminal, as a person would, and
run for real. `setup` takes the setup down and starts it afresh, before the
film; record.js plays what it kept (part `setup`). `rename` renames a chart in
Superset (rename_chart.py); record.js starts it in the middle of part
`updates` and shows the terminal as it is written. The output is kept as an
asciicast v2 file, a line at a time; nothing is typed into it by hand.
"""

from __future__ import annotations

import codecs
import fcntl
import json
import os
import pty
import select
import struct
import sys
import termios
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
COLS, ROWS = 100, 28
PROMPT = "\x1b[1;32m~/truejoin\x1b[0m $ "
#: The same prompt for bash: its colour codes marked as taking no room, or bash
#: wraps a long command too early and writes over its own line.
PS1 = "\\[\x1b[1;32m\\]~/truejoin\\[\x1b[0m\\] $ "
COMMANDS = {
    "setup": (
        "make dashboard-demo-down",
        "export COMPOSE_FILE=scripts/dashboard-demo/docker-compose.yml",
        "docker compose up -d --wait",
        'docker compose ps --format "table {{.Service}}\\t{{.Status}}\\t{{.Ports}}"',
        "grep -v '^ *#' scripts/dashboard-demo/console.yaml",
    ),
    "rename": (
        'python3 scripts/dashboard-demo/film/rename_chart.py "Ürün grubu kırılımında Tutar" \\\n'
        '  "Ürün grubuna göre ciro"',
    ),
}


def main(which: str, path: str) -> None:
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    pid, fd = pty.fork()
    if pid == 0:
        env = {
            **os.environ,
            "TERM": "xterm-256color",
            "PS1": PS1,
            "COLUMNS": str(COLS),
            "LINES": str(ROWS),
        }
        env.pop("COMPOSE_FILE", None)
        os.chdir(ROOT)
        os.execvpe("bash", ["bash", "--norc", "--noprofile", "-i"], env)
    fcntl.ioctl(fd, termios.TIOCSWINSZ, struct.pack("HHHH", ROWS, COLS, 0, 0))

    started = time.time()
    with out.open("w") as cast:
        cast.write(json.dumps({"version": 2, "width": COLS, "height": ROWS}) + "\n")

        decoder = codecs.getincrementaldecoder("utf-8")("replace")

        def read(wait: float) -> str:
            """What the terminal wrote within `wait` seconds, kept as it came."""
            ready, _, _ = select.select([fd], [], [], wait)
            if fd not in ready:
                return ""
            data = decoder.decode(os.read(fd, 65536))
            if data:
                cast.write(json.dumps([round(time.time() - started, 3), "o", data]) + "\n")
                cast.flush()
            return data

        def read_until(marker: str, timeout: float) -> str:
            seen = ""
            end = time.time() + timeout
            while time.time() < end:
                seen += read(0.2)
                if seen.endswith(marker):
                    return seen
            raise TimeoutError(f"no {marker!r} after {timeout} s: {seen[-400:]!r}")

        read_until(PROMPT, 10)
        for command in COMMANDS[which]:
            time.sleep(1.2)
            for ch in command:
                os.write(fd, ch.encode())
                pause = time.time() + 0.05
                while time.time() < pause:  # the echo, as it is typed
                    read(max(0.0, pause - time.time()))
            read(0.5)
            os.write(fd, b"\r")
            seen = read_until(PROMPT, 900)
            if "Error" in seen or "error:" in seen:
                print(f"{command}: {seen[-600:]}", file=sys.stderr)
        time.sleep(2)
        cast.write(json.dumps([round(time.time() - started, 3), "o", ""]) + "\n")
    os.write(fd, b"exit\r")
    os.waitpid(pid, 0)
    print(f"{out}: {time.time() - started:.0f} s")


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[1] not in COMMANDS:
        sys.exit(f"usage: terminal.py {{{','.join(COMMANDS)}}} <file.cast>")
    main(sys.argv[1], sys.argv[2])
