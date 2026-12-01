"""Local HTTP server: the page, its static files and a small JSON API. Binds to 127.0.0.1 only."""
import json
import mimetypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

import logging

from .config import ROOT
from .jsonsafe import clean

log = logging.getLogger("pod_desk")

STATIC = ROOT / "static"


def make_server(cfg, refresher, port, static_dir=STATIC, watch=None):
    static_dir = Path(static_dir).resolve()
    allowed = set()   # filled once the port is known

    class Handler(BaseHTTPRequestHandler):
        def _foreign(self):
            """Only this machine's own page may talk to the desk: blocks DNS-rebinding reads (Host) and
            cross-site POSTs from other tabs (Origin)."""
            if self.headers.get("Host", "") not in allowed:
                return True
            origin = self.headers.get("Origin")
            return origin is not None and origin.split("://", 1)[-1] not in allowed

        def _send(self, code, body, ctype="application/json"):
            data = body if isinstance(body, bytes) else body.encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _json(self, obj, code=200):
            self._send(code, json.dumps(clean(obj), allow_nan=False))

        def do_GET(self):
            if self._foreign():
                return self._json({"error": "forbidden"}, 403)
            path = unquote(urlparse(self.path).path)
            if path == "/api/snapshot":
                p = Path(cfg.snapshot_path)
                return self._send(200, p.read_bytes()) if p.exists() else self._json({"status": "building"})
            if path == "/api/watchlist":
                try:
                    return self._json({"items": watch.items() if watch else []})
                except Exception as e:   # say what broke instead of dropping the connection
                    log.exception("watchlist")
                    return self._json({"error": f"{type(e).__name__}: {e}"}, 500)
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
            if self._foreign():
                return self._json({"error": "forbidden"}, 403)
            if urlparse(self.path).path == "/api/refresh":
                return self._json({"status": refresher.trigger()})
            if urlparse(self.path).path == "/api/watchlist" and watch:
                n = int(self.headers.get("Content-Length") or 0)
                if not 0 < n <= 2048:
                    return self._json({"error": "bad request"}, 400)
                try:
                    body = json.loads(self.rfile.read(n))
                    act = {"add": watch.add, "remove": watch.remove}[body.get("action")]
                    return self._json({"status": act(body.get("ticker"))})
                except (ValueError, KeyError, AttributeError, TypeError) as e:
                    return self._json({"error": str(e) if isinstance(e, ValueError) and not isinstance(e, json.JSONDecodeError) else "bad request"}, 400)
            self._json({"error": "not found"}, 404)

        def log_message(self, *args):
            pass

    srv = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    p = srv.server_address[1]
    allowed.update({f"127.0.0.1:{p}", f"localhost:{p}"})
    return srv
