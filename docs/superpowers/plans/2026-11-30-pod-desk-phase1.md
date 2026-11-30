# International & EM Pod Desk — Phase 1 Implementation Plan (Foundation, Drivers, Regime, Overview)

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A local desk, started with one command, that scores the global drivers of developed ex-US, EM equity and EM debt, turns them into a bias for each sleeve using betas estimated from the data, shows the current EM regime from an HMM, and draws this on an Overview tab and a Drivers tab. Every figure carries its source, as-of date and link.

**Architecture:** A Python package `pod_desk/`. Providers sit behind one interface and write to a SQLite cache. Scoring, regime and snapshot modules read only from that cache. A nightly precompute (plus a "Refresh now" button) builds one `snapshot.json`. A stdlib HTTP server (same pattern as the Macro Terminal) serves the snapshot and one HTML page, which only draws.

**Tech Stack:** Python 3.11+, pandas, numpy, statsmodels (OLS), scikit-learn (Ridge), hmmlearn, yfinance, edgartools, requests, sqlite3 (stdlib), http.server (stdlib), pytest. Front end: plain HTML/CSS/JS, no build step.

**Spec:** Project doc `claude/intl-em-pod-desk-prompt.md` (the newer version, with theme layer, glossary and info icons). Copied into the repo at `docs/spec.md` in Task 0.

**Phases (each gets its own plan before it starts, and each leaves a working desk):**
1. **This plan:** foundation, providers (FRED, Yahoo, EDGAR prospectus benchmark, OECD CLI), Layer 1 drivers and sleeve bias, Layer 3 regime, Overview and Drivers tabs, glossary and info icons, theme.
2. Countries and Debt: reference tables (MSCI and FTSE classification), World Bank, IMF, BIS and OECD providers, Layer 2 scorecard, carry-to-risk, EMD value, distress flags, country ETF momentum and valuation.
3. Funds and Screener: N-PORT parser, exposure vector, DTS, macro fit, regime record, skill vs beta, K-means peers, composite, saved screens, watchlist.
4. Risk: VaR and ES (historical plus regime Monte Carlo), currency share of risk, correlations, DTS by country, stress replays, hedging panel, event vol.
5. News and Calendar, Pod Note PDF, PDF and XLSX exports, the generated guide, and the full "Done means" verification.

## Global Constraints

- Personal build. No job title, firm name or CPC branding anywhere.
- Free data only. Never invent or estimate a number. A missing figure renders as "Unavailable" with its reason.
- Every displayed figure carries source, as-of date and link (`Figure` in Task 1).
- Proxies are labelled as proxies, e.g. "EMB price, proxy for JPM EMBI Global Core". No MSCI, JPM or FTSE index levels are ever shown.
- Each proxy's benchmark is read from its prospectus filing, never hardcoded (Task 3). Config holds the ticker only.
- No buy, sell or rating language. The footer carries one line: "Educational. For understanding and monitoring, not advice."
- Secrets (`FRED_API_KEY`, `EDGAR_USER_AGENT` email) live in `.env`, which is git-ignored and never logged.
- EDGAR stays under 10 requests per second, with caching.
- Scoring and UI never call a source directly; only `pod_desk/providers/` does.
- Never fork Macro Terminal code. Reimplement its formulas (Task 5) and read its `cache.json` only if `macro_terminal_cache` is set (Task 7).
- Palette and texture live in one file, `static/theme.css` (CSS variables). The texture goes on page and panel backgrounds only, never behind charts, tables or numbers.
- Every score or metric has a `glossary.json` entry. A test fails otherwise (Task 12).
- Animations sit behind one toggle, default OFF, and respect `prefers-reduced-motion`.
- Title-cased tab labels.
- Run command: `python -m pod_desk` serves http://127.0.0.1:8770. The Macro Terminal is on 8765, so the ports don't clash.

## Decisions Made in This Plan (flag any you disagree with)

