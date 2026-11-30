# EM Pod Desk

A personal desk for international equities (developed ex-US), EM equity and EM debt. It scores the global drivers that move these markets, turns them into a tilt for each sleeve from betas it estimates itself, finds the current EM regime with a hidden Markov model, and shows it all on one local page. Every number carries its source, as-of date and link; anything it can't get says **Unavailable** and why.

Educational. For understanding and monitoring, not advice.

This is **Phase 1**: the drivers, the regime, the Overview and Drivers tabs. Countries and debt, funds and the screener, risk, news, and the pod note follow in later phases (see `docs/superpowers/plans/`).

## Run it on your Mac

You need Python 3.11 or newer (`python3 --version`). Your `macro-env` works if it is 3.11+.

```bash
git clone -b phase-1 https://github.com/GitCh07/EM-Pod-Desk.git   # drop "-b phase-1" once it is merged into main
cd EM-Pod-Desk
python3 -m pip install -r requirements.txt
cp .env.example .env        # then put your FRED key and your name + email in it
python3 -m pod_desk
```

It opens http://127.0.0.1:8770 in your browser (the Macro Terminal stays on 8765). The first run fetches everything and fits the models, which takes a few minutes; the page says so and checks back on its own. After that it refreshes every night at 2:17 AM New York time, catches up when it starts if it missed one, and the **Refresh now** button runs one on demand. Ctrl+C in Terminal stops it.

To take it down: Ctrl+C, then delete the folder. Nothing is installed outside it except the Python packages.

### Check the data sources first (recommended)

```bash
python3 -m pod_desk.probe --record
```

This tries every FRED series, OECD indicator and Yahoo ticker the desk uses and prints one line each, `ok` or `BAD` with the reason. `--record` saves what came back to `tests/fixtures/live/` so tests can replay real data. Paste the output back to Claude if anything says `BAD`: the series IDs for the Asia and EMEA spread sub-indices and the OECD leading-indicator query were confirmed from FRED's and OECD's documentation, not by a live call.

### Other commands

```bash
python3 -m pod_desk --refresh      # one refresh in the terminal, then exit
python3 -m pod_desk --no-browser   # serve without opening a tab
python3 -m pytest -q               # the test suite, offline, on synthetic data
python3 scripts/palettes.py --write   # after editing a palette: checks every contrast pairing, rewrites static/theme.css
```

## What you're looking at

**Overview**
- *EM regime:* the state the HMM puts the last week in, its probability, when it started, how long such states usually last, and a lane chart of the last five years (one row per state).
- *Flags in this snapshot:* drivers beyond ±2 z, stale series, a regime change, an unexpected beta sign, a suspicious price jump.
- *Sleeve board:* each sleeve's tilt (Σ ridge beta × driver z), its percentile against its own history, the bias word, a 5-year tilt history and the two drivers doing most of the work. The proxy column names the index from the ETF's latest prospectus on EDGAR, with the filing linked.
- *Proxy moves:* last close (matching Yahoo's quote) and 1D, 1W, 1M total returns.
- *Unavailable:* every missing figure and the reason.

**Drivers**
- *Global drivers:* each driver's latest value, as-of date, source link, z, direction, short and long pace, 5-year history, and notes (context-only, proxy, short history, stale, read from the Macro Terminal).
- *What drives one sleeve:* contribution bars for the sleeve you pick.
- *Beta table:* joint 36-month ridge betas, one-driver 36-month betas, or one-driver full-history betas, with R². Plus the *sign check* against the spec's expectations (local debt down when the dollar rises, and so on).
- *Regime states:* each state's average annualised moves, volatility and share of weeks, and the BIC used to pick the state count.

Every ⓘ opens the metric's glossary entry: what it is, how it's calculated, how to read it, its source and date. The entries live in `static/glossary.json`; a test fails if any metric on the page lacks one.

## Choices worth knowing

The scoring decisions and the research-bias check are in `docs/decisions.md`. In short:

- Driver z is the Macro Terminal's: short pace minus long pace over ten years of median absolute deviation. If you set `macro_terminal_cache` in `pod_desk/config.toml` to your Terminal's `cache.json`, the 10-year real yield's z is read from it, and any disagreement is flagged.
- Betas are ridge regressions on the last 36 complete months, because ten correlated drivers on 36 points overfit with plain OLS. No sign is set by hand.
- FRED keeps about three years of ICE BofA spreads. Spreads show as current readings; the credit beta uses EMHY minus IEI returns as a labelled proxy for spread changes, and the percentile leaves short-history drivers out so it compares like with like.
- Gold is the GLD price (FRED dropped the LBMA series); China growth is the OECD leading indicator.

## Palettes

Three finance palettes, each with a light and a dark mode, chosen in the top bar: **Terminal** (amber on graphite, the default), **Ledger** (bank-ledger green on pale paper) and **Treasury** (navy with a brass signal). They are defined once in `scripts/palettes.py`, which checks every text, mark, focus and chart pairing for contrast before it writes `static/theme.css`. A faint contour-line texture sits on the page behind the panels, never behind a table or chart.

## Layout

```
pod_desk/            Python package: config, providers, scoring, regime, snapshot, server
  providers/free/    FRED, Yahoo (yfinance), SEC EDGAR (edgartools), OECD
  config.toml        sleeves, drivers, schedule, provider; swap data vendors with one line
static/              the page: index.html, app.js, app.css, theme.css, glossary.json
scripts/palettes.py  palette source and contrast checks
docs/                spec, plan, decisions, accessibility audit, verification log
tests/               pytest suite; tests/fake.py is a test-only synthetic provider
data/                cache.sqlite and snapshot.json (created on first run, git-ignored)
```

`.env` holds your keys and is git-ignored; never commit it.
