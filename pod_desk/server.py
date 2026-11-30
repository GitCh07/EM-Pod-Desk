"""Local HTTP server: the page, its static files and a small JSON API. Binds to 127.0.0.1 only."""
import json
import mimetypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

from .config import ROOT

STATIC = ROOT / "static"


def make_server(cfg, refresher, port, static_dir=STATIC):
    static_dir = Path(static_dir).resolve()

    class Handler(BaseHTTPRequestHandler):
        def _send(self, code, body, ctype="application/json"):
            data = body if isinstance(body, bytes) else body.encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _json(self, obj, code=200):
            self._send(code, json.dumps(obj))

        def do_GET(self):
            path = unquote(urlparse(self.path).path)
            if path == "/api/snapshot":
                p = Path(cfg.snapshot_path)
                return self._send(200, p.read_bytes()) if p.exists() else self._json({"status": "building"})
            if path == "/api/status":
                return self._json({**refresher.status(), "secrets_missing": cfg.secrets_missing})
            if path == "/":
                path = "/static/index.html"
            if path.startswith("/static/"):
                f = (static_dir / path[len("/static/"):]).resolve()
                if f.is_file() and static_dir in f.parents:
                    return self._send(200, f.read_bytes(), mimetypes.guess_type(f.name)[0] or "application/octet-stream")
            self._json({"error": "not found"}, 404)

        def do_POST(self):
            if urlparse(self.path).path == "/api/refresh":
                return self._json({"status": refresher.trigger()})
            self._json({"error": "not found"}, 404)

        def log_message(self, *args):
            pass

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)
