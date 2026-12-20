"""Multi-provider LLM client with factory pattern.

Supports OpenAI, Anthropic, Gemini, and Ollama providers.
Each provider implements the same LLMProvider protocol.
"""

import contextlib
import inspect
import logging
import os
import re
import time
from abc import ABC, abstractmethod
from collections.abc import Sequence
from typing import Any, NoReturn

from truejoin.adapters.outbound.llm import chat as shapes
from truejoin.application.settings import CLOUD_PROVIDERS
from truejoin.domain.gateway.errors import LLMError, LLMGenerationError, LLMProviderNotFoundError
from truejoin.domain.olap.assistant import ChatMessage, ModelTurn, ToolSpec

#: How long one turn of a conversation may take when the caller sets no limit.
CHAT_TIMEOUT = 120.0

logger = logging.getLogger(__name__)

# Provider name -> environment variable for API key
_PROVIDER_ENV_VARS: dict[str, str] = {
    "openai": "OPENAI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    "gemini": "GOOGLE_API_KEY",
}

# Providers that send prompt data off the local machine to a third-party API.
# (Ollama runs locally and is intentionally excluded.) Owned by the config layer
# because the privacy policy is decided there; re-exported for convenience.
assert frozenset(_PROVIDER_ENV_VARS) == CLOUD_PROVIDERS


# Letter-boundaries rather than \b so "rate_limit_exceeded" matches while
# "generateContent"/"moderate" do not.
_QUOTA_PATTERN = re.compile(
    r"(?<![A-Za-z])(429|quota|insufficient_quota|rate[ _-]?limit(?:ed|s|ing)?|too many requests)"
    r"(?![A-Za-z])",
    re.IGNORECASE,
)


def is_quota_or_rate_limit_error(e: BaseException) -> bool:
    """Whether an SDK exception denotes a 429 / quota / rate-limit condition.

    Checks a ``status_code`` attribute first (openai/anthropic set it), then
    matches whole words in the message so that "generate" or "moderate" are
    not mistaken for "rate".
    """
    if getattr(e, "status_code", None) == 429:
        return True
    return _QUOTA_PATTERN.search(str(e)) is not None


def _raise_quota_or_rate_limit(provider: str, e: Exception) -> NoReturn:
    """Raise a clear error for 429 / quota issues and suggest alternatives."""
    if is_quota_or_rate_limit_error(e):
        raise LLMGenerationError(
            f"{provider}: API quota or rate limit exceeded. "
            "Check your plan and billing at the provider dashboard, or switch provider: "
            "set settings.llm.provider to 'anthropic', 'gemini', or 'ollama' (local, no key)."
        ) from e
    raise LLMGenerationError(f"{provider} generation failed: {e}") from e


def _accepted(method: Any, request: dict[str, Any]) -> dict[str, Any]:
    """``request`` without what this SDK's method no longer takes.

    The SDKs drop a parameter now and then (Anthropic's ``messages.create``
    lost ``temperature``), and an unknown keyword is a ``TypeError`` before
    anything is sent. A method that cannot be inspected, or takes ``**kwargs``,
    is given everything.
    """
    try:
        parameters = inspect.signature(method).parameters.values()
    except (TypeError, ValueError):
        return request
    if any(p.kind is inspect.Parameter.VAR_KEYWORD for p in parameters):
        return request
    names = {p.name for p in parameters}
    return {key: value for key, value in request.items() if key in names}


def _answered(provider: str, turn: ModelTurn) -> ModelTurn:
    if not turn.text and not turn.tool_calls:
        raise LLMGenerationError(f"Empty response from {provider}")
    return turn


class LLMProvider(ABC):
    """Abstract base class for LLM providers."""

    @abstractmethod
    async def generate(
        self,
        prompt: str,
        system_prompt: str | None = None,
        temperature: float = 0.3,
        max_tokens: int = 4096,
        response_format: str | None = None,
    ) -> str:
        """Generate text from a prompt.

        Args:
            prompt: User prompt
            system_prompt: System prompt for context
            temperature: Sampling temperature
            max_tokens: Maximum response tokens
            response_format: Optional format hint (e.g., "json")

        Returns:
            Generated text response

        Raises:
            LLMGenerationError: If generation fails
        """
        ...

    async def chat(
        self,
        messages: Sequence[ChatMessage],
        tools: Sequence[ToolSpec],
        *,
        allow_tools: bool = True,
        timeout: float | None = None,
        temperature: float = 0.3,
        max_tokens: int = 4096,
    ) -> ModelTurn:
        """One turn of a conversation that may ask for tools to be run.

        Raises:
            LLMGenerationError: If the provider fails, or cannot hold such a conversation.
        """
        raise LLMGenerationError(f"{type(self).__name__} cannot hold a conversation with tools")

    @abstractmethod
    async def close(self) -> None:
        """Close any open connections."""
        ...


