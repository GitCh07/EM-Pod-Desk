"""Build the one snapshot the page draws. Reads only the store; every number in it is either a Figure
(source, link, as-of) or sits in a block that names the as-of dates of its inputs."""
from datetime import date, datetime, timedelta

from .providers.free import yahoo
from .regime import hmm
from .schema import Figure
from .scoring import betas as B
from .scoring.drivers import build_driver
from .scoring.sleeves import build_sleeve

Z_ALERT = 2.0
JUMP_CHECK = 0.15          # daily ETF move flagged for a data check (data-quality variance rule for equities)
REGIME_PATH_WEEKS = 260
REGIME_INPUTS = [("EM equity", yahoo.SOURCE, "EEM"), ("EM dollar index", "FRED", "DTWEXEMEGS"), ("EM high yield", yahoo.SOURCE, "EMHY")]


def _iso(d):
    return d.isoformat() if d else None


def driver_dict(r):
    return dict(id=r.id, label=r.label, role=r.role, sign_note=r.sign_note, current=r.current.to_dict(), z=r.z,
                vote=r.vote, short=r.short, long=r.long, z_source=r.z_source, short_history=r.short_history,
                stale=r.stale, spark=r.spark, change_source=r.change_source, flags=r.flags, kind=r.kind, freq=r.freq,
                inputs_asof=_iso(r.current.asof), history=r.history,
                z_hist=[] if r.z_history is None else [(t.date().isoformat(), round(float(z), 3)) for t, z in r.z_history.items()],
                glossary=dict(z="driver.z", vote="driver.vote", short="driver.pace", long="driver.pace",
                              short_history="flag.short_history", stale="flag.stale", z_source="driver.z_source"))


def proxy_label(proxy, bm):
    if bm and bm.get("index_name"):
        return f"{proxy} price, proxy for {bm['index_name']}"
    why = (bm or {}).get("error") or "not looked up yet"
    return f"{proxy} price, proxy for its prospectus benchmark (Unavailable: {why})"


def sleeve_dict(r, bm, labels):
    flags = []
    if r.betas and r.betas.explains_little:
        flags.append(dict(text="Drivers explain little of this sleeve", glossary_id="flag.explains_little"))
    if r.excluded_from_percentile:
        flags.append(dict(text="Left out of the percentile (short history): " + ", ".join(labels.get(d, d) for d in r.excluded_from_percentile),
                          glossary_id="flag.excluded_from_percentile"))
    return dict(id=r.id, label=r.label, proxy=r.proxy, family=r.family, proxy_label=proxy_label(r.proxy, bm), benchmark=bm,
                score=dict(value=r.score, glossary_id="sleeve.score"), percentile=r.percentile, bias=r.bias,
                contributions=r.contributions, dropped=r.dropped, excluded_from_percentile=r.excluded_from_percentile,
                percentile_note=r.percentile_note, spark=r.spark, unavailable=r.unavailable, flags=flags,
                betas=r.betas.to_dict() if r.betas else None,
                inputs_asof=dict(returns=r.returns_asof),
                glossary=dict(percentile="sleeve.percentile", bias="sleeve.bias", contributions="sleeve.contribution",
                              spark="sleeve.history", proxy_label="flag.proxy"))


def beta_rows(sleeves):
    rows = []
    for s in sleeves:
        f = s.betas
        if not f:
            continue
        rows.append(dict(sleeve=s.id, label=s.label, r2=f.r2, n=f.n, alpha=f.alpha, start=_iso(f.start), end=_iso(f.end),
                         explains_little=f.explains_little, inputs_asof=_iso(f.end),
                         drivers={d: dict(ridge=b, uni=f.univariate[d][0], t=f.univariate[d][1], full=f.full_univariate[d][0],
                                          full_t=f.full_univariate[d][1], full_n=f.full_univariate[d][2])
                                  for d, b in f.ridge.items()},
                         glossary=dict(ridge="beta.ridge", uni="beta.univariate", t="beta.t", full="beta.full", r2="beta.r2",
                                       alpha="beta.alpha")))
    return rows


