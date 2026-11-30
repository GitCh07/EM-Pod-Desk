from datetime import datetime, timezone, timedelta, date
from pathlib import Path
import json
import pytest
from pod_desk import mt_link

FIX = Path(__file__).parent / "fixtures" / "mt_cache.json"
NOW = datetime(2026, 11, 30, 9, 0, tzinfo=timezone(timedelta(hours=-5)))


def test_reads_z():
    got = mt_link.mt_z(FIX, "DFII10", now=NOW)
    assert got["z"] == 0.9 and got["date"] == "2026-11-27" and got["fetched_at"].startswith("2026-11-29")


def test_stale_cache_ignored():
    assert mt_link.mt_z(FIX, "DFII10", now=NOW + timedelta(days=2)) is None


def test_absent_path_none(tmp_path):
    assert mt_link.mt_z(None, "DFII10", now=NOW) is None
    assert mt_link.mt_z(tmp_path / "nope.json", "DFII10", now=NOW) is None


def test_missing_id_or_null_z_none():
    assert mt_link.mt_z(FIX, "XYZ", now=NOW) is None
    assert mt_link.mt_z(FIX, "DGS2", now=NOW) is None


def test_corrupt_file_none(tmp_path):
    p = tmp_path / "c.json"
    p.write_text("{not json")
    assert mt_link.mt_z(p, "DFII10", now=NOW) is None


def test_reconcile_flags_difference():
    msg = mt_link.reconcile(0.9, 1.2)
    assert "0.90" in msg and "1.20" in msg
    assert mt_link.reconcile(0.9, 0.93) is None
    assert mt_link.reconcile(None, 0.9) is None


def test_build_driver_prefers_mt(tmp_path):
    from pod_desk.config import DriverCfg
    from pod_desk.store import Store
    from pod_desk.scoring import drivers
    from tests.scoring.test_drivers import bdays, put, wave
    st = Store(tmp_path / "c.sqlite")
    d = bdays(date(2012, 1, 2), date(2026, 11, 27))
    put(st, "FRED", "DFII10", d, wave(len(d), 1.5))
    cfg = DriverCfg(id="ust10_real", label="10-year real yield", source="FRED", series=["DFII10"], kind="level", freq="d", mt_id="DFII10")
    r = drivers.build_driver(cfg, st, date(2026, 11, 30), mt_path=FIX, now=NOW)
    assert r.z == 0.9 and "Macro Terminal" in r.z_source
    assert any("Macro Terminal" in f for f in r.flags)          # own z differs from 0.9 -> reconcile flag
    r2 = drivers.build_driver(cfg, st, date(2026, 11, 30), mt_path=None, now=NOW)
    assert r2.z_source == "Computed here"