1. **Rebuilt, not reused.** Fund Lens, options desk and regime Monte Carlo code is rebuilt where a later phase needs it, per your answer.
2. **Driver z is the Macro Terminal's signal z:** short pace minus long pace, divided by 1.4826 × MAD of that gap over the last 10 years. It is reimplemented and tested against hand-worked numbers.
3. **Betas are ridge, not plain OLS.** Ten correlated drivers on 36 monthly observations overfit under OLS. Each sleeve gets a ridge fit (alpha by `RidgeCV` over `[0.1, 1, 10]`) on standardized monthly driver changes, giving "sleeve monthly return per one-standard-deviation driver move." The beta table also shows univariate OLS betas, and the sign check runs on those because they read directly.
4. **Sleeve score** = Σ(ridge betaᵢ × current zᵢ) over the drivers that are available. **Bias** comes from the score's percentile within its own monthly history: ≥80 Very bullish, 60–80 Bullish, 40–60 Neutral, 20–40 Bearish, <20 Very bearish. These are the Macro Terminal's words and the spec asks for them. They are not ratings.
5. **Credit history problem:** FRED holds about 3 years of ICE BofA spreads. The current reading and its z use the ICE OAS, flagged "short history (≈3y)". For betas, the credit driver's history is the EMHY total return minus the IEI total return, sign-flipped so that up means wider. It is labelled "EMHY excess return, proxy for EM HY spread change."
6. **Gold** comes from the GLD price, labelled as a proxy, because FRED dropped the LBMA gold series. **Copper** is FRED `PCOPPUSDM` (monthly). **Oil** is FRED `DCOILBRENTEU`.
7. **China growth proxy and global growth** come from OECD composite leading indicators (China, and the G20 or OECD total) via OECD SDMX. If the probe can't get them, they show "Unavailable".
8. **HMM** runs on weekly data: EEM log return, Δlog DTWEXEMEGS, and EMHY log return, standardized. EMHY starts in 2012, so the sample runs about 2012 to now, roughly 700 weeks. The model is a GaussianHMM with full covariance. It tries 3 and 4 states and picks one by BIC, with 10 restarts (seeds 0–9) keeping the best log-likelihood.
9. **Server** is stdlib `http.server`, like the Macro Terminal. No web framework.
10. **Exports (PDF and XLSX)** come in Phase 5 with the Pod Note, not Phase 1.
11. **Data access:** this build workspace can't reach FRED, Yahoo, EDGAR or OECD. Tests run offline on synthetic and hand-made fixtures. Live checks run on your Mac with `python -m pod_desk.probe` (Task 0), which also records real payloads into `tests/fixtures/live/` for regression tests.

## Review Focus

1. **A series or ticker returns nothing** (discontinued, wrong ID, all "." values, yfinance empty or rate-limited). Expected: that driver shows "Unavailable: <reason>", the sleeve score uses the remaining drivers and lists which were dropped, and the page still renders. Tests: Tasks 2, 6 and 8.
2. **Too little history** (EMXC starts in 2017; a new driver; ICE spreads at about 3 years). Expected: no beta or percentile below 36 monthly observations. The cell reads "Unavailable: needs 36 months, has N". Tests: Tasks 8 and 9.
3. **Stale data** (Mac asleep at the nightly time, a holiday gap, a lagging monthly series). Expected: as-of date always shown, a stale flag past the frequency's limit (`d` 10 days, `w` 21, `m` 120, `q` 220, the Macro Terminal's values), and a catch-up refresh on start if the last build is more than 24h old. Tests: Tasks 6 and 10.
4. **Missing `.env` keys.** Expected: the server still starts, the page banner names the missing key, FRED-dependent figures read "Unavailable: FRED_API_KEY not set", and the key value never appears in logs or the snapshot. Tests: Tasks 2 and 11.
5. **Double refresh** (button clicked twice, or clicked during the nightly run). Expected: single-flight. The second call returns `{"status": "already running"}` and the snapshot is written once, atomically (temp file plus rename). Tests: Tasks 10 and 11.

---

## File Map

```
pod_desk/
  __main__.py            # `python -m pod_desk`: start scheduler + server
  config.py              # load config.toml + .env → Config
  config.toml            # sleeves, drivers, provider name, paths, schedule
  schema.py              # Figure, Series
  store.py               # SQLite cache
  providers/__init__.py  # get_provider(name) registry
  providers/base.py      # Provider protocol
  providers/free/fred.py
  providers/free/yahoo.py
  providers/free/edgar.py      # prospectus benchmark lookup
  providers/free/oecd.py       # CLI series
  probe.py               # live source check (run on the Mac)
  scoring/signal.py      # Macro-Terminal-compatible pace/signal/z
  scoring/drivers.py     # driver registry → driver Figures + z + history
  scoring/betas.py       # rolling ridge + univariate betas, sign check
  scoring/sleeves.py     # sleeve score, percentile, bias
  mt_link.py             # read Macro Terminal cache.json
  regime/hmm.py          # fit, select, label, current state
  snapshot.py            # build snapshot dict from store
  precompute.py          # refresh job, single-flight, schedule
  server.py              # HTTP: static + /api/*
static/
  index.html  app.js  theme.css  app.css  glossary.json
  components/infoicon.js  components/charts.js
tests/  (mirrors pod_desk/; fixtures/ hand-made, fixtures/live/ recorded by probe)
docs/spec.md  docs/superpowers/plans/…
README.md  requirements.txt  .env.example  .gitignore
```

---

### Task 0: Repo bootstrap and live probe