def _at_or_before(points, d):
    lo = [p for p in points if p[0] <= d]
    return lo[-1] if lo else None


def movers(cfg, store):
    out = []
    for s in cfg.sleeves:
        adj, raw = store.get(yahoo.SOURCE, s.proxy), store.get(yahoo.SOURCE, f"{s.proxy}:close")
        src, url = f"{yahoo.SOURCE} (adjusted close)", f"https://finance.yahoo.com/quote/{s.proxy}"
        row = dict(sleeve=s.id, label=s.label, proxy=s.proxy)
        if raw and raw.ok:
            row["price"] = Figure(raw.points[-1][1], "$", yahoo.SOURCE, url, raw.asof, glossary_id="movers.price").to_dict()
        else:
            why = (raw.error if raw else None) or "not fetched yet"
            row["price"] = Figure.unavailable_because(f"No close for {s.proxy}: {why}", glossary_id="movers.price").to_dict()
        for key, back in (("d1", None), ("w1", 7), ("m1", 30)):
            gid = f"movers.{key}"
            if not (adj and adj.ok and len(adj.points) > 1):
                why = (adj.error if adj else None) or "not enough prices"
                row[key] = Figure.unavailable_because(f"No prices for {s.proxy}: {why}", glossary_id=gid).to_dict()
                continue
            last = adj.points[-1]
            base = adj.points[-2] if back is None else _at_or_before(adj.points, last[0] - timedelta(days=back))
            row[key] = (Figure((last[1] / base[1] - 1) * 100, "%", src, url, last[0], glossary_id=gid) if base
                        else Figure.unavailable_because("Not enough price history", glossary_id=gid)).to_dict()
        out.append(row)
    return out


def data_checks(cfg, store, today):
    out = []
    for s in cfg.sleeves:
        adj = store.get(yahoo.SOURCE, s.proxy)
        if not (adj and adj.ok):
            continue
        recent = [p for p in adj.points if p[0] >= today - timedelta(days=30)]
        for (d0, v0), (d1, v1) in zip(recent, recent[1:]):
            if abs(v1 / v0 - 1) > JUMP_CHECK:
                out.append(dict(proxy=s.proxy, date=d1.isoformat(),
                                text=f"{s.proxy} moved {100 * (v1 / v0 - 1):+.1f}% on {d1.isoformat()}: check against the issuer's page",
                                inputs_asof=d1.isoformat()))
    return out


def regime_dict(store):
    inputs = [(name, store.get(src, sid)) for name, src, sid in REGIME_INPUTS]
    meta = [dict(name=n, source=s.source if s else "", url=s.url if s else "", asof=_iso(s.asof) if s else None) for n, s in inputs]
    missing = [n for n, s in inputs if not (s and s.ok)]
    g = dict(label="regime.label", prob="regime.prob", expected_weeks="regime.expected_weeks", since="regime.since",
             stats="regime.stats", bic="regime.bic")
    if missing:
        return dict(label=None, unavailable="Missing inputs: " + ", ".join(missing), inputs=meta, glossary=g)
    f = hmm.fit(hmm.weekly_inputs(*(s for _, s in inputs)))
    if f.unavailable:
        return dict(label=None, unavailable=f.unavailable, inputs=meta, glossary=g)
    states = [dict(id=int(i), label=f.labels.get(i), **{k: (None if v != v else float(v)) for k, v in row.items()})
              for i, row in f.stats.iterrows()]
    full = [[t.date().isoformat(), int(s)] for t, s in zip(f.index, f.sequence)]
    store.put_kv("regime:path", dict(path=full, labels={str(st["id"]): st["label"] for st in states}))   # watchlist regime record
    path = full[-REGIME_PATH_WEEKS:]
    return dict(label=f.label, state=f.current, prob=f.prob, since=_iso(f.since), expected_weeks=f.expected_weeks,
                asof=_iso(f.asof), n_states=f.n_states, bic={str(k): v for k, v in f.bic.items()}, states=states,
                path=path, inputs=meta, inputs_asof=_iso(f.asof), unavailable=None, glossary=g)


