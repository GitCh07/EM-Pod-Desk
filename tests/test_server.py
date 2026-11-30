import json
import threading
import urllib.request
import urllib.error
from http.client import HTTPConnection
import pytest
from pod_desk.config import load_config
from pod_desk import server


class FakeRefresher:
    def __init__(self):
        self.n = 0

    def trigger(self):
        self.n += 1
        return "started" if self.n == 1 else "already running"

    def status(self):
        return {"running": self.n > 0, "last_built": None, "started_at": None, "last_error": None}


@pytest.fixture
def srv(tmp_path):
    cfg = load_config(env={"FRED_API_KEY": "SECRETKEY123", "EDGAR_USER_AGENT": "Me me@x.com"})
    cfg.snapshot_path = tmp_path / "snapshot.json"
    static = tmp_path / "static"
    static.mkdir()
    (static / "index.html").write_text("<!doctype html><title>t</title>")
    (tmp_path / ".env").write_text("FRED_API_KEY=SECRETKEY123")
    s = server.make_server(cfg, FakeRefresher(), 0, static_dir=static)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield cfg, s
    s.shutdown()


def get(s, path, method="GET"):
    c = HTTPConnection("127.0.0.1", s.server_address[1], timeout=5)
    c.request(method, path)
    r = c.getresponse()
    return r.status, r.read().decode()


def test_snapshot_route_building_then_ready(srv):
    cfg, s = srv
    code, body = get(s, "/api/snapshot")
    assert code == 200 and json.loads(body) == {"status": "building"}
    cfg.snapshot_path.write_text('{"built_at": "x"}')
    assert json.loads(get(s, "/api/snapshot")[1]) == {"built_at": "x"}


def test_refresh_route_single_flight(srv):
    _, s = srv
    assert json.loads(get(s, "/api/refresh", "POST")[1])["status"] == "started"
    assert json.loads(get(s, "/api/refresh", "POST")[1])["status"] == "already running"


def test_status_route(srv):
    _, s = srv
    body = json.loads(get(s, "/api/status")[1])
    assert body["secrets_missing"] == [] and "running" in body


def test_index_and_static(srv):
    _, s = srv
    assert get(s, "/")[0] == 200
    assert get(s, "/static/index.html")[0] == 200
    assert get(s, "/static/nope.js")[0] == 404


def test_static_traversal_blocked(srv):
    _, s = srv
    assert get(s, "/static/../.env")[0] == 404
    assert get(s, "/static/%2e%2e/.env")[0] == 404


def test_binds_localhost_only(srv):
    _, s = srv
    assert s.server_address[0] == "127.0.0.1"


def test_key_never_served(srv):
    cfg, s = srv
    cfg.snapshot_path.write_text('{"built_at": "x"}')
    for path in ("/", "/api/snapshot", "/api/status", "/static/index.html", "/static/../.env"):
        assert "SECRETKEY123" not in get(s, path)[1]


def raw(s, method, path, headers):
    c = HTTPConnection("127.0.0.1", s.server_address[1], timeout=5)
    c.putrequest(method, path, skip_host=True)
    for k, v in headers.items():
        c.putheader(k, v)
    c.endheaders()
    r = c.getresponse()
    return r.status, r.read().decode()


def test_cross_site_post_rejected(srv):
    _, s = srv
    port = s.server_address[1]
    assert raw(s, "POST", "/api/refresh", {"Host": f"127.0.0.1:{port}", "Origin": "https://evil.example"})[0] == 403
    assert raw(s, "POST", "/api/refresh", {"Host": f"127.0.0.1:{port}", "Origin": f"http://127.0.0.1:{port}"})[0] == 200


def test_foreign_host_rejected(srv):
    _, s = srv
    assert raw(s, "GET", "/api/snapshot", {"Host": "attacker.example:8770"})[0] == 403
    assert raw(s, "GET", "/api/snapshot", {"Host": f"localhost:{s.server_address[1]}"})[0] == 200