**Files:**
- Create: `requirements.txt`, `.gitignore` (`.env`, `data/`, `__pycache__/`, `tests/fixtures/live/*.secret`), `.env.example`, `docs/spec.md`, `pod_desk/config.toml`, `pod_desk/config.py`, `pod_desk/probe.py`
- Test: `tests/test_config.py`, `tests/test_probe.py`

**Interfaces:**
- Produces: `Config` dataclass with `sleeves: list[SleeveCfg]`, `drivers: list[DriverCfg]`, `provider: str` (default `"free"`), `db_path: Path`, `snapshot_path: Path`, `macro_terminal_cache: Path | None`, `nightly_at: tuple[int, int]` (default `(2, 17)` NY time), `port: int` (8770), `secrets_missing: list[str]`.
- `SleeveCfg(id, label, proxy, family)`. `family` is `"MSCI"`, `"FTSE"` or `"JPM"`, `"Bloomberg"`, `"ICE"` (label only, from the spec table; the benchmark name itself comes from the prospectus).
- `DriverCfg(id, label, source, series, kind, freq, derive, history_proxy, mt_id, sign_note)`.
- `load_config(path: Path = DEFAULT, env: Mapping | None = None) -> Config`
- `probe.run(cfg: Config, provider) -> list[ProbeRow]`, where `ProbeRow(kind, id, ok, first, last, n, message)`. `probe.main()` prints a table and, with `--record`, writes raw payloads to `tests/fixtures/live/`.

Phase 1 sleeves in `config.toml`: `dm_exus` EFA (MSCI), `dm_exus_ftse` VEA (FTSE), `europe` IEUR (MSCI), `eurozone` EZU (MSCI), `japan` EWJ (MSCI), `em_eq` EEM (MSCI), `em_eq_ftse` VWO (FTSE), `em_exchina` EMXC (MSCI), `em_hc` EMB (JPM), `em_hc_alt` VWOB (Bloomberg), `em_lc` EMLC (JPM), `em_corp` CEMB (JPM).

`Config.aux_tickers = ["EMHY", "IEI", "GLD"]`. These are fetched but aren't sleeves. They supply the credit history proxy, the regime HY input and gold.

Phase 1 drivers:

| id | series | source | notes |
|---|---|---|---|
| usd_em | DTWEXEMEGS | FRED | |
| usd_afe | DTWEXAFEGS | FRED | |
| ust10 | DGS10 | FRED | |
| ust10_real | DFII10 | FRED | `mt_id = "DFII10"` |
| em_oas | BAMLEMCBPIOAS | FRED | `history_proxy = "-(EMHY - IEI)"` |
| em_oas_asia / _emea / _latam | BAMLEMRACRPIASIAOAS / BAMLEMRECRPIEMEAOAS / BAMLEMRLCRPILAOAS | FRED | display only; IDs confirmed by probe |
| em_oas_hy / _bbb / _b | BAMLEMHBHYCRPIOAS / BAMLEM2BRRBBBCRPIOAS / BAMLEM4BRRBLCRPIOAS | FRED | display only |
| em_hy_minus_us_hy | BAMLEMHBHYCRPIOAS − BAMLH0A0HYM2 | derived | |
| vxeem | VXEEMCLS | FRED | |
| em_vol_minus_vix | VXEEMCLS − VIXCLS | derived | |
| oil | DCOILBRENTEU | FRED | |
| copper | PCOPPUSDM | FRED | monthly |
| gold | GLD | Yahoo | proxy for gold |
| cli_china | OECD CLI CHN | OECD | China growth proxy |
| cli_global | OECD CLI G20 (or OECD total) | OECD | |

- [ ] **Step 1: Write failing tests.** `test_load_config_defaults` asserts `cfg.port == 8770`, 12 sleeves, `cfg.provider == "free"`. `test_missing_env_listed` with `env={}` asserts `cfg.secrets_missing == ["FRED_API_KEY", "EDGAR_USER_AGENT"]`. `test_probe_reports_failure` uses a fake provider that raises for one series and asserts that row has `ok is False` and `message` containing the exception text, while the other rows have `ok is True`.
- [ ] **Step 2:** `pytest tests/test_config.py tests/test_probe.py -v` → FAIL (module not found).
- [ ] **Step 3:** Implement `config.py` (tomllib plus a small `.env` parser, no python-dotenv) and `probe.py`.
- [ ] **Step 4:** Tests PASS.
- [ ] **Step 5:** Commit `chore: scaffold, config, live probe`.

### Task 1: Figure, Series and SQLite store

**Files:** Create `pod_desk/schema.py`, `pod_desk/store.py`; Test `tests/test_schema.py`, `tests/test_store.py`