def fix_hint(source, error):
    """One plain sentence on how to fix the most common failure for a source."""
    e = error or ""
    if not e:
        return ""
    if "FRED_API_KEY" in e:
        return "Open the .env file in the desk folder and put your 32-character FRED key after FRED_API_KEY=, then press Refresh now."
    if "EDGAR_USER_AGENT" in e:
        return "Open .env and add a line EDGAR_USER_AGENT=Your Name you@email.com (no sign-up needed), then press Refresh now."
    if "timed out" in e or "unreachable" in e or "Connection" in e:
        return f"{source} didn't answer. Check the internet connection and press Refresh now."
    return f"Press Refresh now; if it keeps failing, send this message to Claude."


def sources(cfg, store, benchmarks):
    def tally(name, items):
        bad = [x for x in items if x is not None and x[1]]
        missing = sum(1 for x in items if x is None)
        err = bad[0][1] if bad else ("Not fetched yet" if missing else "")
        return dict(name=name, ok=len(items) - len(bad) - missing, failed=len(bad) + missing, error=err, fix=fix_hint(name, err))

    def st(src, sid):
        s = store.get(src, sid)
        return None if s is None else (sid, None if s.ok else (s.error or "no observations"))
    fred = sorted({sid for d in cfg.drivers if d.source == "FRED" for sid in d.series})
    oecd = sorted({sid for d in cfg.drivers if d.source == "OECD" for sid in d.series})
    tickers = list(dict.fromkeys([s.proxy for s in cfg.sleeves] + cfg.aux_tickers))
    return [tally("FRED", [st("FRED", i) for i in fred]),
            tally("Yahoo Finance", [st(yahoo.SOURCE, t) for t in tickers]),
            tally("SEC EDGAR", [(t, (b or {}).get("error")) for t, b in benchmarks.items()]),
            tally("OECD", [st("OECD", i) for i in oecd])]


def alerts(snap, prev):
    out = []
    old = (prev or {}).get("regime", {}).get("label")
    new = snap["regime"].get("label")
    if old and new and old != new:
        out.append(dict(kind="regime", text=f"Regime changed: {old} → {new}", glossary_id="regime.label"))
    for d in snap["drivers"]:
        if d.get("z") is not None and abs(d["z"]) >= Z_ALERT:
            out.append(dict(kind="driver", text=f"{d['label']} is unusually far from its trend (z {d['z']:+.1f})", glossary_id="driver.z"))
        if d.get("stale"):
            out.append(dict(kind="stale", text=f"{d['label']} is stale: its latest reading is older than usual", glossary_id="flag.stale"))
    for c in snap["sign_check"]:
        if c.get("ok") is False:
            exp, got = ("negative", "positive") if c["expected"] < 0 else ("positive", "negative")
            out.append(dict(kind="sign", text=f"{c['sleeve_label']} vs {c['driver_label']}: beta estimated {got}, expected {exp}",
                            glossary_id="beta.sign_check"))
    for c in snap.get("data_checks", []):
        out.append(dict(kind="data", text=c["text"], glossary_id="flag.data_check"))
    return out


