# Phase 1 verification

## Done in the build workspace (2026-11-30)

| Check | Evidence |
|---|---|
| Test suite | `python3 -m pytest -q`: 133 passed (parsing, signal maths, Macro Terminal parity, betas, sleeves, HMM labelling, snapshot traceability, glossary coverage, server, page structure, real-browser render and keyboard) |
| Macro Terminal parity | One-off run against the Terminal's own `signal()` on the same data: z identical (to 1e-12) for daily level and monthly pct, diff and level. Daily `pct` differs by design: the Terminal's formula divides by zero there, so the desk counts elapsed days (`docs/decisions.md`). |
| Real providers, no network | `python3 -m pod_desk --refresh` with the real FRED, Yahoo, EDGAR and OECD code and every host blocked: finished in about 45 seconds, 0 numbers shown, every figure "Unavailable" with the actual fetch error, FRED key absent from the snapshot. |
| Accessibility | `docs/accessibility.md`: axe-core clean in all 3 palettes × 2 modes × 2 tabs; contrast pairings computed; keyboard tests pass. |
| Hallmark sloplint | `--scope app --render`: 0 FAIL, 1 WARN (F25, first column pinned on phones). |

## Not done: needs live data (run on your Mac)

The build workspace and the Mac sandbox both block FRED, Yahoo, SEC and OECD, so **no number on the desk has been checked against its source yet.** On your Mac:

1. `python3 -m pod_desk.probe --record`. Every line should say `ok`. Write any `BAD` line here with its reason.
2. `python3 -m pod_desk`, wait for the first build, then fill in this table from the page and the source:

| Item | Desk shows | Source shows | Source link | Match? |
|---|---|---|---|---|
| EEM last close and date | | | https://finance.yahoo.com/quote/EEM | |
| EEM 1M return | | | Yahoo, adjusted close 30 days apart | |
| EMB last close and date | | | https://finance.yahoo.com/quote/EMB | |
| EMLC last close and date | | | https://finance.yahoo.com/quote/EMLC | |
| EEM benchmark (from prospectus) | | MSCI Emerging Markets Index | iShares EEM page | |
| EMB benchmark | | J.P. Morgan EMBI Global Core Index | iShares EMB page | |
| EMLC benchmark | | J.P. Morgan GBI-EM Global Core Index | VanEck EMLC page | |
| DTWEXEMEGS latest value and date | | | https://fred.stlouisfed.org/series/DTWEXEMEGS | |
| BAMLEMCBPIOAS latest value and date | | | https://fred.stlouisfed.org/series/BAMLEMCBPIOAS | |
| VXEEMCLS latest value and date | | | https://fred.stlouisfed.org/series/VXEEMCLS | |
| DFII10 z vs Macro Terminal's z | | | Terminal's Board | |
| Regime label agrees with its stats row | | | Drivers tab, Regime states | |

3. Copy the **Sign check** table from the Drivers tab here. An unexpected sign stays visible; it is never forced.

The "Done means" list in the spec also names one active EM equity fund, one active EMD fund and one DM ex-US index fund. Those are Phase 3 (funds), and get verified there.
