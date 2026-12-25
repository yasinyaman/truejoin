"""The two ways of THRESHOLDS.md over the store as it is, and the product's app served on one.

python kept.py <today|A|B> <port>     (in a folder of serve.py's, with its environment)
"""

from __future__ import annotations

import sys

from truejoin.adapters.outbound.flows.flow_store import FileFlowStore
from truejoin.ports.flow_store import StoredFlow

read_anew = FileFlowStore._read


class _Keeping(FileFlowStore):
    def __init__(self, folder) -> None:
        super().__init__(folder)
        self.kept: dict[str, tuple[object, StoredFlow]] = {}

    def mark(self, path) -> object:
        raise NotImplementedError

    def _read(self, path):
        try:
            mark = self.mark(path)
        except OSError:
            self.kept.pop(path.name, None)
            return read_anew(self, path)
        kept = self.kept.get(path.name)
        if kept is not None and kept[0] == mark:
            return kept[1]
        self.kept.pop(path.name, None)
        stored = read_anew(self, path)
        try:  # written while it was read: which of the two was read is not known
            if self.mark(path) == mark:
                self.kept[path.name] = (mark, stored)
        except OSError:
            pass
        return stored

    def _files(self):
        found = super()._files()
        here = {path.name for path in self._folder.glob("*.yaml")}
        for name in list(self.kept):
            if name not in here:
                self.kept.pop(name, None)
        return found


class ByStamp(_Keeping):
    def mark(self, path):
        at = path.stat()
        return (at.st_ino, at.st_size, at.st_mtime_ns, at.st_ctime_ns)


class ByBytes(_Keeping):
    def mark(self, path):
        return path.read_bytes()


WAYS = {"today": FileFlowStore, "A": ByStamp, "B": ByBytes}


def app_on(way: type[FileFlowStore]):
    """The product's app, whose container is given ``way`` for its store."""
    import truejoin.bootstrap as bootstrap
    from truejoin.adapters.inbound.http.app import create_app
    from truejoin.application.settings import RuntimeEnv

    def container():
        bootstrap.FileFlowStore = way
        built = bootstrap.build_container(bootstrap.load_settings("config.yaml"))
        return built

    return create_app(container_factory=container, env=RuntimeEnv.from_environ())


if __name__ == "__main__":
    import uvicorn

    asked = WAYS[sys.argv[1]]

    class Served(asked):
        def all(self):
            if not getattr(self, "told", False):
                self.told = True
                print(f"STORE {sys.argv[1]} {asked.__name__}", flush=True)
            return super().all()

    uvicorn.run(app_on(Served), host="127.0.0.1", port=int(sys.argv[2]), log_level="warning")
