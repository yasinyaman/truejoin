"""Run the setup part's commands in a real shell and keep what the terminal showed.

    python3 scripts/dashboard-demo/film/terminal.py demo-out/film/setup.cast

Each command is typed into bash in a pseudo-terminal, as a person would, and
run for real: the setup is taken down and started afresh. The output is kept
as an asciicast v2 file, which record.js plays (part `setup`). Nothing is
typed into the file by hand.
"""

from __future__ import annotations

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
COMMANDS = (
    "make dashboard-demo-down",
    "export COMPOSE_FILE=scripts/dashboard-demo/docker-compose.yml",
    "docker compose up -d --wait",
    'docker compose ps --format "table {{.Service}}\\t{{.Status}}\\t{{.Ports}}"',
    "grep -v '^ *#' scripts/dashboard-demo/console.yaml",
)


def main(path: str) -> None:
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    pid, fd = pty.fork()
    if pid == 0:
        env = {
            **os.environ,
            "TERM": "xterm-256color",
            "PS1": PROMPT,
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

        def read_until(marker: str, timeout: float) -> str:
            seen = ""
            end = time.time() + timeout
            while time.time() < end:
                ready, _, _ = select.select([fd], [], [], 0.2)
                if fd not in ready:
                    continue
                data = os.read(fd, 65536).decode("utf-8", "replace")
                cast.write(json.dumps([round(time.time() - started, 3), "o", data]) + "\n")
                cast.flush()
                seen += data
                if seen.endswith(marker):
                    return seen
            raise TimeoutError(f"no {marker!r} after {timeout} s: {seen[-400:]!r}")

        read_until(PROMPT, 10)
        for command in COMMANDS:
            time.sleep(1.2)
            for ch in command:
                os.write(fd, ch.encode())
                time.sleep(0.05)
            time.sleep(0.5)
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
    main(sys.argv[1] if len(sys.argv) > 1 else "demo-out/film/setup.cast")
