# Build: International & EM Pod Desk

(Copied from the project doc `claude/intl-em-pod-desk-prompt.md`, 2026-11-30. This is the binding spec; plans argue from it.)

## Who it's for and why
For me. Personal build, my own style, not a work tool and not an intranet project. I'm heading coverage of international equities (developed ex-US), emerging-market equities, and emerging-market debt (hard currency, local currency, EM corporates). I want one desk that:
1. Scores the global drivers that move these markets and turns them into a bias per sleeve, using the scoring approach from my Macro Terminal.
2. Scores countries (sovereign fundamentals, EMD value, equity value/momentum).
3. Tracks a watchlist of mutual funds, index funds and active ETFs in these sleeves, and screens for new ones.
4. Aggregates news and an event calendar by country.

It is for understanding and monitoring, not advice. No buy/sell/rating language. One-line note that it's educational.

Hard rules:
- Free data only for v1. Never invent or estimate a number. Missing = "Unavailable" with the reason.
- Every figure carries source, as-of date and link. Holdings show their N-PORT as-of date (typically 2–5 months old).
- Proxies are labelled as proxies (e.g. "EMB price, proxy for JPM EMBI"). Proprietary index levels (MSCI, JPM EMBI/GBI-EM/CEMBI, FTSE) are never shown as if we had them.
- Each fund's benchmark is read from its prospectus, never hardcoded.