class OpenAIProvider(LLMProvider):
    """OpenAI API provider (GPT-4, GPT-4o, etc.)."""

    def __init__(self, api_key: str, model: str = "gpt-4o-mini", base_url: str = ""):
        """Initialize the OpenAI async client."""
        try:
            from openai import AsyncOpenAI
        except ImportError as e:
            raise LLMProviderNotFoundError("openai - install with: pip install openai") from e

        kwargs: dict[str, Any] = {"api_key": api_key}
        if base_url:
            kwargs["base_url"] = base_url

        self.client = AsyncOpenAI(**kwargs)
        self.model = model

    async def generate(
        self,
        prompt: str,
        system_prompt: str | None = None,
        temperature: float = 0.3,
        max_tokens: int = 4096,
        response_format: str | None = None,
    ) -> str:
        """Generate a completion via the OpenAI chat API."""
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        kwargs: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }

        if response_format == "json":
            kwargs["response_format"] = {"type": "json_object"}

        try:
            response = await self.client.chat.completions.create(**kwargs)
            content: str | None = response.choices[0].message.content
            if not content:
                raise LLMGenerationError("Empty response from OpenAI")
            return content.strip()
        except LLMError:
            raise
        except Exception as e:
            _raise_quota_or_rate_limit("OpenAI", e)

    async def chat(
        self,
        messages: Sequence[ChatMessage],
        tools: Sequence[ToolSpec],
        *,
        allow_tools: bool = True,
        timeout: float | None = None,
        temperature: float = 0.3,
        max_tokens: int = 4096,
    ) -> ModelTurn:
        """One turn through the chat completions API, tools declared as functions."""
        request = shapes.openai_request(
            self.model,
            messages,
            tools,
            allow_tools=allow_tools,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        try:
            # One retry at most: the SDK's own two, on its ten-minute limit, would
            # hold a caller long after the answer stopped being wanted.
            client = self.client.with_options(timeout=timeout or CHAT_TIMEOUT, max_retries=1)
            response = await client.chat.completions.create(**request)
            return _answered("OpenAI", shapes.openai_turn(response.model_dump()))
        except LLMError:
            raise
        except Exception as e:
            _raise_quota_or_rate_limit("OpenAI", e)

    async def close(self) -> None:
        """Close the underlying async client."""
        await self.client.close()


def _json_body(text: str) -> str:
    """The JSON in a reply that was asked to be JSON, without what a model puts around it.

    The Messages API has no JSON mode to ask for, so a reply may come in a
    Markdown fence or after a sentence. From the first brace or bracket to the
    last; text with neither is returned as it is, for the caller to refuse.
    """
    starts = [at for at in (text.find("{"), text.find("[")) if at >= 0]
    end = max(text.rfind("}"), text.rfind("]"))
    if not starts or end < min(starts):
        return text.strip()
    return text[min(starts) : end + 1]


class AnthropicProvider(LLMProvider):
    """Anthropic API provider (Claude models)."""

    def __init__(self, api_key: str, model: str = "claude-opus-5-5", base_url: str = ""):
        """Initialize the Anthropic async client."""
        try:
            from anthropic import AsyncAnthropic
        except ImportError as e:
            raise LLMProviderNotFoundError("anthropic - install with: pip install anthropic") from e

        kwargs: dict[str, Any] = {"api_key": api_key}
        if base_url:
            kwargs["base_url"] = base_url

        self.client = AsyncAnthropic(**kwargs)
        self.model = model

    async def generate(
        self,
        prompt: str,
        system_prompt: str | None = None,
        temperature: float = 0.3,
        max_tokens: int = 4096,
        response_format: str | None = None,
    ) -> str:
        """Generate a completion via the Anthropic Messages API."""
        kwargs: dict[str, Any] = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": temperature,
            "max_tokens": max_tokens,
        }

        if system_prompt:
            kwargs["system"] = system_prompt

        try:
            create = self.client.messages.create
            response = await create(**_accepted(create, kwargs))
            # The words are the text blocks: a reply may open with the model's
            # reasoning, a block of another kind that has no text.
            content = "".join(
                block.text
                for block in response.content
                if getattr(block, "type", "text") == "text" and getattr(block, "text", None)
            )
            if not content:
                raise LLMGenerationError("Empty response from Anthropic")
            return _json_body(content) if response_format == "json" else content.strip()
        except LLMError:
            raise
        except Exception as e:
            _raise_quota_or_rate_limit("Anthropic", e)

    async def chat(
        self,
        messages: Sequence[ChatMessage],
        tools: Sequence[ToolSpec],
        *,
        allow_tools: bool = True,
        timeout: float | None = None,
        temperature: float = 0.3,
        max_tokens: int = 4096,
    ) -> ModelTurn:
        """One turn through the Messages API, tool results as blocks of a user message."""
        request = shapes.anthropic_request(
            self.model,
            messages,
            tools,
            allow_tools=allow_tools,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        try:
            client = self.client.with_options(timeout=timeout or CHAT_TIMEOUT, max_retries=1)
            create = client.messages.create
            response = await create(**_accepted(create, request))
            # As it came and no more: these blocks go back to the API on the next turn.
            message = response.model_dump(mode="json", exclude_unset=True)
            stopped = shapes.anthropic_stopped_short(message)
            if stopped:
                raise LLMGenerationError(f"Anthropic: {stopped}")
            return _answered("Anthropic", shapes.anthropic_turn(message))
        except LLMError:
            raise
        except Exception as e:
            _raise_quota_or_rate_limit("Anthropic", e)

    async def close(self) -> None:
        """Close the underlying async client."""
        await self.client.close()


class GeminiProvider(LLMProvider):
    """Google Gemini API provider (google-genai SDK).

    Uses the current `google-genai` package; the legacy `google-generativeai`
    SDK reached end of life on 2025-11-30.
    """

    def __init__(self, api_key: str, model: str = "gemini-1.5-flash", base_url: str = ""):
        """Initialize the google-genai client."""
        try:
            from google import genai
            from google.genai import types
        except ImportError as e:
            raise LLMProviderNotFoundError("gemini - install with: pip install google-genai") from e

        self._types = types
        client_kwargs: dict[str, Any] = {"api_key": api_key}
        if base_url:
            client_kwargs["http_options"] = types.HttpOptions(base_url=base_url)
        self.client = genai.Client(**client_kwargs)
        self.model_name = model

    async def generate(
        self,
        prompt: str,
        system_prompt: str | None = None,
        temperature: float = 0.3,
        max_tokens: int = 4096,
        response_format: str | None = None,
    ) -> str:
        """Generate a completion via the Gemini API."""
        types = self._types
        config = types.GenerateContentConfig(
            system_instruction=system_prompt,
            temperature=temperature,
            max_output_tokens=max_tokens,
            response_mime_type=("application/json" if response_format == "json" else None),
        )

        try:
            response = await self.client.aio.models.generate_content(
                model=self.model_name,
                contents=prompt,
                config=config,
            )
            text: str | None = response.text
            if not text:
                raise LLMGenerationError("Empty response from Gemini")
            return text.strip()
        except LLMError:
            raise
        except Exception as e:
            _raise_quota_or_rate_limit("Gemini", e)

    async def chat(
        self,
        messages: Sequence[ChatMessage],
        tools: Sequence[ToolSpec],
        *,
        allow_tools: bool = True,
        timeout: float | None = None,
        temperature: float = 0.3,
        max_tokens: int = 4096,
    ) -> ModelTurn:
        """One turn through generate-content, tools declared as functions."""
        request = shapes.gemini_request(
            self.model_name,
            messages,
            tools,
            allow_tools=allow_tools,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        # The SDK counts this limit in milliseconds.
        request["config"]["http_options"] = {"timeout": int((timeout or CHAT_TIMEOUT) * 1000)}
        try:
            response = await self.client.aio.models.generate_content(**request)
            return _answered("Gemini", shapes.gemini_turn(response.model_dump()))
        except LLMError:
            raise
        except Exception as e:
            _raise_quota_or_rate_limit("Gemini", e)

    async def close(self) -> None:
        """Close the provider (Gemini keeps no persistent client)."""
        pass


class OllamaProvider(LLMProvider):
    """Ollama local LLM provider."""

    def __init__(
        self,
        model: str = "llama3.1",
        base_url: str = "http://localhost:11434",
        api_key: str = "",
    ):
        """Initialize the Ollama HTTP client."""
        try:
            import httpx
        except ImportError as e:
            raise LLMProviderNotFoundError(
                "ollama requires httpx - install with: pip install httpx"
            ) from e

        self.model = model
        self.base_url = self._resolve_base_url(base_url)
        self.client = httpx.AsyncClient(timeout=120.0)

    @staticmethod
    def _resolve_base_url(base_url: str) -> str:
        """Resolve base URL, auto-detecting Docker environment.

        When running inside Docker, localhost refers to the container itself.
        If Ollama runs on the host, we need host.docker.internal instead.
        """
        url = base_url.rstrip("/")

        # Auto-detect Docker: /.dockerenv exists inside containers
        if ("localhost" in url or "127.0.0.1" in url) and os.path.exists("/.dockerenv"):
            original = url
            url = url.replace("localhost", "host.docker.internal")
            url = url.replace("127.0.0.1", "host.docker.internal")
            logger.info(f"Docker detected: Ollama URL rewritten {original} -> {url}")

        return url

    async def generate(
        self,
        prompt: str,
        system_prompt: str | None = None,
        temperature: float = 0.3,
        max_tokens: int = 4096,
        response_format: str | None = None,
    ) -> str:
        """Generate a completion via the Ollama HTTP API."""
        payload: dict[str, Any] = {
            "model": self.model,
            "prompt": prompt,
            "stream": False,
            "options": {
                "temperature": temperature,
                "num_predict": max_tokens,
            },
        }

        if system_prompt:
            payload["system"] = system_prompt

        if response_format == "json":
            payload["format"] = "json"

        try:
            response = await self.client.post(
                f"{self.base_url}/api/generate",
                json=payload,
            )

            # Handle HTTP errors with Ollama-specific messages
            if response.status_code == 404:
                # Ollama returns 404 when the model is not found
                body = {}
                with contextlib.suppress(Exception):
                    body = response.json()
                error_msg = body.get("error", "")
                raise LLMGenerationError(
                    f"Ollama model '{self.model}' not found. "
                    f"Pull it first with: ollama pull {self.model}\n"
                    f"Available models: ollama list"
                    + (f" (detail: {error_msg})" if error_msg else "")
                )

            response.raise_for_status()
            data = response.json()
            text: str = data.get("response", "")
            if not text:
                raise LLMGenerationError("Empty response from Ollama")
            return text.strip()
        except LLMError:
            raise
        except Exception as e:
            msg = str(e).lower()
            if "connect" in msg or "refused" in msg:
                hint = (
                    f"Ollama connection failed at {self.base_url}. "
                    "Make sure Ollama is running ('ollama serve'). "
                )
                if os.path.exists("/.dockerenv"):
                    hint += (
                        "You are inside Docker: set LLM_BASE_URL=http://host.docker.internal:11434 "
                        "or use --add-host=host.docker.internal:host-gateway in docker run."
                    )
                else:
                    hint += "Check that Ollama is listening on the configured host/port."
                raise LLMGenerationError(hint) from e
            raise LLMGenerationError(f"Ollama generation failed: {e}") from e

    async def chat(
        self,
        messages: Sequence[ChatMessage],
        tools: Sequence[ToolSpec],
        *,
        allow_tools: bool = True,
        timeout: float | None = None,
        temperature: float = 0.3,
        max_tokens: int = 4096,
    ) -> ModelTurn:
        """One turn through ``/api/chat``; ``generate`` stays on ``/api/generate``."""
        request = shapes.ollama_request(
            self.model,
            messages,
            tools,
            allow_tools=allow_tools,
            temperature=temperature,
            max_tokens=max_tokens,
        )
        try:
            response = await self.client.post(
                f"{self.base_url}/api/chat", json=request, timeout=timeout or CHAT_TIMEOUT
            )
            if response.status_code == 404:
                raise LLMGenerationError(
                    f"Ollama model '{self.model}' not found. "
                    f"Pull it first with: ollama pull {self.model}"
                )
            if response.status_code == 400 and "does not support tools" in response.text:
                raise LLMGenerationError(
                    f"Ollama model '{self.model}' does not support tools: "
                    "the assistant needs a model that does"
                )
            response.raise_for_status()
            return _answered("Ollama", shapes.ollama_turn(response.json()))
        except LLMError:
            raise
        except Exception as e:
            raise LLMGenerationError(f"Ollama generation failed: {e}") from e

    async def close(self) -> None:
        """Close the Ollama HTTP client."""
        await self.client.aclose()


# Provider factory registry
PROVIDER_REGISTRY: dict[str, type[LLMProvider]] = {
    "openai": OpenAIProvider,
    "anthropic": AnthropicProvider,
    "gemini": GeminiProvider,
    "ollama": OllamaProvider,
}


def create_llm_provider(
    provider: str,
    api_key: str = "",
    model: str = "",
    base_url: str = "",
) -> LLMProvider:
    """Factory function to create an LLM provider.

    Args:
        provider: Provider name (openai, anthropic, gemini, ollama)
        api_key: API key
        model: Model name
        base_url: Custom base URL

    Returns:
        Configured LLMProvider instance

    Raises:
        LLMProviderNotFoundError: If provider is unknown
    """
    provider_lower = provider.lower()

    if provider_lower not in PROVIDER_REGISTRY:
        available = ", ".join(PROVIDER_REGISTRY.keys())
        raise LLMProviderNotFoundError(f"{provider}. Available providers: {available}")

    cls = PROVIDER_REGISTRY[provider_lower]

    # Resolve api_key: config first, then provider-specific env vars (ollama has none)
    resolved_api_key = api_key
    if not resolved_api_key and provider_lower in _PROVIDER_ENV_VARS:
        resolved_api_key = os.environ.get(_PROVIDER_ENV_VARS[provider_lower], "")

    kwargs: dict[str, Any] = {}
    if resolved_api_key:
        kwargs["api_key"] = resolved_api_key
    if model:
        kwargs["model"] = model
    if base_url:
        kwargs["base_url"] = base_url

    # openai, anthropic, gemini require api_key
    if provider_lower in _PROVIDER_ENV_VARS and not kwargs.get("api_key"):
        raise LLMProviderNotFoundError(
            f"LLM provider '{provider_lower}' requires an API key. "
            f"Set it in config (settings.llm.api_key) or set the "
            f"{_PROVIDER_ENV_VARS[provider_lower]} environment variable."
        )

    logger.info(f"Creating LLM provider: {provider_lower} (model={model or 'default'})")

    return cls(**kwargs)


class LLMClient:
    """High-level LLM client that wraps a provider with config defaults.

    Usage:
        client = LLMClient.from_config(config)
        result = await client.generate("Describe this table...")
    """

    def __init__(
        self,
        provider: LLMProvider,
        temperature: float = 0.3,
        max_tokens: int = 4096,
    ):
        """Store the provider and default generation parameters."""
        self.provider = provider
        self.temperature = temperature
        self.max_tokens = max_tokens

    @classmethod
    def from_config(cls, config: Any, slot: str = "reasoning") -> "LLMClient":
        """Create LLMClient from Settings.

        Args:
            config: Settings instance
            slot: Which model of config.settings.llm to use (see ``LLM_SLOTS``)

        Returns:
            Configured LLMClient
        """
        llm_config = config.settings.llm.resolve(slot)
        provider = create_llm_provider(
            provider=llm_config.provider,
            api_key=llm_config.api_key,
            model=llm_config.model,
            base_url=llm_config.base_url,
        )
        return cls(
            provider=provider,
            temperature=llm_config.temperature,
            max_tokens=llm_config.max_tokens,
        )

    async def generate(
        self,
        prompt: str,
        system_prompt: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        response_format: str | None = None,
    ) -> str:
        """Generate text using the configured provider."""
        t0 = time.monotonic()
        logger.debug(
            f"LLM request: format={response_format}, "
            f"prompt_len={len(prompt)}, temp={self.temperature if temperature is None else temperature}"
        )
        result = await self.provider.generate(
            prompt=prompt,
            system_prompt=system_prompt,
            # 0 is a temperature: only None means "as configured".
            temperature=self.temperature if temperature is None else temperature,
            max_tokens=self.max_tokens if max_tokens is None else max_tokens,
            response_format=response_format,
        )
        elapsed = time.monotonic() - t0
        logger.debug(f"LLM response: {len(result)} chars in {elapsed:.1f}s")
        return result

    async def generate_json(
        self,
        prompt: str,
        system_prompt: str | None = None,
    ) -> str:
        """Generate JSON response."""
        return await self.generate(
            prompt=prompt,
            system_prompt=system_prompt,
            response_format="json",
        )

    async def chat(
        self,
        messages: Sequence[ChatMessage],
        tools: Sequence[ToolSpec],
        *,
        allow_tools: bool = True,
        timeout: float | None = None,
    ) -> ModelTurn:
        """One turn of a conversation with tools, at the configured temperature and length.

        Only sizes and timings are logged: a message may carry rows.
        """
        t0 = time.monotonic()
        turn = await self.provider.chat(
            messages,
            tools,
            allow_tools=allow_tools,
            timeout=timeout,
            temperature=self.temperature,
            max_tokens=self.max_tokens,
        )
        logger.debug(
            f"LLM chat: {len(messages)} messages, {len(turn.tool_calls)} tool calls, "
            f"{len(turn.text)} chars in {time.monotonic() - t0:.1f}s"
        )
        return turn

    async def close(self) -> None:
        """Close the provider connection."""
        await self.provider.close()
