"""The refresh job: fetch every source, store it, build the snapshot, write it atomically. Runs nightly
and from the Refresh Now button; never twice at once."""
import json
import logging
import os
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from . import snapshot
from .jsonsafe import clean

NY = ZoneInfo("America/New_York")
log = logging.getLogger("pod_desk")


def write_atomic(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(clean(json.loads(json.dumps(obj, default=str))), allow_nan=False)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    with os.fdopen(fd, "w") as f:
        f.write(text)
    os.replace(tmp, path)
    return text


def fetch_all(cfg, provider, store):
    jobs = []
    seen = set()
    for d in cfg.drivers:
        for sid in d.series:
            if (d.source, sid) not in seen:
                seen.add((d.source, sid))
                jobs.append((d.source, sid))
    yahoo_jobs = [(t, True) for t in dict.fromkeys([s.proxy for s in cfg.sleeves] + cfg.aux_tickers)] + \
                 [(s.proxy, False) for s in cfg.sleeves]
    non_yahoo = [j for j in jobs if j[0] != "Yahoo"]
    yahoo_jobs += [(sid, True) for src, sid in jobs if src == "Yahoo" and (sid, True) not in yahoo_jobs]
    with ThreadPoolExecutor(4) as ex:   # FRED and OECD in parallel; yfinance stays sequential (not thread-safe)
        for s in ex.map(lambda j: provider.series(j[0], j[1], cfg.history_start), non_yahoo):
            store.put(s)
    for t, adjusted in yahoo_jobs:
        store.put(provider.prices(t, cfg.history_start, adjusted=adjusted))
    return benchmarks(provider, store, [s.proxy for s in cfg.sleeves])


def benchmarks(provider, store, tickers, per_lookup=75):
    """Prospectus benchmark per ticker. Each lookup gets per_lookup seconds; once EDGAR proves unreachable
    (a timeout or a connection failure) the rest are skipped this refresh, so a slow SEC site never stalls the
    nightly job. Cached results (30 days, in edgar.benchmark_for) come back without touching the network."""
    out, down = {}, None
    for t in tickers:
        if down:
            out[t] = dict(ticker=t, index_name=None, error=f"EDGAR lookup skipped this refresh ({down})")
            continue
        box = {}
        th = threading.Thread(target=lambda: box.update(r=provider.benchmark(t, store)), daemon=True)
        th.start()
        th.join(per_lookup)
        if "r" not in box:
            out[t] = dict(ticker=t, index_name=None, error=f"EDGAR lookup timed out after {per_lookup:g}s")
            down = "EDGAR did not answer in time"
            continue
        out[t] = box["r"]
        err = out[t].get("error") or ""
        if err.startswith("EDGAR lookup failed") and "LookupError" not in err:
            down = "EDGAR unreachable"
    return out


def refresh(cfg, provider, store, today=None, now=None):
    today = today or datetime.now(NY).date()
    prev = None
    if Path(cfg.snapshot_path).exists():
        try:
            prev = json.loads(Path(cfg.snapshot_path).read_text())
        except ValueError:
            prev = None
    benchmarks = fetch_all(cfg, provider, store)
    snap = snapshot.build(cfg, store, today, benchmarks, prev, now=now)
    store.put_snapshot(write_atomic(cfg.snapshot_path, snap))
    return snap


def due(now, last_built, at):
    """True when the most recent scheduled slot (at = (hour, minute) New York time) has no build after it."""
    now = now.astimezone(NY)
    slot = now.replace(hour=at[0], minute=at[1], second=0, microsecond=0)
    if now < slot:
        slot -= timedelta(days=1)
    return last_built is None or last_built.astimezone(NY) < slot


RETRY_MINUTES = 15   # after a failed refresh, wait this long before the schedule tries again (as the Macro Terminal does)


class Refresher:
    def __init__(self, job, nightly_at=(2, 17), last_built=None):
        self.job, self.nightly_at = job, nightly_at
        self._lock = threading.Lock()
        self.last_built, self.last_error, self.started_at = last_built, None, None

    def _run(self):
        try:
            self.job()
            self.last_built, self.last_error = datetime.now(NY), None
        except Exception as e:
            log.exception("refresh failed")
            self.last_error = f"{type(e).__name__}: {e}"
        finally:
            self._lock.release()

    def trigger(self, started=None):
        if not self._lock.acquire(blocking=False):
            return "already running"
        self.started_at = started or datetime.now(NY)
        threading.Thread(target=self._run, daemon=True).start()
        return "started"

    def status(self):
        return dict(running=self._lock.locked(), last_built=self.last_built.isoformat() if self.last_built else None,
                    started_at=self.started_at.isoformat() if self.started_at else None, last_error=self.last_error)

    def tick(self, now):
        """One scheduler step: start a refresh when a slot is due, but never sooner than RETRY_MINUTES after the
        last attempt, so a failing refresh cannot hammer the data sources every minute."""
        if not due(now, self.last_built, self.nightly_at):
            return None
        if self.started_at and now - self.started_at < timedelta(minutes=RETRY_MINUTES):
            return None
        self.started_at = now
        return self.trigger(started=now)

    def loop(self, poll=60):
        while True:
            self.tick(datetime.now(NY))
            time.sleep(poll)