## Skills to load (in this order, as each stage begins)
1. /superpowers:writing-plans: plan before code; confirm genuine ambiguities with me first.
2. /ponytail: smallest complete build; reuse libraries (pandas, statsmodels, hmmlearn, scikit-learn, edgartools, yfinance, fredapi).
3. /anthropic-skills:research-bias-check: before finalizing scoring choices (leader/narrative/recency bias in EM is real).
4. /data-integration:market-data, /data-integration:reference-data, /data-integration:data-quality: provider layer, ticker→fund→share-class mapping, country/classification reference tables, cross-source checks.
5. /wealth-management:currencies-and-fx, /wealth-management:fixed-income-sovereign, /wealth-management:fixed-income-corporate: carry, hedging cost, spreads, DTS.
6. /wealth-management:factor-investing, /wealth-management:fund-vehicles, /wealth-management:performance-metrics, /wealth-management:performance-attribution: fund layer.
7. /wealth-management:historical-risk, /wealth-management:forward-risk, /wealth-management:volatility-modeling, /anthropic-skills:options-volatility-toolkit: risk tab and event vol.
8. /anthropic-skills:thesis-stress-test: weekly pod note (bull/base/bear).
9. Design, in this order (these are the only design skills; don't stack others on top):
   - /hallmark:hallmark: page layout and components.
   - /anthropic-skills:color-palettes: the colour scheme. Ask me which of my saved palettes to use before styling. Chart colours are derived from it and checked with the /dataviz colour validator (light and dark).
   - /anthropic-skills:texture-library: a subtle background texture on page and panel backgrounds only. Never behind charts, tables or numbers, so data stays readable. Ask me which texture, or offer two to choose from.
   - /dataviz: every chart, stat tile and heatmap.
   - /anthropic-skills:chart-motion for chart draw-in, and /anthropic-skills:motion-library only where a motion style earns its place. All animation behind one toggle, default OFF.
   - /design:ux-copy for labels and every info-icon text, then /design:accessibility-review last (contrast check covers the chosen palette over the texture; info icons checked for keyboard and screen-reader use).
10. /superpowers:test-driven-development during the build, /superpowers:verification-before-completion before saying it's done.

Update 2026-11-30 (Tyler): instead of a saved palette, create a few finance-themed palettes to choose between, and theme the desk as such.

## Architecture (match my screener / options desk)
- Local Python server + one HTML page, started with one command. SQLite cache. Exports to PDF and XLSX.
- **Provider layer.** `providers/free/` (FRED, yfinance, SEC EDGAR, BIS, World Bank, IMF, OECD, news RSS/GDELT) behind one interface with a fixed schema. A later `providers/<other>/` drops in via one config line without touching scoring or UI. Scoring and styling never call a source directly.
- **Theme layer.** Palette and texture live in one theme file (CSS variables), so swapping palettes is one change and never touches components or charts' logic.
- **Glossary.** One `glossary.json` holds every metric's short explanation; the info icons and the written guide both read from it, so they never disagree.
- **Macro Terminal link.** If the Macro Terminal's scored output is available locally (path in config), read its driver scores; otherwise compute the drivers here. Never fork its code.
- **Refresh.** Heavy jobs (HMM fits, rolling regressions, N-PORT pulls, Monte Carlo) run as a scheduled precompute (nightly, plus a "refresh now" button). Browser only draws. Optional later: export a read-only snapshot to GitHub Pages.
- Secrets (FRED key, EDGAR User-Agent email) in `.env`, never hardcoded. EDGAR under 10 req/s with caching.

## Info icons
A small info icon (ⓘ) next to anything that isn't self-explanatory: every score, metric, column header in the screener, chart title, flag, regime label and data caveat. Not on plain labels like "Ticker" or "Name".
- Opens on hover, tap and keyboard focus; closes on Escape or tapping away. Works on touch.
- Short: 1–3 plain-English sentences, in this order: what it is, how it's calculated (a short formula where one exists), how to read it (e.g. "higher = more spread risk"). Source and as-of date on a last line.
- Example (DTS): "Duration × spread. Estimates how much a bond fund loses if spreads widen by a set percentage; riskier issuers' spreads move more, so it captures risk that duration alone misses. Higher = more spread risk. Source: N-PORT holdings, as of [date]."
- Flags and proxies explain themselves too (e.g. "Benchmark family differs: this fund tracks FTSE, the comparison tracks MSCI; FTSE classifies South Korea as developed").
- Accessible: icon is a focusable button with an aria-label; tooltip linked via aria-describedby; meets contrast on the chosen palette and texture.

## Coverage universe (sleeves and their proxies)
Proxies are ETFs whose prospectus names the index they track. Confirm each benchmark from the filing at build time.

| Sleeve | Index it represents | Proxy candidates |
|---|---|---|
| Developed ex-US (all) | MSCI ACWI ex USA / MSCI EAFE | ACWX, EFA, IEFA |
| Developed ex-US, FTSE family | FTSE Developed All Cap ex US | VEA |
| Europe / Eurozone | MSCI Europe / MSCI EMU | IEUR, EZU, VGK (FTSE) |
| Japan | MSCI Japan | EWJ |
| EM equity | MSCI Emerging Markets | EEM, IEMG |
| EM equity, FTSE family | FTSE Emerging | VWO |
| EM ex-China | MSCI EM ex China | EMXC |
| EM hard-currency sovereign | JPM EMBI Global Core / Bloomberg USD EM Govt | EMB, VWOB |
| EM local-currency sovereign | JPM GBI-EM | EMLC |
| EM corporates | JPM CEMBI | CEMB |
| Hedged vs unhedged DM | — | HEFA vs EFA |
| Country ETFs | MSCI country indices | EWZ, MCHI/FXI, INDA, EWT, EWY, EWW, EZA, EWJ, EWG, EWU, etc. (configurable list) |

Reference data to maintain: MSCI market classification (DM / EM / Frontier) and FTSE classification per country, with a visible flag where they disagree (e.g. FTSE treats South Korea as developed, MSCI as emerging). Fund comparisons across benchmark families get a "benchmark family differs" flag.

## Layer 1 — Global driver bias (Macro Terminal, adapted)
Same machinery as the Macro Terminal (z-scores, percentiles, bullish/bearish bias, history sparkline), new inputs:
- Dollar: Fed EM-economies dollar index (FRED DTWEXEMEGS) for EM; advanced-economies index (DTWEXAFEGS) for DM ex-US.
- US rates: 10y nominal and real yields.
- EM credit: ICE BofA EM Corporate Plus OAS (BAMLEMCBPIOAS), regional (Asia / EMEA / LatAm) and rating (HY, BBB, B-and-lower) sub-indices; derived EM HY minus US HY spread.
- Volatility: Cboe EM ETF volatility index (VXEEMCLS) and the EM-vol minus VIX spread.
- Commodities (oil, copper, gold) and a China growth proxy.
- Global growth: OECD composite leading indicators where available.

Scoring: do NOT hand-set signs. For each sleeve, estimate rolling 36-month betas of sleeve returns to driver changes. Sleeve score = Σ(driver z × beta). Show the beta table so signs can be sanity-checked (local debt should load heavily on the dollar; hard-currency debt on spreads).

Data caveat to handle: since April 2026 FRED keeps only ~3 years of ICE BofA series. Use spreads as current readings; train long-history models on ETF price history instead.

## Layer 2 — Country scorecard (extends my sovereign risk scorecard)
Per country, each pillar a z-score within the EM (or DM) peer set, then a composite:
- External: current account, reserves vs short-term external debt, Eurobond maturities due in 24 months vs reserves (World Bank IDS).
- Fiscal: debt/GDP, interest cost/revenue.
- Monetary: real policy rate (BIS policy rate minus CPI).
- FX: spot (FRED bilateral series: DEXBZUS, DEXMXUS, DEXINUS, DEXKOUS, DEXSFUS, DEXCHUS, etc.), REER deviation from long-run average, carry-to-risk = (local policy rate − US rate) ÷ realized FX vol.
- Real-yield gap: local 10y real minus US 10y real where OECD publishes the long-term rate.
- Governance: World Bank governance indicators.
- Terms of trade: country-specific commodity basket (e.g. Chile–copper, Brazil–iron ore/soy, South Africa–PGMs/gold, Gulf–oil, Colombia–oil); weights from export composition data.
- EMD value: cross-sectional regression of spread (or yield proxy) on fundamentals + rating; residual = cheap/rich. If a free country spread series is not available, show "Unavailable" rather than substituting.
- Distress flags: IMF program status, spread above 1,000bp (market convention), maturity wall.
- Equity: country ETF 12-1 momentum and valuation (value + momentum per Asness, Moskowitz & Pedersen); risk-parity sizing for any illustrative rotation.

## Layer 3 — Regime
- Hidden Markov model (3–4 states) on EM equity returns, EM dollar index changes and EM HY returns (ETF-based for history). Label states from their statistics (e.g. risk-on/weak dollar, risk-off/strong dollar, carry/chop), not by assumption.
- Show current state + probability on every tab. Reuse my regime Monte Carlo for state-conditional paths.

## Layer 4 — Funds and ETFs (watchlist + screener)
Reuse Fund Lens logic (EDGAR source of truth, yfinance fills gaps, flags on disagreement). Add:
- Exposure vector from N-PORT: country/region weights, China and Taiwan weights, top-holding concentration (Herfindahl), local- vs hard-currency share, currency hedging, duration, spread duration.
- DTS for bond funds: Σ(weight × spread duration × spread). Show alongside duration.
- Macro fit: exposure vector × current country and driver scores = tailwind/headwind score.
- Regime record: return, vol and up/down capture vs the fund's prospectus benchmark proxy, split by HMM state.
- Skill vs beta: rolling regression on sleeve/factor proxies, active share vs benchmark ETF holdings, closet-indexing flag, tracking-error stability.
- Peer clusters: K-means on exposures (not category labels).
- Plus Fund Lens basics: fees net/gross, waiver expiry, manager tenure, data age, documents strip.
- Screener: filter by sleeve, any score, any exposure, fees, size, data age; save screens; one click adds a result to the watchlist.

Composite (starting weights, to be tuned and backtested, shown as components not just a total): macro fit 30%, regime-conditional risk-adjusted return 25%, skill/process 25%, cost and risk flags 20%.

## Layer 5 — Risk
- Watchlist/model portfolio: VaR and expected shortfall (historical + regime Monte Carlo), currency share of total risk, correlation matrix, DTS by country.
- Stress replays: 2013 taper tantrum, 2015 CNY devaluation, 2018 Turkey/Argentina, March 2020, 2022 dollar surge.
- Hedging panel: hedged vs unhedged DM ex-US, with the rate differential shown as the carry from hedging.
- Event vol: implied-vol term structure on liquid country-ETF options around scheduled elections (reuse options desk code).
- ETF stress gauge (v1.1): EMB/EMLC premium/discount to NAV from issuer files.

## Layer 6 — News and calendar
- Country-tagged headlines from free RSS/GDELT, deduplicated, filterable by country and sleeve.
- Calendar: central-bank meetings, elections, MSCI index review dates, JPM GBI-EM inclusion changes, IMF reviews. Source and date on every entry.
- Sentiment scoring behind a toggle, OFF by default.

## Tabs
Overview (sleeve biases, regime, top movers, alerts) · Drivers · Countries (scorecard heatmap + country drill-down) · Debt (spreads, DTS, carry-to-risk, distress) · Funds & Screener · Risk · News & Calendar · Pod Note.
Title-cased labels, sub-tabs for long sections, info icons where relevant, animations default off.

## Pod Note
One-page weekly export (PDF): sleeve biases and what changed, regime, top country moves, watchlist flags, and bull/base/bear per sleeve with what would change the view. Numbers come only from the desk; any written summary is optional, toggle OFF by default, cached. Uses the same palette as the desk, without the texture. Info-icon text appears as a short glossary footnote for any metric used.

## Out of scope for v1 (note, don't build)
Proprietary index levels, earnings revisions, CDS, Morningstar categories/ratings, frontier-market sleeve, ML ranking models (if added later: walk-forward with purged cross-validation; ~25 countries × monthly is a small sample), anything that recommends.

## Done means
- Verified by hand against: EEM, EMB, EMLC, one active EM equity mutual fund, one active EMD mutual fund, one DM ex-US index fund. Every displayed number matches its source; list any mismatch.
- Sign check on the driver beta table, printed in the guide.
- Tests for parsing, scoring math, DTS, carry-to-risk, HMM labelling and reconciliation, plus a test that fails if any score or metric renders without a glossary entry.
- Accessibility pass passes in both light and dark with the chosen palette and texture, including info icons by keyboard and screen reader.
- A guide (like my options-desk guide): every field, its source, its formula, its blind spots — generated from the same glossary as the info icons, with more depth.
- End with what was skipped or unverified, and any risk I should know.
