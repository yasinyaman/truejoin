"""The whole-system check's sample setup: three made-up databases on a local PostgreSQL, the
flows certified by command, and the configuration beside this file.

    PYTHONPATH=. uv run --frozen python docs/plans/flows/evidence/phase-a2/whole/setup.py

It uses serve.py's worlds (their dates moved to today) under the port number 8891, and the
image's smoke data as a fourth database. Every key and password is a made-up sample; the
console stores' key is a throwaway one made for the run (TRUEJOIN_SECRET_KEY).
"""

from __future__ import annotations

import asyncio
import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import asyncpg

HERE = Path(__file__).parent
ROOT = HERE.parents[5]
SYS = Path("/tmp/phase-a2/sys")
spec = importlib.util.spec_from_file_location("serve", ROOT / "docs/plans/flows/spike/screen/serve.py")
serve = importlib.util.module_from_spec(spec)
spec.loader.exec_module(serve)


async def smoke() -> None:
    into = {"host": "127.0.0.1", "port": 5544, "user": "flows", "password": "flows"}
    maker = await asyncpg.connect(**into, database="flows")
    await maker.execute("DROP DATABASE IF EXISTS a2smoke WITH (FORCE)")
    await maker.execute("CREATE DATABASE a2smoke")
    await maker.close()
    filled = await asyncpg.connect(**into, database="a2smoke")
    await filled.execute((ROOT / "docker/smoke/init.sql").read_text(encoding="utf-8"))
    await filled.close()


def main() -> None:
    definitions = asyncio.run(serve.load(8891))
    asyncio.run(smoke())
    # TRUEJOIN_SECRET_KEY: a throwaway Fernet key of the run, from the environment.
    env = {**os.environ, "APP_ENV": "development", "PYTHONPATH": str(ROOT)}
    truejoin = str(Path(sys.executable).with_name("truejoin"))
    for name, flows in definitions.items():
        for number, text in enumerate(flows):
            file = SYS / f"{name}-{number}.yaml"
            file.write_text(text, encoding="utf-8")
            done = subprocess.run(
                [truejoin, "flow", "-c", str(HERE / "config.yaml"), "certify", "-d", name, "-f", str(file), "--by", "ayse"],
                cwd=SYS, env=env, capture_output=True, text=True,
            )
            print(name, number, "certified" if done.returncode == 0 else done.stdout[-1500:] + done.stderr[-800:])


if __name__ == "__main__":
    main()
