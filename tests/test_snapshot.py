import json
import threading
import time
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
import pytest
from pod_desk.config import load_config
from pod_desk.store import Store
from pod_desk import precompute, snapshot
from tests.fake import FakeProvider, TODAY

NUMERIC_OK_KEYS = {"n_states", "n", "months", "share", "rank", "count", "ok", "failed"}


def walk(obj, ancestors=()):
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from walk(v, ancestors + ((k, obj),))
    elif isinstance(obj, list):
        for v in obj:
            yield from walk(v, ancestors)
    elif isinstance(obj, (int, float)) and not isinstance(obj, bool):
        yield obj, ancestors


def test_every_number_is_traceable(built):
    _, _, snap = built
    bad = []
    for v, anc in walk(snap):
        key = anc[-1][0] if anc else None
        if key in NUMERIC_OK_KEYS:
            continue
        if any(("source" in d and "url" in d and "asof" in d) or "inputs_asof" in d for _, d in anc):
            continue
        bad.append(".".join(str(k) for k, _ in anc))
    assert not bad, bad[:10]


def test_snapshot_keys_and_json(built):
    cfg, _, snap = built
    for k in ("built_at", "asof", "secrets_missing", "regime", "sleeves", "drivers", "beta_table", "sign_check",
              "movers", "alerts", "unavailable", "benchmarks"):
        assert k in snap
    assert json.loads(cfg.snapshot_path.read_text())["built_at"] == snap["built_at"]
    assert len(snap["sleeves"]) == 12 and snap["regime"]["label"]


def test_proxy_label_uses_prospectus_benchmark(built):
    s = next(s for s in built[2]["sleeves"] if s["proxy"] == "EMB")
    assert s["proxy_label"] == "EMB price, proxy for Test EMB Index"


def test_movers_have_price_and_returns(built):
    m = next(m for m in built[2]["movers"] if m["proxy"] == "EEM")
    for k in ("price", "d1", "w1", "m1"):
        assert m[k]["source"] and m[k]["asof"] and m[k]["glossary_id"]


def test_short_history_sleeve_unavailable_or_scored(built):
    s = next(s for s in built[2]["sleeves"] if s["proxy"] == "EMXC")
    assert s["score"]["value"] is not None or s["unavailable"]


def test_failed_source_does_not_block_others(tmp_path):
    cfg = load_config(env={"FRED_API_KEY": "k", "EDGAR_USER_AGENT": "a b@c.com"})
    cfg.db_path, cfg.snapshot_path = tmp_path / "c.sqlite", tmp_path / "s.json"
    snap = precompute.refresh(cfg, FakeProvider(fail={"FRED"}), Store(cfg.db_path), TODAY)
    assert all(m["d1"]["value"] is not None for m in snap["movers"])
    d = next(d for d in snap["drivers"] if d["id"] == "usd_em")
    assert d["current"]["unavailable"] == "HTTP 500"
    assert any(u["what"] == "EM dollar index" for u in snap["unavailable"])


def test_missing_key_reason_reaches_snapshot(tmp_path):
    cfg = load_config(env={})
    cfg.db_path, cfg.snapshot_path = tmp_path / "c.sqlite", tmp_path / "s.json"
    from pod_desk.providers.free import Provider
    class NoNet(Provider):
        def prices(self, ticker, start, adjusted=True):
            return FakeProvider().prices(ticker, start, adjusted)
        def series(self, source, id, start):
            return super().series(source, id, start) if source == "FRED" else FakeProvider().series(source, id, start)
    snap = precompute.refresh(cfg, NoNet(cfg), Store(cfg.db_path), TODAY)
    assert snap["secrets_missing"] == ["FRED_API_KEY", "EDGAR_USER_AGENT"]
    d = next(d for d in snap["drivers"] if d["id"] == "ust10")
    assert d["current"]["unavailable"] == "FRED_API_KEY not set"
    b = next(s for s in snap["sleeves"] if s["proxy"] == "EEM")
    assert b["proxy_label"] == "EEM price, proxy for its prospectus benchmark (Unavailable: EDGAR_USER_AGENT not set)"


