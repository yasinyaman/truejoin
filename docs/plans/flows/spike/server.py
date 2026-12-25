"""PoC server: serves the test page under the Truejoin console's own CSP.

Port 8811: the "console" (CSP copied from truejoin/adapters/inbound/http/console/__init__.py).
Port 8812: another origin, standing in for a Superset to frame.
"""

from __future__ import annotations

import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(sys.argv[1])  # scripts dir (page + test js)
PKGS = Path(sys.argv[2])  # extracted npm tarballs

CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; "
    "font-src 'self'; "
    "base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
)
VENDOR = {
    "cytoscape.mjs": "cytoscape-3.35.1/package/dist/cytoscape.esm.min.mjs",
    "elk.js": "elkjs-0.12.2/package/lib/elk.bundled.js",
    "dagre.mjs": "dagrejs-dagre-3.1.5/package/dist/dagre.esm.js",
    "echarts.mjs": "echarts-6.1.0/package/dist/echarts.esm.min.mjs",
    "d3.js": "d3-7.9.2/package/dist/d3.min.js",
}
TYPES = {".json": "application/json", ".html": "text/html", ".js": "text/javascript", ".mjs": "text/javascript", ".css": "text/css"}


class Console(BaseHTTPRequestHandler):
    def log_message(self, *args):  # quiet
        pass

    def _send(self, status, body, ctype, extra=None):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/stream":
            if self.headers.get("X-API-Key") != "k":
                return self._send(401, b'{"detail":"no key"}', "application/json")
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Content-Security-Policy", CSP)
            self.send_header("Cache-Control", "no-cache")
            self.end_headers()
            for i in range(5):
                self.wfile.write(f"id: {i}\nevent: delta\ndata: {{\"seq\": {i}}}\n\n".encode())
                self.wfile.flush()
                time.sleep(0.05)
            return None
        if path.startswith("/v/"):
            name = path[3:]
            if name not in VENDOR:
                return self._send(404, b"", "text/plain")
            file = PKGS / VENDOR[name]
        else:
            file = ROOT / ("page.html" if path == "/" else path.lstrip("/"))
            if not file.is_file() or ROOT not in file.resolve().parents:
                return self._send(404, b"", "text/plain")
        return self._send(200, file.read_bytes(), TYPES.get(file.suffix, "application/octet-stream"))


class Other(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        body = b"<!doctype html><title>other</title><p>other origin</p>"
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


if __name__ == "__main__":
    a = ThreadingHTTPServer(("127.0.0.1", 8811), Console)
    b = ThreadingHTTPServer(("127.0.0.1", 8812), Other)
    threading.Thread(target=b.serve_forever, daemon=True).start()
    a.serve_forever()
