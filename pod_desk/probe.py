"""Check every configured source live. Run on a machine with internet: `python -m pod_desk.probe [--record]`.

--record also writes each raw series to tests/fixtures/live/ as JSON so later tests can replay real data.
"""
import json
import sys
from dataclasses import dataclass
from datetime import date

from .config import ROOT, load_config


@dataclass
class ProbeRow:
    kind: str
    id: str
    ok: bool
    first: date | None
    last: date | None
    n: int
    message: str


def _row(kind, id, fn):
    try:
        s = fn()
    except Exception as e:  # a probe reports, it never stops at the first failure
        return ProbeRow(kind, id, False, None, None, 0, f"{type(e).__name__}: {e}"), None
    if not s.ok:
        return ProbeRow(kind, id, False, None, None, 0, s.error or "no observations"), s
    return ProbeRow(kind, id, True, s.points[0][0], s.asof, len(s.points), ""), s


def targets(cfg):
    seen = set()
    for d in cfg.drivers:
        for sid in d.series:
            if (d.source, sid) not in seen:
                seen.add((d.source, sid))
                yield ("series", d.source, sid)
    for t in [s.proxy for s in cfg.sleeves] + cfg.aux_tickers:
        if ("Yahoo", t) not in seen:
            seen.add(("Yahoo", t))
            yield ("ticker", "Yahoo", t)


def run(cfg, provider, record_to=None):
    rows = []
    for kind, source, id in targets(cfg):
        fn = (lambda: provider.prices(id, cfg.history_start)) if kind == "ticker" or source == "Yahoo" \
            else (lambda: provider.series(source, id, cfg.history_start))
        row, s = _row(kind, id, fn)
        rows.append(row)
        if record_to and s is not None and s.ok:
            record_to.mkdir(parents=True, exist_ok=True)
            (record_to / f"{source}_{id}.json").write_text(json.dumps(
                {"id": s.id, "source": s.source, "url": s.url, "points": [[d.isoformat(), v] for d, v in s.points]}))
    return rows


def main(argv=sys.argv[1:]):
    from .providers import get_provider
    cfg = load_config()
    if cfg.secrets_missing:
        print("Missing in .env:", ", ".join(cfg.secrets_missing))
    rows = run(cfg, get_provider(cfg.provider, cfg), ROOT / "tests/fixtures/live" if "--record" in argv else None)
    for r in rows:
        print(f"{'ok ' if r.ok else 'BAD'} {r.kind:6} {r.id:22} {r.first or '':10} → {r.last or '':10} n={r.n:<6} {r.message}")
    bad = [r for r in rows if not r.ok]
    print(f"\n{len(rows) - len(bad)}/{len(rows)} ok")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
