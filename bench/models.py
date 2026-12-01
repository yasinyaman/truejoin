"""Model adapters.

Only two methods matter to the harness — ``complete(prompt) -> str`` — so a
new provider is a dozen lines. Ollama is the one implemented here because a
local model is the deployment this whole project targets: no data leaves the
machine, which is the point of the on-premise story.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from collections.abc import Mapping
from typing import Any


def extract_json(text: str) -> str:
    """Pull the JSON object out of a model reply.

    Models wrap the answer in prose and fences as often as not, and refusing
    those replies would measure formatting compliance rather than whether the
    arm chose the right metrics. The first balanced ``{...}`` is taken, so a
    fenced block or an inline object both work.
    """
    stripped = text.strip()
    start = stripped.find("{")
    if start == -1:
        return stripped
    depth = 0
    in_string = False
    escaped = False
    for index in range(start, len(stripped)):
        char = stripped[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return stripped[start : index + 1]
    return stripped[start:]


class OllamaModel:
    """A model served by a local ollama.

    ``temperature=0`` by default: a benchmark that gives different answers on
    a re-run cannot be used to decide anything.
    """

    def __init__(
        self,
        model: str = "qwen2.5-coder:7b",
        host: str = "",
        temperature: float = 0.0,
        max_tokens: int = 220,
        timeout: float = 180.0,
        json_only: bool = False,
    ) -> None:
        self.model = model
        # Constrained decoding for arms that must answer with a structured
        # request. Arms that answer in SQL need nothing of the sort — SQL is
        # what the model was pretrained on — so this levels the formats rather
        # than favouring one. It is also how a real MCP client works: the tool
        # has a JSON schema and the client enforces it.
        self._json_only = json_only
        # OLLAMA_HOST, as ollama's own tools read it: the model usually runs on
        # a bigger machine than the one the benchmark is started from.
        host = host or os.environ.get("OLLAMA_HOST", "") or "http://localhost:11434"
        if "://" not in host:
            host = f"http://{host}"
        self._url = f"{host.rstrip('/')}/api/generate"
        self._options = {
            "temperature": temperature,
            "num_predict": max_tokens,
            # Deterministic sampling all the way down, not just temperature.
            "top_p": 1.0,
            "seed": 7,
        }
        self._timeout = timeout

    def complete(self, prompt: str, schema: Mapping[str, Any] | None = None) -> str:
        """One completion, optionally constrained to a JSON schema.

        A ``schema`` is enforced during decoding, so the reply cannot be
        malformed against it — the sampler is restricted to tokens that keep
        the output valid. That is a stronger guarantee than asking for JSON in
        the prompt, and it is the same mechanism an MCP client applies when a
        tool declares its input schema.

        Raises:
            RuntimeError: When the server answers with an error, so the arm
                records a model failure rather than an empty answer that would
                be graded as a wrong one.
        """
        request_body: dict[str, object] = {
            "model": self.model,
            "prompt": prompt,
            "stream": False,
            "options": self._options,
        }
        if schema is not None:
            request_body["format"] = schema
        elif self._json_only:
            request_body["format"] = "json"
        payload = json.dumps(request_body).encode("utf-8")
        request = urllib.request.Request(  # noqa: S310 - fixed localhost URL
            self._url, data=payload, headers={"Content-Type": "application/json"}
        )
        try:
            with urllib.request.urlopen(request, timeout=self._timeout) as response:  # noqa: S310
                reply = json.loads(response.read())
        except urllib.error.URLError as e:
            raise RuntimeError(f"ollama unreachable at {self._url}: {e}") from e
        if "error" in reply:
            raise RuntimeError(f"ollama error: {reply['error']}")
        return str(reply.get("response", ""))


class DuckDBExecutor:
    """Runs statements against a DuckDB connection."""

    def __init__(self, connection) -> None:
        self._connection = connection

    def run(self, sql: str) -> list[tuple]:
        """Execute and return rows."""
        return [tuple(row) for row in self._connection.execute(sql).fetchall()]


class OdbcExecutor:
    """Runs statements over ODBC (Oracle, SQL Server)."""

    def __init__(self, dsn: str) -> None:
        import pyodbc

        self._connection = pyodbc.connect(dsn, autocommit=True)

    def run(self, sql: str) -> list[tuple]:
        """Execute and return rows."""
        cursor = self._connection.cursor()
        cursor.execute(sql)
        return [tuple(row) for row in cursor.fetchall()]


class GatewayExecutor:
    """Runs statements through one of truejoin's own database gateways.

    The engines the product is for (Oracle, SQL Server) are reached the way
    the product reaches them, so a benchmark run on one exercises the same
    driver, pool and type handling a deployment would. The gateway is async
    and owns its pool on the loop that created it, hence the loop thread.
    """

    def __init__(self, gateway: Any) -> None:
        from truejoin.adapters.outbound.warp_inproc import GatewayLoop

        self._gateway = gateway
        self._loop = GatewayLoop("bench-gateway-loop").start()
        self._loop.submit(gateway.connect())

    def run(self, sql: str) -> list[tuple[Any, ...]]:
        """Execute and return rows, in the statement's column order."""
        rows = self._loop.submit(self._gateway.execute_query(sql))
        return [tuple(row.values()) for row in rows]

    def close(self) -> None:
        self._loop.submit(self._gateway.disconnect())
        self._loop.stop()


def gateway_executor(config_path: str, database: str) -> GatewayExecutor:
    """An executor for the database called ``database`` in a truejoin config file."""
    from truejoin.bootstrap import build_container, load_settings

    container = build_container(load_settings(config_path))
    return GatewayExecutor(container.gateway_factory.create(container.database(database)))


def ollama_remote() -> OllamaModel:
    """Ollama on the Docker host, for arms running inside a container."""
    return OllamaModel(host="http://host.docker.internal:11434")


def oracle_executor() -> OdbcExecutor:
    """The benchmark's Oracle, reachable inside the driver image."""
    return OdbcExecutor(
        "DRIVER={Oracle 23 ODBC driver};DBQ=127.0.0.1:1521/FREEPDB1;UID=warp;PWD=Warp_Integr4tion1;"
    )


class ClientModel:
    """A model behind the product's own adapter, as a ``LanguageModel`` for the SQL arms.

    For a provider the bench has no client of its own for. One prompt in, text
    out, temperature 0; a schema to constrain the reply is not passed on.
    """

    def __init__(self, provider: str, model: str, base_url: str = "") -> None:
        from types import SimpleNamespace

        from truejoin.adapters.outbound.llm.providers import LLMClient
        from truejoin.adapters.outbound.warp_inproc.loop import GatewayLoop
        from truejoin.application.settings import LLMSlot, LLMTriplet

        keys = {
            "openai": "OPENAI_API_KEY",
            "anthropic": "ANTHROPIC_API_KEY",
            "gemini": "GEMINI_API_KEY",
        }
        slot = LLMSlot(
            provider=provider,
            model=model,
            base_url=base_url,
            api_key=os.environ.get(keys.get(provider, ""), "") or "set-by-the-proxy",
            temperature=0.0,
        )
        settings = SimpleNamespace(settings=SimpleNamespace(llm=LLMTriplet(default=slot)))
        self.client = LLMClient.from_config(settings, "reasoning")
        self._loop = GatewayLoop("bench-model-loop").start()
        self.model = model

    def complete(self, prompt: str, schema: Mapping[str, Any] | None = None) -> str:
        text: str = self._loop.submit(self.client.generate(prompt), timeout=180)
        return text

    def close(self) -> None:
        try:
            self._loop.submit(self.client.close(), timeout=10)
        finally:
            self._loop.stop()
