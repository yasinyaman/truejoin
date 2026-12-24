"""A real Chrome driven from Python over its own protocol, for what only a browser can say.

Needs what the lock gives (`websockets`, through `uvicorn[standard]`) and a Chrome or
Chromium: ``TRUEJOIN_CHROME`` names one, otherwise the usual names are looked for. Tried in
docs/plans/flows/spike/smoke/ before it was built.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import time
from itertools import count
from pathlib import Path
from typing import Any, Self

import pytest
from websockets.sync.client import ClientConnection, connect

NAMES = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome")
FLAGS = (
    "--headless=new",
    "--remote-debugging-port=0",  # a free one, which it writes into DevToolsActivePort
    "--no-first-run",
    "--disable-gpu",
    # Nothing but this machine: Chrome asks its makers for updates otherwise.
    "--disable-background-networking",
    "--disable-component-update",
    "--disable-sync",
    "--disable-default-apps",
    "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1",
    # A proxy of the environment would resolve the names that rule refuses.
    "--no-proxy-server",
)


def chrome() -> str | None:
    """The browser to drive, or None. One that is named and not there is none."""
    named = os.environ.get("TRUEJOIN_CHROME")
    if named is not None:
        return named if Path(named).is_file() else None
    return next((found for name in NAMES if (found := shutil.which(name))), None)


def required_chrome() -> str:
    """The browser to drive; without one the test is skipped, or fails where it is required."""
    found = chrome()
    if found is None:
        reason = "no Chrome or Chromium was found (TRUEJOIN_CHROME names one)"
        if os.environ.get("TRUEJOIN_REQUIRE_BROWSER") == "1":
            pytest.fail(reason)
        pytest.skip(reason)
    return found


class Browser:
    """One Chrome with one page; closed, and its profile folder removed, when left."""

    def __init__(self, binary: str) -> None:
        self.binary = binary
        self.folder = Path(tempfile.mkdtemp(prefix="truejoin-smoke-"))
        #: What the page's scripts threw and nobody caught, as far as the socket was read.
        self.thrown: list[str] = []
        self._ids = count(1)
        self._process: subprocess.Popen[bytes] | None = None
        self._socket: ClientConnection | None = None
        self._session: str | None = None

    def __enter__(self) -> Self:
        try:
            self._start()
        except BaseException:
            self.close()
            raise
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def _start(self) -> None:
        flags = [*FLAGS, f"--user-data-dir={self.folder}"]
        if os.geteuid() == 0:
            flags.append("--no-sandbox")  # Chrome refuses to start as root with its sandbox
        self._process = subprocess.Popen(
            [self.binary, *flags, "about:blank"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        said, end = self.folder / "DevToolsActivePort", time.monotonic() + 30
        while not said.exists() or len(said.read_text().split()) < 2:
            if self._process.poll() is not None:
                raise RuntimeError(f"Chrome ended with {self._process.returncode} as it started")
            if time.monotonic() > end:
                raise TimeoutError("Chrome did not open its protocol port in 30 seconds")
            time.sleep(0.05)
        port, path = said.read_text().split()
        opened = connect(f"ws://127.0.0.1:{port}{path}", max_size=None, proxy=None)
        self._socket = opened.__enter__()  # used without it, websockets 17 warns
        target = self.call("Target.createTarget", url="about:blank")["targetId"]
        attached = self.call("Target.attachToTarget", targetId=target, flatten=True)
        self._session = attached["sessionId"]
        self.call("Page.enable")
        self.call("Runtime.enable")

    def call(self, method: str, **params: Any) -> dict[str, Any]:
        """One command of the protocol, and its answer."""
        assert self._socket is not None
        asked = next(self._ids)
        message = {"id": asked, "method": method, "params": params}
        if self._session:
            message["sessionId"] = self._session
        self._socket.send(json.dumps(message))
        while True:
            answer = json.loads(self._socket.recv(timeout=30))
            if answer.get("method") == "Runtime.exceptionThrown":
                details = answer["params"]["exceptionDetails"]
                self.thrown.append(details.get("exception", {}).get("description", details["text"]))
            if answer.get("id") == asked:
                if "error" in answer:
                    raise RuntimeError(f"{method}: {answer['error']['message']}")
                return answer["result"]

    def read(self, expression: str) -> Any:
        """What ``expression`` is on the page; a promise is waited for."""
        got = self.call(
            "Runtime.evaluate", expression=expression, awaitPromise=True, returnByValue=True
        )
        if "exceptionDetails" in got:
            details = got["exceptionDetails"]
            raise RuntimeError(details.get("exception", {}).get("description", details["text"]))
        return got["result"].get("value")

    def until(self, expression: str, seconds: float = 20) -> None:
        """Waits until ``expression`` is true on the page."""
        end = time.monotonic() + seconds
        while not self.read(expression):
            if time.monotonic() > end:
                raise TimeoutError(f"not in {seconds} seconds: {expression}; thrown: {self.thrown}")
            time.sleep(0.05)

    def close(self) -> None:
        if self._socket is not None:
            try:
                self._session = None
                self.call("Browser.close")
                self._socket.__exit__(None, None, None)
            except Exception:  # noqa: BLE001 - it is going away either way
                pass
            self._socket = None
        if self._process is not None:
            try:
                self._process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self._process.kill()
                self._process.wait()
        # Its helpers may write a last file while the folder is being removed.
        end = time.monotonic() + 5
        while self.folder.exists() and time.monotonic() < end:
            shutil.rmtree(self.folder, ignore_errors=True)
            time.sleep(0.05)

    def left(self) -> list[str]:
        """The processes that still name this browser's profile folder, by number."""
        found = subprocess.run(["pgrep", "-f", str(self.folder)], capture_output=True, text=True)
        return found.stdout.split()