def changes(snap, store, prev, now=None):
    """What moved since the snapshot about a week earlier (or the previous one if none is that old)."""
    now = now or datetime.now()
    base, when = (store.snapshot_before(now - timedelta(days=6, hours=12)) if store else None), "about a week earlier"
    if base is None and prev:
        base, when = prev, "the previous refresh"
    if base is None:
        return dict(unavailable="No earlier snapshot yet; this fills in after the next refresh")
    old_s = {x["id"]: x for x in base.get("sleeves", [])}
    rows = []
    for x in snap["sleeves"]:
        o = old_s.get(x["id"])
        a, b = x["score"]["value"], (o or {}).get("score", {}).get("value")
        if a is not None and b is not None:
            rows.append(dict(id=x["id"], label=x["label"], now=a, then=b, delta=a - b, bias=x.get("bias"), bias_then=o.get("bias")))
    old_d = {d["id"]: d for d in base.get("drivers", [])}
    drows = []
    for d in snap["drivers"]:
        o = old_d.get(d["id"])
        if o and d["z"] is not None and o.get("z") is not None:
            drows.append(dict(id=d["id"], label=d["label"], z=d["z"], z_then=o["z"], dz=d["z"] - o["z"],
                              value=d["current"]["value"], value_then=o["current"]["value"], unit=d["current"]["unit"]))
    return dict(since=base.get("built_at"), since_asof=base.get("asof"), when=when, inputs_asof=snap.get("asof"),
                sleeves=sorted(rows, key=lambda r: -abs(r["delta"])), drivers=sorted(drows, key=lambda r: -abs(r["dz"]))[:6],
                regime=dict(now=snap["regime"].get("label"), then=(base.get("regime") or {}).get("label")))


def build(cfg, store, today, benchmarks, prev=None, now=None):
    reads = [build_driver(d, store, today, mt_path=cfg.macro_terminal_cache, now=now) for d in cfg.drivers]
    labels = {r.id: r.label for r in reads}
    sleeves = [build_sleeve(s, store, reads, today) for s in cfg.sleeves]
    slabel = {s.id: s.label for s in cfg.sleeves}
    checks = [dict(sleeve=c.sleeve, sleeve_label=slabel.get(c.sleeve, c.sleeve), driver=c.driver,
                   driver_label=labels.get(c.driver, c.driver), expected=c.expected, got=c.got, t=c.t, ok=c.ok,
                   inputs_asof=_iso(next((s.betas.end for s in sleeves if s.id == c.sleeve and s.betas), None)))
              for c in B.sign_check({s.id: s.betas for s in sleeves if s.betas})]
    snap = dict(built_at=datetime.now().astimezone().isoformat(timespec="seconds"), today=today.isoformat(),
                secrets_missing=cfg.secrets_missing, drivers=[driver_dict(r) for r in reads],
                sleeves=[sleeve_dict(s, benchmarks.get(s.proxy), labels) for s in sleeves],
                beta_table=beta_rows(sleeves), sign_check=checks, movers=movers(cfg, store),
                regime=regime_dict(store), data_checks=data_checks(cfg, store, today), benchmarks=benchmarks,
                driver_labels=labels)
    dates = [r.current.asof for r in reads if r.current.asof] + [date.fromisoformat(m["price"]["asof"]) for m in snap["movers"] if m["price"]["asof"]]
    snap["asof"] = _iso(max(dates)) if dates else None
    snap["alerts"] = alerts(snap, prev)
    snap["sources"] = sources(cfg, store, benchmarks)
    snap["changes"] = changes(snap, store, prev)
    un = [dict(what=r.label, reason=r.current.unavailable) for r in reads if r.current.unavailable]
    un += [dict(what=s.label, reason=s.unavailable) for s in sleeves if s.unavailable]
    un += [dict(what=f"{s.label} bias", reason=s.percentile_note) for s in sleeves if s.percentile_note and not s.unavailable]
    un += [dict(what=f"{t} benchmark", reason=b.get("error")) for t, b in benchmarks.items() if b and b.get("error")]
    if snap["regime"].get("unavailable"):
        un.append(dict(what="Regime", reason=snap["regime"]["unavailable"]))
    for m in snap["movers"]:   # one line per ETF, not one per column
        missing = [k for k in ("price", "d1", "w1", "m1") if m[k]["unavailable"]]
        if missing:
            un.append(dict(what=f"{m['proxy']} moves" if missing != ["price", "d1", "w1", "m1"] else f"{m['proxy']} prices",
                           reason=m[missing[0]]["unavailable"]))
    snap["unavailable"] = un
    return snap
