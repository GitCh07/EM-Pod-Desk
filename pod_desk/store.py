"""SQLite cache. Providers write here; scoring and the snapshot read only from here."""
import json
import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path

from .jsonsafe import clean
from .schema import Series

SCHEMA = """
CREATE TABLE IF NOT EXISTS obs (source TEXT, series_id TEXT, date TEXT, value REAL, PRIMARY KEY (source, series_id, date));
CREATE TABLE IF NOT EXISTS meta (source TEXT, series_id TEXT, label TEXT, url TEXT, unit TEXT, freq TEXT, fetched_at TEXT,
  proxy_for TEXT, note TEXT, error TEXT, PRIMARY KEY (source, series_id));
CREATE TABLE IF NOT EXISTS fetch_log (at TEXT, source TEXT, series_id TEXT, ok INTEGER, message TEXT, url TEXT);
CREATE TABLE IF NOT EXISTS kv (key TEXT PRIMARY KEY, json TEXT, saved_at TEXT);
CREATE TABLE IF NOT EXISTS snapshot (id INTEGER PRIMARY KEY AUTOINCREMENT, built_at TEXT, json TEXT);
"""


class Store:
    def __init__(self, path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.path = str(path)
        with self._db() as db:
            db.executescript(SCHEMA)

    def _db(self):
        return sqlite3.connect(self.path, timeout=30)

    def put(self, s: Series):
        """Replace a series. A failed fetch keeps the last good points and records the failure as a note,
        so one bad night never erases history; the stale flag then tells the reader it is old."""
        with self._db() as db:
            db.execute("INSERT INTO fetch_log VALUES (?,?,?,?,?,?)",
                       (datetime.now().isoformat(), s.source, s.id, int(s.error is None), s.error or "", s.url))
            if s.error is not None:
                kept = self.get(s.source, s.id)
                if kept and kept.points:
                    note = f"Last refresh failed ({s.fetched_at:%Y-%m-%d %H:%M}): {s.error}"
                    db.execute("UPDATE meta SET note=? WHERE source=? AND series_id=?", (note, s.source, s.id))
                    return
            db.execute("DELETE FROM obs WHERE source=? AND series_id=?", (s.source, s.id))
            db.executemany("INSERT INTO obs VALUES (?,?,?,?)", [(s.source, s.id, d.isoformat(), v) for d, v in s.points])
            db.execute("INSERT OR REPLACE INTO meta VALUES (?,?,?,?,?,?,?,?,?,?)",
                       (s.source, s.id, s.label, s.url, s.unit, s.freq, s.fetched_at.isoformat(), s.proxy_for, s.note, s.error))

    def get(self, source, id):
        with self._db() as db:
            m = db.execute("SELECT label,url,unit,freq,fetched_at,proxy_for,note,error FROM meta WHERE source=? AND series_id=?",
                           (source, id)).fetchone()
            if not m:
                return None
            pts = db.execute("SELECT date,value FROM obs WHERE source=? AND series_id=? ORDER BY date", (source, id)).fetchall()
        return Series(id, m[0], source, m[1], m[2], m[3], [(date.fromisoformat(d), v) for d, v in pts],
                      datetime.fromisoformat(m[4]), m[5], m[6] or "", m[7])

    def get_kv(self, key):
        with self._db() as db:
            r = db.execute("SELECT json, saved_at FROM kv WHERE key=?", (key,)).fetchone()
        return None if r is None else {**json.loads(r[0]), "_saved_at": r[1]}

    def put_kv(self, key, obj):
        with self._db() as db:
            db.execute("INSERT OR REPLACE INTO kv VALUES (?,?,?)", (key, json.dumps(clean(obj), allow_nan=False), datetime.now().isoformat()))

    def put_snapshot(self, js):
        with self._db() as db:
            db.execute("INSERT INTO snapshot (built_at, json) VALUES (?,?)", (datetime.now().isoformat(), js))
            # keep the last 10, plus the last of each day for 60 days, so "a week ago" survives many manual refreshes
            db.execute("""DELETE FROM snapshot WHERE id NOT IN (SELECT id FROM snapshot ORDER BY id DESC LIMIT 10)
                          AND (id NOT IN (SELECT MAX(id) FROM snapshot GROUP BY substr(built_at, 1, 10))
                               OR built_at < ?)""", ((datetime.now() - timedelta(days=60)).isoformat(),))

    def snapshot_before(self, cutoff):
        """The newest stored snapshot built at or before cutoff (a datetime), as parsed JSON, or None."""
        with self._db() as db:
            r = db.execute("SELECT json FROM snapshot WHERE built_at <= ? ORDER BY built_at DESC LIMIT 1",
                           (cutoff.isoformat(),)).fetchone()
        return json.loads(r[0]) if r else None

    def latest_snapshot(self):
        with self._db() as db:
            r = db.execute("SELECT json FROM snapshot ORDER BY id DESC LIMIT 1").fetchone()
        return r[0] if r else None
