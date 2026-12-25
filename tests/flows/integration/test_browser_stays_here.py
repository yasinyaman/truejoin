"""The smoke test's browser reaches this machine and nothing else, whatever proxy is set.

Needs a Chrome and no database.
"""

from __future__ import annotations

import socket
import threading
from collections.abc import Iterator

import pytest

from tests.flows.browser import Browser, required_chrome

pytestmark = pytest.mark.integration

PROXIES = ("HTTPS_PROXY", "HTTP_PROXY", "https_proxy", "http_proxy", "ALL_PROXY")


class Listening:
    """A port that keeps the first line of what each connection asks, and answers nothing."""

    def __init__(self) -> None:
        self.asked: list[bytes] = []
        self._socket = socket.create_server(("127.0.0.1", 0))
        self.address = f"http://127.0.0.1:{self._socket.getsockname()[1]}"
        self._thread = threading.Thread(target=self._accept)
        self._thread.start()

    def _accept(self) -> None:
        while True:
            one, _ = self._socket.accept()
            with one:
                one.settimeout(5)
                try:
                    line = one.recv(1024).split(b"\r\n")[0]
                except OSError:
                    line = b"(nothing)"
            if line == b"end":
                return
            self.asked.append(line)

    def close(self) -> None:
        with socket.create_connection(self._socket.getsockname()) as last:
            last.sendall(b"end")
        self._thread.join()
        self._socket.close()


@pytest.fixture
def proxy(monkeypatch: pytest.MonkeyPatch) -> Iterator[Listening]:
    listening = Listening()
    for name in PROXIES:
        monkeypatch.setenv(name, listening.address)
    # What the machine leaves out of its proxy must not be what keeps the browser from it.
    monkeypatch.delenv("NO_PROXY", raising=False)
    monkeypatch.delenv("no_proxy", raising=False)
    yield listening
    listening.close()


def test_no_name_is_reached_through_a_proxy_of_the_environment(proxy: Listening) -> None:
    with Browser(required_chrome()) as browser:
        ended = {
            address: browser.call("Page.navigate", url=address).get("errorText")
            for address in ("https://example.com/", "http://example.com/")
        }
    assert all(ended.values()), ended
    assert proxy.asked == [], ended
