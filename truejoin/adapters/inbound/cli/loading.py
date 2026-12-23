"""The configuration file as a command reads it.

What a command runs on is ``container.settings``: the file's settings with the console's
over them. The file's own, from here, are for building that container and for the few
commands whose subject is the file (``tests/unified/test_commands_use_console_settings.py``
names them all).
"""

import click
import yaml
from pydantic import ValidationError

from truejoin.application.settings import Settings
from truejoin.application.settings_service import readable
from truejoin.bootstrap import load_settings


def load(config_path: str) -> Settings:
    """The file's settings; one that cannot be loaded is said in one line.

    pydantic's own text is not printed: it quotes what it was given, secrets included.
    """
    try:
        return load_settings(config_path)
    except ValidationError as e:
        why = " ".join(readable(e).split())
    except (OSError, ValueError, yaml.YAMLError) as e:
        why = str(e)
    raise click.ClickException(f"{config_path}: {why}")
