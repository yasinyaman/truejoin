"""Point 7: a server (8885) whose certified flows carry the most hostile text that validation lets
through: markup in every title, the certifier, the name of a table and a column; a stage called
`constructor`; a place of 3,000 letters; a position the definition may have and a PUT may not.
    PYTHONPATH=. .venv/bin/python e1_hostile.py       (database screen_evil_8885)"""
import asyncio, importlib.util, os, shutil, subprocess, sys
from pathlib import Path
import yaml
HERE = Path(__file__).resolve().parent; spec = importlib.util.spec_from_file_location("s", HERE / "serve_sec.py"); sec = importlib.util.module_from_spec(spec); spec.loader.exec_module(sec)
X = '"><img src=x onerror=alert(1)><script>alert(2)</script><svg onload=alert(3)>{{7*7}}${alert(4)}'
T, COL = '<img src=x onerror=alert(5)>', 'id"><script>alert(6)</script>'
q = lambda n: '"' + n.replace('"', '""') + '"'
ROWS = [f"CREATE TABLE {q(T)} ({q(COL)} INTEGER PRIMARY KEY, a TIMESTAMP, b TIMESTAMP, c TIMESTAMP, amount NUMERIC)"] + [
    f"INSERT INTO {q(T)} VALUES ({n}, now() - interval '{20-n} days', now() - interval '{15-n} days', now() - interval '{12-n} days', {n}00)" for n in range(1, 11)]
def flow(name, stages, **more):
    return {"format": "truejoin-flow/0", "name": name, "dialect": "postgres", "follows": "thing", "title": {"en": X, "tr": X},
        "objects": {"thing": {"table": T, "key": COL, "title": {"en": X, "tr": X}}},
        "stages": [{"object": "thing", "kind": "milestones", "evidence": {"source": "human", "note": X} if False else "human", "title": {"en": X + s["id"], "tr": X}, **s} for s in stages],
        "measures": {"amount": {"object": "thing", "expr": "amount", "title": {"en": X, "tr": X}}}, "late": [{"stage": "last", "after": [{"object": "thing", "column": "b"}], "evidence": "human"}], "goal": "last", **more}
abc = lambda *n: [{"id": i, "at": c} for i, c in zip(n, "abc")]
FLOWS = {
    "a-markup": flow("a-markup", [{**s, "place": p} for s, p in zip(abc("first", "second", "last"), ("one", "one", "two"))], layout={"icons": {"one": "box", "last": "user"}}),
    "b-constructor": flow("b-constructor", abc("constructor", "second", "last")),
    "c-long": flow("c-long", [{**s, "place": p} for s, p in zip(abc("first", "second", "last"), ("p" * 3000, "p" * 3000, "two"))]),
    "d-far": flow("d-far", abc("first", "second", "last"), layout={"positions": {"first": [0, 0], "second": [240, 0], "last": [480, 1e300]}}),
    "e-newline": flow("e-newline", [{**s, "place": p} for s, p in zip(abc("first", "second", "last"), ("vendor", "vendor\n", "two"))]),
}
if __name__ == "__main__":
    folder = Path("/tmp/sec-a2/8885"); shutil.rmtree(folder, ignore_errors=True); folder.mkdir(parents=True)
    asyncio.run(sec.screen.database("screen_evil_8885", ROWS))
    raw = yaml.safe_load(sec.config(1, 8885, 8885, True)); raw["databases"] = [{**raw["databases"][0], "name": "evil", "database": "screen_evil_8885"}]; raw["settings"]["masking"] = {"enabled": False}
    (folder / "config.yaml").write_text(yaml.safe_dump(raw, sort_keys=False)); tj = str(Path(sys.executable).with_name("truejoin"))
    env = {**os.environ, "APP_ENV": "development", "TRUEJOIN_SECRET_KEY": "sample-secret-for-the-security-check-only-0000"}
    for name, one in FLOWS.items():
        (folder / f"{name}.yaml").write_text(yaml.safe_dump(one, sort_keys=False, allow_unicode=True))
        done = subprocess.run([tj, "flow", "-c", "config.yaml", "certify", "-d", "evil", "-f", f"{name}.yaml", "--by", X], cwd=folder, env=env, capture_output=True, text=True, timeout=90)
        print("==", name, "exit", done.returncode); print("\n".join(l[:200] for l in done.stdout.splitlines()[-22:])); print(done.stderr[-600:] if done.returncode else "")
        sys.stdout.flush()
    os.chdir(folder); os.execve(tj, [tj, "serve", "-c", "config.yaml", "--host", "127.0.0.1", "--port", "8885"], env)
