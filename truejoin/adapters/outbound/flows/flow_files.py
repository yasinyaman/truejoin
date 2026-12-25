"""Flow definitions as YAML: read from text, and written so a person can review the file."""

from typing import Any

import yaml
from pydantic import ValidationError

from truejoin.adapters.outbound.flows.yaml_text import YamlRefused, read_no_key_twice
from truejoin.domain.flows.flow import Flow, FlowError


def read_flow(text: str, source: str = "flow") -> Flow:
    """The flow in ``text``.

    A key or a value YAML takes for something else (a bare ``no`` is a
    boolean) is refused with its place, not guessed at; so is a key written
    twice, of which YAML would take the last.

    Raises:
        FlowError: When it is not YAML, not a mapping, or does not hold
            together; ``source`` says which file.
    """
    try:
        raw: Any = read_no_key_twice(text)
    except YamlRefused as e:
        raise FlowError(f"{source}: {e}") from None
    except yaml.YAMLError as e:
        raise FlowError(f"{source}: not YAML ({e})") from e
    if not isinstance(raw, dict):
        raise FlowError(f"{source}: a flow is a mapping")
    try:
        return Flow.model_validate(raw)
    except ValidationError as e:
        first = e.errors()[0]
        place = ".".join(str(part) for part in first["loc"])
        message = f"{place}: {first['msg']}" if place else str(first["msg"])
        raise FlowError(f"{source}: {message}") from e


def write_flow(flow: Flow) -> str:
    """``flow`` as YAML that :func:`read_flow` reads back to the same flow.

    Texts and evidence are written the short way (``title: {en: ...}``,
    ``evidence: human``) and what is empty or default is left out, so the
    file shows what somebody decided.
    """
    return yaml.safe_dump(
        _slim(flow.model_dump(mode="json", by_alias=True, exclude_defaults=True)),
        allow_unicode=True,
        sort_keys=False,
        width=100,
    )


def _slim(value: Any, key: str = "") -> Any:
    """Shorten texts and evidence, and drop what became empty.

    By the key they stand under: an object may itself be called ``texts``.
    """
    if isinstance(value, dict):
        if key in ("title", "reason") and set(value) == {"texts"}:
            return value["texts"]
        if key == "evidence" and set(value) == {"source"}:
            return value["source"]
        slim = {name: _slim(item, name) for name, item in value.items()}
        return {name: item for name, item in slim.items() if item not in ({}, [], None)}
    if isinstance(value, list):
        return [_slim(item) for item in value]
    return value