**Interfaces:**
- `Series(id, label, source, url, unit, freq, points: list[tuple[date, float]], fetched_at: datetime, proxy_for: str | None = None, note: str = "", error: str | None = None)`, with properties `asof -> date | None` and `ok -> bool`.
- `Figure(value: float | None, unit, source, url, asof: date | None, proxy_for=None, unavailable=None, stale=False)`, with `Figure.unavailable_because(reason, source="", url="") -> Figure` and `to_dict()`.
- `Store(path)`: `.put(series: Series)`, `.get(source, id) -> Series | None`, `.log(source, id, ok, message, url)`, `.put_snapshot(json_str)`, `.latest_snapshot() -> str | None`. Tables: `obs(source, series_id, date, value)`, `meta(source, series_id, label, url, unit, freq, fetched_at, proxy_for, note, error)`, `fetch_log`, `snapshot`.

- [ ] **Step 1: Failing tests.** `test_figure_requires_source_when_valued`: `Figure(1.0, "%", "", "", None)` raises `ValueError`. `test_unavailable_figure_has_reason`: `.to_dict()["unavailable"] == "x"` and `value is None`. `test_store_roundtrip`: put a 3-point Series, get it back equal. `test_store_put_replaces_points`. `test_error_series_roundtrip`: `ok is False` and the error is kept.
- [ ] **Step 2:** Run → FAIL.
- [ ] **Step 3:** Implement. `Figure.__post_init__` enforces: if `value is not None`, then `source`, `url` and `asof` are all set; if `value is None`, then `unavailable` is set.
- [ ] **Step 4:** PASS. **Step 5:** Commit `feat: Figure/Series schema and SQLite store`.

### Task 2: Provider interface and FRED provider

