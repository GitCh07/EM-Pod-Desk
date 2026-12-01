# EM Pod Desk

A personal desk for international equities (developed ex-US), EM equity and EM debt. It scores the global drivers that move these markets, turns them into a tilt for each sleeve from betas it estimates itself, finds the current EM regime with a hidden Markov model, and shows it all on one local page. Every number carries its source, as-of date and link; anything it can't get says **Unavailable** and why.

Educational. For understanding and monitoring, not advice.

This is **Phase 1**: drivers, regime, Overview, Drivers, Regime and Sources pages. Countries and debt, funds, risk, news and the pod note come in later phases.

## Start it on your Mac

1. Download `EM-Pod-Desk.zip`, double-click it so it unzips into **Downloads**.
2. Open the **EM-Pod-Desk** folder, right-click **Start EM Pod Desk.command**, choose **Open**, then **Open** again (Mac asks once because the file came from the internet).
3. The first time, it opens a file called `.env` in TextEdit. Fill in two lines, save, close it, and double-click **Start EM Pod Desk.command** again:
   - `FRED_API_KEY=` your 32-character key from fredaccount.stlouisfed.org/apikeys
   - `EDGAR_USER_AGENT=` your name and email, e.g. `Tyler Smith tyler@example.com`. No SEC account needed; the SEC just asks who is calling.

A Terminal window opens, installs what it needs the first time, and opens http://127.0.0.1:8770. The first build takes a few minutes; the page tells you when it's ready. It refreshes every night at 2:17 AM New York time, and **Refresh now** runs one any time.

**To stop it:** close that Terminal window. **To remove it:** delete the folder.

If Python isn't found, install it from python.org (3.11 or newer).

## What you're looking at

- **Overview:** the EM regime, the tilt for each of the 12 sleeves (how today's driver moves line up with what that sleeve has tended to gain from), flags, and each sleeve's ETF moves. Each sleeve card names the index from the ETF's prospectus on SEC EDGAR, with the filing linked.
- **Drivers:** each global driver's latest value, z, direction and five years of history; what drives one sleeve; the beta table; the sign check.
- **Regime:** the hidden Markov model's current state, its five-year path, and what each state looks like.
- **Sources:** whether FRED, Yahoo Finance, SEC EDGAR and OECD answered, how to fix any that didn't, and every figure that's unavailable and why.

Every ⓘ explains the number next to it: what it is, how it's worked out, how to read it, where it comes from. The palette button switches between four skins (Terminal, Ledger, Treasury, Paper); the lightning button turns motion on or off (off by default).

## For checking the data or the code

```bash
python3 -m pod_desk.probe          # tries every series once and prints ok or BAD with the reason
python3 -m pod_desk --refresh      # one refresh in Terminal, then exit
python3 -m pytest -q               # the test suite, offline, on synthetic data
```

## Choices worth knowing

The scoring decisions and the research-bias check are in `docs/decisions.md`. In short:

- Driver z is the Macro Terminal's: short pace minus long pace over ten years of median absolute deviation. If you set `macro_terminal_cache` in `pod_desk/config.toml` to your Terminal's `cache.json`, the 10-year real yield's z is read from it, and any disagreement is flagged.
- Betas are ridge regressions on the last 36 complete months, because ten correlated drivers on 36 points overfit with plain OLS. No sign is set by hand.
- FRED keeps about three years of ICE BofA spreads. Spreads show as current readings; the credit beta uses EMHY minus IEI returns as a labelled proxy for spread changes, and the percentile leaves short-history drivers out so it compares like with like.
- Gold is the GLD price (FRED dropped the LBMA series); China growth is the OECD leading indicator.

## Palettes

Four skins, picked from the palette button: **Terminal** (amber on graphite, the default), **Ledger** (banker's green), **Treasury** (navy and brass) and **Paper** (daylight). Panels are frosted glass over a still ASCII field; data always sits on the glass, never on the field.

## Layout

```
pod_desk/            Python package: config, providers, scoring, regime, snapshot, server
  providers/free/    FRED, Yahoo (yfinance), SEC EDGAR (edgartools), OECD
  config.toml        sleeves, drivers, schedule, provider; swap data vendors with one line
static/              the page: index.html, app.js, app.css, glossary.json
docs/                spec, plan, decisions, accessibility audit, verification log
tests/               pytest suite; tests/fake.py is a test-only synthetic provider
data/                cache.sqlite and snapshot.json (created on first run, git-ignored)
```

`.env` holds your keys and is git-ignored; never commit it.