def test_atomic_write(tmp_path, monkeypatch):
    p = tmp_path / "s.json"
    p.write_text('{"old": 1}')
    def boom(*a, **k):
        raise RuntimeError("mid-write")
    monkeypatch.setattr(precompute.json, "dumps", boom)
    with pytest.raises(RuntimeError):
        precompute.write_atomic(p, {"new": 1})
    assert json.loads(p.read_text()) == {"old": 1}


def test_regime_change_alert():
    prev = {"regime": {"label": "Risk-on, weak dollar"}}
    snap = {"regime": {"label": "Risk-off, strong dollar"}, "drivers": [], "sign_check": [], "sleeves": [], "data_checks": []}
    alerts = snapshot.alerts(snap, prev)
    assert any("Risk-off, strong dollar" in a["text"] and "Risk-on" in a["text"] for a in alerts)


def test_z_alert_and_stale_alert():
    snap = {"regime": {"label": None}, "sign_check": [], "sleeves": [], "data_checks": [],
            "drivers": [{"id": "vxeem", "label": "EM vol", "z": 2.4, "stale": False}, {"id": "oil", "label": "Brent", "z": 0.1, "stale": True}]}
    texts = [a["text"] for a in snapshot.alerts(snap, None)]
    assert any("EM vol" in t and "2.4" in t for t in texts) and any("Brent" in t and "stale" in t.lower() for t in texts)


def test_single_flight(tmp_path):
    started = threading.Event()
    release = threading.Event()
    def slow():
        started.set()
        release.wait(5)
    r = precompute.Refresher(job=slow)
    assert r.trigger() == "started"
    started.wait(2)
    assert r.trigger() == "already running"
    release.set()
    for _ in range(50):
        if not r.status()["running"]:
            break
        time.sleep(0.05)
    assert r.status()["running"] is False


def test_due_logic():
    ny = ZoneInfo("America/New_York")
    at = (2, 17)
    now = datetime(2026, 11, 30, 3, 0, tzinfo=ny)
    assert precompute.due(now, None, at) is True                                         # never built
    assert precompute.due(now, datetime(2026, 11, 30, 2, 20, tzinfo=ny), at) is False      # built after tonight's slot
    assert precompute.due(now, datetime(2026, 11, 29, 2, 20, tzinfo=ny), at) is True       # missed tonight's slot
    assert precompute.due(datetime(2026, 11, 30, 1, 0, tzinfo=ny), datetime(2026, 11, 29, 2, 20, tzinfo=ny), at) is False


def test_benchmark_lookups_have_a_deadline():
    import time as _t
    class Slow:
        calls = []
        def benchmark(self, ticker, store=None):
            self.calls.append(ticker)
            _t.sleep(5)
            return {"ticker": ticker, "index_name": "X Index", "error": None}
    p = Slow()
    t0 = _t.monotonic()
    out = precompute.benchmarks(p, None, ["EEM", "EMB", "EMLC"], per_lookup=0.2)
    assert _t.monotonic() - t0 < 2
    assert "timed out" in out["EEM"]["error"] and out["EEM"]["index_name"] is None
    assert "skipped" in out["EMB"]["error"] and p.calls == ["EEM"]


def test_benchmark_connection_error_skips_rest():
    class Down:
        calls = []
        def benchmark(self, ticker, store=None):
            self.calls.append(ticker)
            return {"ticker": ticker, "index_name": None, "error": "EDGAR lookup failed: ConnectionError: refused"}
    p = Down()
    out = precompute.benchmarks(p, None, ["EEM", "EMB"], per_lookup=1)
    assert p.calls == ["EEM"] and "skipped" in out["EMB"]["error"]


def test_unavailable_lists_each_failed_etf_once(tmp_path):
    cfg = load_config(env={"FRED_API_KEY": "k", "EDGAR_USER_AGENT": "a b@c.com"})
    cfg.db_path, cfg.snapshot_path = tmp_path / "c.sqlite", tmp_path / "s.json"
    snap = precompute.refresh(cfg, FakeProvider(fail={"EEM"}), Store(cfg.db_path), TODAY)
    eem = [u for u in snap["unavailable"] if u["what"].startswith("EEM ")]
    assert len(eem) == 1 and "Yahoo returned no prices" in eem[0]["reason"]