**Files:** Create `pod_desk/providers/__init__.py`, `base.py`, `free/__init__.py`, `free/fred.py`; Test `tests/providers/test_fred.py`, fixture `tests/fixtures/fred_observations.json` (hand-made in FRED's documented JSON shape, including a `"."` value).

**Interfaces:**
- `class Provider(Protocol)`: `series(source: str, id: str, start: date) -> Series` and `prices(ticker: str, start: date) -> Series` (adjusted close).
- `get_provider(name: str, cfg: Config) -> Provider`. `"free"` maps to `providers.free.FreeProvider`, which dispatches on `source` (`"FRED"`, `"OECD"`, `"Yahoo"`). A later provider is a new folder plus one config line.
- `fred.fetch(key: str | None, id: str, start: date, http=requests) -> Series`

- [ ] **Step 1: Failing tests.**
  - `test_parse_drops_dots` asserts the fixture parses to the expected points, with `"."` dropped.
  - `test_url_is_public_page` asserts `series.url == "https://fred.stlouisfed.org/series/DTWEXEMEGS"`.
  - `test_no_key_is_unavailable` asserts `fetch(None, ...)`'s `.error == "FRED_API_KEY not set"`.
  - `test_http_error_kept_without_key_leak` has a fake http that returns 400 and asserts `"abc123"` (the key) is absent from `.error`.
  - `test_registry_unknown_provider_raises`.
- [ ] **Step 2:** FAIL. **Step 3:** Implement. Use requests to `api.stlouisfed.org/fred/series/observations` with `file_type=json`, timeout 20s, and one retry on 429/5xx after 2s. Errors become an error `Series`, never an exception, and the message has the key scrubbed. **Step 4:** PASS. **Step 5:** Commit.

### Task 3: Yahoo prices and EDGAR prospectus benchmark

**Files:** Create `providers/free/yahoo.py`, `providers/free/edgar.py`; Test `tests/providers/test_yahoo.py`, `tests/providers/test_edgar.py`; fixtures `tests/fixtures/prospectus_emb.txt`, `prospectus_vwo.txt` (short hand-written excerpts in the real phrasing, which the probe later replaces with recorded text), `prospectus_none.txt`.

**Interfaces:**
- `yahoo.prices(ticker, start, yf=yfinance) -> Series`: adjusted close, `url = f"https://finance.yahoo.com/quote/{ticker}"`, `source = "Yahoo Finance via yfinance"`.
- `edgar.Benchmark(ticker, index_name: str | None, excerpt: str, filing_url: str, filing_date: date | None, form: str, error: str | None)`
- `edgar.extract_index_name(text: str) -> tuple[str, str] | None` returns (index name, the sentence it came from).
- `edgar.benchmark_for(ticker, user_agent, store) -> Benchmark`. It uses edgartools to find the fund's latest 497K, falling back to 485BPOS, rate-limited to ≤8 requests per second, and caches results for 30 days in the store.

- [ ] **Step 1: Failing tests.**
  - `test_extract_tracks_phrase`: text "seeks to track the investment results of the J.P. Morgan EMBI Global Core Index" → `"J.P. Morgan EMBI Global Core Index"`.
  - `test_extract_vanguard_phrase`: "seeks to track the performance of the FTSE Emerging Markets All Cap China A Inclusion Index" → that name.
  - `test_extract_none` returns `None`.
  - `test_yahoo_empty_is_error`: a fake yf returns an empty frame and `.error` contains "no prices".
  - `test_benchmark_missing_user_agent`: `.error == "EDGAR_USER_AGENT not set"`.
- [ ] **Step 2:** FAIL. **Step 3:** Implement the regex over the patterns `seeks to track the (investment results|performance) of (the )?(?P<name>.+? Index)`, plus "benchmark index is the …". If there's no match, `index_name = None` and `error = "Benchmark not found in <form> filed <date>"`. **Step 4:** PASS. **Step 5:** Commit.

### Task 4: OECD composite leading indicators

**Files:** Create `providers/free/oecd.py`; Test `tests/providers/test_oecd.py`; fixture `tests/fixtures/oecd_cli.csv` (SDMX CSV shape with `REF_AREA`, `TIME_PERIOD`, `OBS_VALUE`).

**Interfaces:** `oecd.cli(area: str, start: date, http=requests) -> Series`, with `area` in `{"CHN", "G20", "OECD"}`. URL: the OECD Data Explorer page for the CLI dataflow. The exact dataflow key is confirmed by the probe and kept in `config.toml`, so if OECD renames it, only config changes.

- [ ] **Step 1: Failing tests.** `test_parse_cli_csv` asserts the expected points come back in order. `test_unknown_area_error`.
- [ ] **Steps 2–5:** FAIL → implement (requests GET, `format=csvfilewithlabels`, parse with pandas) → PASS → commit.

### Task 5: Macro-Terminal-compatible signal math

**Files:** Create `pod_desk/scoring/signal.py`; Test `tests/scoring/test_signal.py`

**Interfaces:**
- `WINDOWS = {"d": (21, 252), "w": (4, 52), "m": (3, 12), "q": (1, 4)}`, `THRESHOLD = 0.5`, `MIN_HISTORY = 24`, `STALE_DAYS = {"d": 10, "w": 21, "m": 120, "q": 220}`. These values are copied from the Macro Terminal.
- `pace(dates, vals, i, n, kind) -> float`, with `kind` in `{"pct", "diff", "level"}` and the same formulas as the Macro Terminal (real months between dates for pct and diff).
- `signal(dates, vals, freq, kind) -> dict | None` returns `{short, long, z}`. z is the last gap ÷ (1.4826 × MAD of gaps over the last 3,653 days). It returns `None` if there are fewer than 24 gaps or the MAD is 0.
- `vote(z) -> int` returns −1, 0 or +1 at ±0.5.
- `percentile_bias(p: float) -> str` uses the bands in Decision 4.
- `is_stale(asof, freq, today) -> bool`

- [ ] **Step 1: Failing tests (hand-worked).**
  - `test_pace_level`: `pace(d, [1, 2, 3, 4], 3, 2, "level") == 3.5`.
  - `test_pace_pct_annualises`: 100 → 110 over 12 months gives `10.0` (tolerance 1e-9).
  - `test_signal_none_short_history`.
  - `test_signal_z_known_series` builds a series where every gap is 0 except the last, which is 1, with MAD fixed at 1 by construction, and asserts `z == pytest.approx(1 / 1.4826)`.
  - `test_percentile_bias_bands`: 85 → "Very bullish", 60 → "Bullish", 50 → "Neutral", 39.9 → "Bearish", 10 → "Very bearish".
  - `test_stale_monthly`: asof 121 days ago, freq "m" → True.
- [ ] **Steps 2–5:** FAIL → implement → PASS → commit.

### Task 6: Driver builder

**Files:** Create `pod_desk/scoring/drivers.py`; Test `tests/scoring/test_drivers.py`

**Interfaces:**
- Consumes: `Store`, `DriverCfg`, `signal.*`.
- Produces: `DriverRead(id, label, current: Figure, z: float | None, vote: int | None, short_history: bool, stale: bool, spark: list[tuple[str, float]], monthly_changes: pd.Series | None, change_source: str)`.
- `build_driver(cfg: DriverCfg, store: Store, today: date) -> DriverRead`
- `derive(a: Series, b: Series, op: str) -> Series`: date-aligned subtraction on common dates only, with the source string naming both IDs and the url pointing at the first.
- `monthly_changes`: month-end changes of the driver, or of its `history_proxy` when set, labelled in `change_source`.

- [ ] **Step 1: Failing tests.**
  - `test_derived_spread_common_dates_only`: A on days 1–3, B on days 2–4 → points on days 2 and 3 only.
  - `test_missing_series_gives_unavailable`: the store has an error Series → `current.unavailable` starts with the Series' error and `z is None`.
  - `test_short_history_flag`: 3 years of daily data → `short_history is True` and z is still computed if there are ≥24 gaps.
  - `test_history_proxy_used_for_changes`: `em_oas` changes come from `-(EMHY - IEI)` and `change_source` contains "proxy".
  - `test_spark_last_60_month_ends`.
- [ ] **Steps 2–5:** FAIL → implement → PASS → commit.

### Task 7: Macro Terminal link

**Files:** Create `pod_desk/mt_link.py`; Test `tests/test_mt_link.py`; fixture `tests/fixtures/mt_cache.json` (minimal: `fetched_at`, plus `factors` list entries with `id`, `z`, `score`, `date`, the shape seen in your repo's `cache.json`).

**Interfaces:**
- `mt_z(path: Path | None, mt_id: str, max_age_hours=36) -> tuple[float, str] | None` returns (z, fetched_at) or `None` (no path, missing file, stale, or id absent).
- `reconcile(own_z, mt_z, tol=0.05) -> str | None` returns a flag message when they differ.
- `build_driver` (Task 6) prefers `mt_z` when present, sets the Figure's source to "Macro Terminal cache (FRED DFII10)", and attaches the reconcile flag.

- [ ] **Step 1: Failing tests.** `test_reads_z`, `test_stale_cache_ignored` (`fetched_at` 2 days old → `None`), `test_absent_path_none`, `test_reconcile_flags_difference` (0.9 vs 1.2 → message mentions both).
- [ ] **Steps 2–5:** FAIL → implement → PASS → commit.

### Task 8: Rolling betas, sleeve scores and sign check

Before Step 1, load `/anthropic-skills:research-bias-check` and run it against the driver set and Decisions 3–5. Record the outcome as a short note in `docs/decisions.md`. If it changes a driver or a decision, update `config.toml` and this task's tests before coding.

**Files:** Create `pod_desk/scoring/betas.py`, `pod_desk/scoring/sleeves.py`; Test `tests/scoring/test_betas.py`, `tests/scoring/test_sleeves.py`

**Interfaces:**
- Consumes: `DriverRead.monthly_changes`, sleeve proxy prices from `Store`.
- `monthly_returns(s: Series) -> pd.Series` (month-end, simple %).
- `fit_betas(y: pd.Series, X: pd.DataFrame, window=36) -> BetaFit | None`, where `BetaFit(ridge: dict[str, float], univariate: dict[str, tuple[float, float]], n: int, alpha: float, end: date)`. Univariate values are (beta, t-stat). It returns `None` if there are fewer than 36 aligned months. Drivers with no data in the window are dropped and listed in `dropped`.
- `rolling_scores(y, X_changes, z_history: pd.DataFrame) -> pd.Series`: the score at each month-end, using betas fit on the 36 months ending then and z as of then.
- `SleeveRead(id, label, proxy_label, score: float | None, percentile: float | None, bias: str | None, contributions: dict[str, float], dropped: list[str], betas: BetaFit | None, spark: list, unavailable: str | None)`
- `sign_check(fits: dict[str, BetaFit]) -> list[SignCheck]`, from `EXPECTED_SIGNS = {("em_lc", "usd_em"): -1, ("em_hc", "em_oas"): -1, ("em_corp", "em_oas"): -1, ("em_eq", "usd_em"): -1, ("dm_exus", "usd_afe"): -1}`. `SignCheck(sleeve, driver, expected, got, t, ok)`.

- [ ] **Step 1: Failing tests.**
  - `test_fit_recovers_known_betas`: synthetic y = 2·x1 − 1·x2 + small noise (seed 0), 36 months → univariate betas ≈ (2, −1) within 0.1, and ridge has the same signs.
  - `test_fit_none_under_36`: 30 months → `None`.
  - `test_score_is_sum_of_contributions`: score equals Σ contributions within 1e-12.
  - `test_unavailable_reason_counts_months`: EMXC-like series with 20 months → `unavailable == "Needs 36 months of returns, has 20"`.
  - `test_dropped_driver_listed`.
  - `test_sign_check_flags_wrong_sign`.
  - `test_percentile_from_history`: a score history of 1..100 with current 85 → percentile 85.
- [ ] **Steps 2–5:** FAIL → implement (statsmodels OLS for univariate; sklearn `RidgeCV(alphas=[0.1, 1, 10])` on standardized X) → PASS → commit.

### Task 9: Regime HMM

**Files:** Create `pod_desk/regime/hmm.py`; Test `tests/regime/test_hmm.py`

**Interfaces:**
- `weekly_inputs(eem: Series, usd_em: Series, emhy: Series) -> pd.DataFrame`, with columns `eq`, `usd`, `hy` (weekly log changes, Friday close, inner-joined).
- `fit(df, states=(3, 4), seeds=range(10)) -> RegimeFit`, where `RegimeFit(n_states, model, bic: dict[int, float], labels: dict[int, str], stats: pd.DataFrame, current: int, prob: float, since: date, expected_weeks: float, asof: date)`.
- `label_states(stats: pd.DataFrame) -> dict[int, str]`, rule-based on per-state annualized mean of `eq` and `usd` and annualized vol of `eq`:
  - eq mean > 0 and usd mean < 0 → "Risk-on, weak dollar"
  - eq mean < 0 and usd mean > 0 → "Risk-off, strong dollar"
  - otherwise the lowest eq vol among the rest → "Carry / chop", and any remaining state → "Mixed"
  - Duplicate labels get " (higher vol)" or " (lower vol)" appended.
- Fewer than 156 weekly rows → a `RegimeFit` with `unavailable = "Needs 3 years of weekly data, has N weeks"`.

- [ ] **Step 1: Failing tests.**
  - `test_label_rules`: a hand-built stats frame of 3 states with known signs → the exact three labels.
  - `test_duplicate_labels_disambiguated`.
  - `test_fit_recovers_two_regimes`: synthetic data from 2 well-separated regimes (seed 1), fit with `states=(2,)` → the state sequence agrees with the truth on more than 90% of weeks, up to label permutation.
  - `test_short_sample_unavailable`.
  - `test_expected_duration`: transition diagonal 0.9 → 10 weeks.
- [ ] **Steps 2–5:** FAIL → implement (hmmlearn `GaussianHMM(covariance_type="full", n_iter=500)`, inputs standardized, BIC = −2LL + k·ln n) → PASS → commit.

### Task 10: Snapshot, precompute and schedule

**Files:** Create `pod_desk/snapshot.py`, `pod_desk/precompute.py`; Test `tests/test_snapshot.py`, `tests/test_precompute.py`

**Interfaces:**
- `build_snapshot(cfg, store, today) -> dict` with keys `built_at`, `asof`, `secrets_missing`, `regime`, `sleeves`, `drivers`, `beta_table`, `sign_check`, `movers` (each sleeve proxy's 1-day, 1-week and 1-month return as Figures), `alerts`, `unavailable` (a flat list of {what, reason}), and `benchmarks` (ticker → Benchmark dict).
- Alerts: any driver |z| ≥ 2; regime changed since the previous snapshot; any sign check not ok; any stale driver.
- `refresh(cfg, provider, store, today) -> dict`: fetch everything (sources failing independently), build the snapshot, write it atomically to `cfg.snapshot_path`, and store it in SQLite.
- `Refresher` with `.trigger() -> str` (`"started"` or `"already running"`, single-flight via `threading.Lock`), `.status() -> dict`, and `.loop()`, which runs at `nightly_at` NY time and once on start if the last snapshot is more than 24h old.

- [ ] **Step 1: Failing tests.**
  - `test_every_number_is_a_figure`: walk the snapshot; any float or int leaf outside an allowlist of non-data keys (`n_states`, `n`, counts) fails unless it sits in a Figure dict that carries `source`, `url` and `asof`, or in a score dict that carries `inputs_asof`.
  - `test_failed_source_does_not_block_others`: the fake provider fails FRED and the snapshot still has Yahoo movers.
  - `test_single_flight`: two `trigger()` calls while a slow refresh runs → `["started", "already running"]`.
  - `test_atomic_write`: no partial file if `build_snapshot` raises mid-write.
  - `test_catch_up_on_start_when_stale`.
  - `test_regime_change_alert`.
- [ ] **Steps 2–5:** FAIL → implement → PASS → commit.

### Task 11: HTTP server and entry point

**Files:** Create `pod_desk/server.py`, `pod_desk/__main__.py`; Test `tests/test_server.py`

**Interfaces:** `make_server(cfg, refresher, port) -> ThreadingHTTPServer`. Routes:
- `GET /` and `/static/*`, guarding against path traversal
- `GET /api/snapshot`: the latest snapshot JSON, or `{"status": "building"}` if there is none yet
- `GET /api/status`
- `POST /api/refresh` → `refresher.trigger()`

`__main__` loads config, starts the refresher thread, opens the browser, and serves on 127.0.0.1 only.

- [ ] **Step 1: Failing tests.** `test_snapshot_route` returns 200 with JSON. `test_refresh_route_single_flight`. `test_static_traversal_blocked` (`/static/../.env` → 404). `test_binds_localhost_only`. `test_key_never_served`: the `FRED_API_KEY` value is not in any response body.
- [ ] **Steps 2–5:** FAIL → implement → PASS → commit.

### Task 12: Glossary

**Files:** Create `static/glossary.json`; Test `tests/test_glossary.py`

**Interfaces:** `glossary.json` maps `id → {"title", "what", "how", "read", "source"}`, with 1–3 sentences in the spec's order (what it is, how it's calculated, how to read it; source on the last line). The ids cover every driver id, every sleeve score and bias, beta, ridge alpha, sign check, percentile, z, short-history flag, stale flag, proxy flag, regime label and probability, expected duration, each movers column, and "Unavailable". Phase 1 copy is drafted with `/design:ux-copy` in Task 13. This task only fixes ids and structure.

- [ ] **Step 1: Failing tests.** `test_every_snapshot_metric_has_entry`: build a snapshot from fixtures, collect every `glossary_id` the snapshot references (each Figure, score and flag carries one), and assert all are in `glossary.json`. `test_entries_complete`: every entry has non-empty `what`, `read` and `source`, and at most 3 sentences outside `source`.
- [ ] **Steps 2–5:** FAIL → add `glossary_id` to Figures and reads, and write the entries → PASS → commit.

### Task 13: Page (Overview and Drivers), theme, info icons, charts

Load the skills in this order as the task begins: `/hallmark:hallmark` → `/anthropic-skills:color-palettes` (use the palette Tyler picked) → `/anthropic-skills:texture-library` (the texture he picked) → `/dataviz` → `/anthropic-skills:chart-motion` → `/design:ux-copy` → `/design:accessibility-review` last.

**Files:** Create `static/index.html`, `static/app.js`, `static/app.css`, `static/theme.css`, `static/components/infoicon.js`, `static/components/charts.js`; Test `tests/ui/test_page.py` (Playwright if installable, otherwise a jsdom-free structural test with `html.parser`), plus a manual check in a browser.

**Content:**
- **Header:** regime badge (label, probability, weeks in state) on every tab; as-of; Refresh Now button with status; missing-secrets banner; Animations toggle (default OFF).
- **Overview:**
  - sleeve bias cards: score, percentile, bias word, a 60-month sparkline, proxy label with benchmark from the prospectus, and an ⓘ on each
  - top movers table: 1D, 1W, 1M by sleeve proxy
  - alerts list
  - "Unavailable" panel listing every missing figure and why
- **Drivers:**
  - driver table: current value, z, vote arrow, as-of, source link, short-history and stale flags, sparkline
  - contribution bar per sleeve
  - beta table (ridge and univariate with t-stats), heatmap-coloured, with the sign-check column
  - regime detail: state stats table and the BIC values
- **Info icon:** a `<button aria-label="About {title}" aria-describedby=…>`. It opens on hover, focus and tap, and closes on Escape or an outside tap. The tooltip text is read from `glossary.json` with the as-of date filled in from the Figure.
- Footer: "Educational. For understanding and monitoring, not advice."

- [ ] **Step 1: Failing tests.** `test_tabs_title_case` (Overview, Drivers). `test_every_info_icon_has_glossary_entry` (scan `data-glossary` attributes). `test_info_icon_is_button_with_aria`. `test_no_texture_behind_data` (in `app.css`, the texture variable is used only on `body` and `.panel` and never on `table`, `.chart` or `.figure`). `test_footer_line_present`. `test_animation_default_off`.
- [ ] **Step 2:** FAIL. **Step 3:** Build. **Step 4:** PASS, then run the `/dataviz` colour validator on the chart palette (light and dark) and fix anything that fails. **Step 5:** `/design:accessibility-review`: contrast of text over the texture in both modes, keyboard path through every info icon, screen-reader names. Fix findings. **Step 6:** Commit.

### Task 14: Phase 1 verification

Load `/superpowers:verification-before-completion`.

- [ ] **Step 1:** `pytest -q` → all pass. Paste the summary line.
- [ ] **Step 2:** On the Mac: `python -m pod_desk.probe --record`. Every configured series and ticker shows ok, or a reason that gets written into `docs/known-gaps.md`.
- [ ] **Step 3:** On the Mac: `python -m pod_desk`, then click Refresh Now. Then check by hand and log the results in `docs/verification-phase1.md`:
  - EEM, EMB and EMLC last close and 1M return vs Yahoo's page
  - the benchmark name for EEM, EMB and EMLC vs the issuer's fund page
  - DTWEXEMEGS, BAMLEMCBPIOAS and VXEEMCLS latest value and date vs FRED's page
  - DFII10 z vs the Macro Terminal's
  - the regime label vs its stats table
- [ ] **Step 4:** Write the beta sign-check table into `docs/verification-phase1.md`. Any unexpected sign stays visible; it is never forced.
- [ ] **Step 5:** README: run instructions, `.env` setup, what each tab shows, Phase 1 known gaps. Commit `docs: phase 1 verification`.

---

## Known Gaps Going In (Phase 1)

- The ICE BofA regional and rating sub-index IDs for Asia and EMEA, and the OECD CLI dataflow key, are not yet confirmed live. The probe settles them.
- Credit betas use an ETF proxy history (Decision 5). Their signs are only as good as that proxy.
- Nothing has been checked against live data from this workspace. Live checks are Task 14 on the Mac.
