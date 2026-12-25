"""YAML a person wrote, read more strictly than YAML asks.

A key written twice is the last one to YAML, and nothing says that the first was there: it is
refused, in a definition and in a preset. A preset may use no alias and no merge key either,
with which a few hundred bytes can ask for hours of work.

Both are looked for as the text is read and before any value is made of it: a merge changes
the mapping it merges, which would then seem to write a key twice.
"""

from __future__ import annotations

from typing import Any

import yaml

from truejoin.domain.flows.rules import shown

_MERGE = "tag:yaml.org,2002:merge"
#: Keys that are what they are written as: text, and a bare ``=``.
_AS_WRITTEN = ("tag:yaml.org,2002:str", "tag:yaml.org,2002:value")


class YamlRefused(ValueError):
    """YAML that uses what is not taken here. Quotes no more of it than one key, shortened."""


class _NoKeyTwice(yaml.SafeLoader):
    def compose_mapping_node(self, anchor: Any) -> Any:
        node = super().compose_mapping_node(anchor)
        seen: set[Any] = set()
        for key, _ in node.value:
            # Several merges are several mappings, and what is no scalar can be no key.
            if key.tag == _MERGE or not isinstance(key, yaml.ScalarNode):
                continue
            name = key.value if key.tag in _AS_WRITTEN else self.construct_object(key, deep=True)
            if name in seen:
                raise YamlRefused(f"writes the key {shown(name)} twice")
            seen.add(name)
        return node


class _Plain(_NoKeyTwice):
    def compose_node(self, parent: Any, index: Any) -> Any:
        if self.check_event(yaml.AliasEvent):
            raise YamlRefused("uses an alias (*), which a preset may not")
        return super().compose_node(parent, index)

    def compose_mapping_node(self, anchor: Any) -> Any:
        node = super().compose_mapping_node(anchor)
        if any(key.tag == _MERGE for key, _ in node.value):
            raise YamlRefused("uses a merge key (<<), which a preset may not")
        return node


def read_no_key_twice(text: str) -> Any:
    """What ``text`` says.

    Raises:
        YamlRefused: A mapping of it writes a key twice.
        yaml.YAMLError: It is not YAML.
    """
    return yaml.load(text, Loader=_NoKeyTwice)  # noqa: S506 - a SafeLoader


def read_plain(text: str) -> Any:
    """What ``text`` says, with no alias and no merge key in it.

    Raises:
        YamlRefused: It uses one, or writes a key twice.
        yaml.YAMLError: It is not YAML.
    """
    return yaml.load(text, Loader=_Plain)  # noqa: S506 - a SafeLoader