def test_failed_refresh_waits_before_retrying():
    from zoneinfo import ZoneInfo
    ny = ZoneInfo("America/New_York")
    runs = []
    def boom():
        runs.append(1)
        raise RuntimeError("code bug")
    r = precompute.Refresher(job=boom, nightly_at=(2, 17))
    t0 = datetime(2026, 11, 30, 3, 0, tzinfo=ny)
    assert r.tick(t0) == "started"
    for _ in range(50):
        if not r.status()["running"]:
            break
        time.sleep(0.02)
    assert r.status()["last_error"].startswith("RuntimeError")
    assert r.tick(t0 + timedelta(minutes=1)) is None            # no retry storm
    assert r.tick(t0 + timedelta(minutes=16)) == "started"      # retries after 15 minutes


def test_sources_health_block(tmp_path):
    cfg = load_config(env={"FRED_API_KEY": "k", "EDGAR_USER_AGENT": "a b@c.com"})
    cfg.db_path, cfg.snapshot_path = tmp_path / "c.sqlite", tmp_path / "s.json"
    snap = precompute.refresh(cfg, FakeProvider(fail={"FRED"}), Store(cfg.db_path), TODAY)
    src = {s["name"]: s for s in snap["sources"]}
    assert set(src) == {"FRED", "Yahoo Finance", "SEC EDGAR", "OECD"}
    assert src["FRED"]["failed"] > 0 and src["FRED"]["ok"] == 0 and src["FRED"]["error"] == "HTTP 500"
    assert src["Yahoo Finance"]["failed"] == 0 and src["Yahoo Finance"]["ok"] > 0
    assert src["SEC EDGAR"]["ok"] == 12


def test_sources_fix_hint_for_bad_fred_key():
    from pod_desk.snapshot import fix_hint
    assert ".env" in fix_hint("FRED", "FRED_API_KEY in .env is not a FRED key: ...")
    assert "EDGAR_USER_AGENT" in fix_hint("SEC EDGAR", "EDGAR_USER_AGENT not set")
    assert fix_hint("Yahoo Finance", "") == ""


def test_short_spread_series_scored_on_long_stand_in(built):
    snap = built[2]
    oas = next(d for d in snap["drivers"] if d["id"] == "em_oas")
    assert oas["short_history"] and "stand-in" in oas["z_source"] and oas["z"] is not None
    assert any(f.startswith("z on its own") for f in oas["flags"])
    vxeem = next(d for d in snap["drivers"] if d["id"] == "vxeem")
    assert vxeem["z_source"] == "Computed here"


def test_changes_against_week_old_snapshot(built, tmp_path):
    import json
    from datetime import datetime, timedelta
    from pod_desk.snapshot import changes
    from pod_desk.store import Store
    snap = built[2]
    st = Store(tmp_path / "c.sqlite")
    old = json.loads(json.dumps(snap))
    old["sleeves"][0]["score"]["value"] = snap["sleeves"][0]["score"]["value"] - 1.5
    old["drivers"][0]["z"] = (snap["drivers"][0]["z"] or 0) - 2.0
    old["built_at"] = "2026-11-20T02:17:00"
    with st._db() as db:
        db.execute("INSERT INTO snapshot (built_at, json) VALUES (?,?)", ((datetime.now() - timedelta(days=8)).isoformat(), json.dumps(old)))
    c = changes(snap, st, None)
    assert c["when"] == "about a week earlier" and c["sleeves"][0]["id"] == snap["sleeves"][0]["id"]
    assert c["sleeves"][0]["delta"] == pytest.approx(1.5) and c["drivers"][0]["dz"] == pytest.approx(2.0)
    assert changes(snap, Store(tmp_path / "e.sqlite"), None)["unavailable"]


def test_driver_history_and_z_history_in_snapshot(built):
    d = next(d for d in built[2]["drivers"] if d["id"] == "usd_em")
    assert len(d["history"]) > 120 and len(d["z_hist"]) > 60 and d["history"][-1][0] <= built[2]["today"]
