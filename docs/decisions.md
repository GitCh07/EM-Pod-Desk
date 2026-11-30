# Scoring decisions and the research-bias check (Phase 1)

Thesis under test: *a sleeve's bias = Σ (ridge beta to each driver × that driver's current z), betas fit on the last 36 months, bias word from the score's percentile within its own history.*

| Bias | Risk in this design | What the desk does about it |
|---|---|---|
| Leader | Drivers are US-centric (US dollar, US yields, VIX); proxies are the biggest ETFs, and EEM is about a quarter China. | EMXC and the FTSE-family sleeves sit beside EEM so one China-heavy index does not speak for all EM. Country-level drivers (local rates, FX carry, terms of trade) arrive in Phase 2. Noted as a known blind spot until then. |
| English | The only China growth read is the OECD leading indicator; NBS and Caixin PMIs are not free through FRED or OECD. | Labelled "China growth proxy (OECD CLI)". Listed in the guide's blind spots. |
| Narrative | "A weak dollar is good for EM" and "spreads drive hard-currency debt" are stories, not measurements. | Signs are estimated, never set. The sign check compares estimates with these expectations and only displays the result; an unexpected sign stays visible and is never forced. |
| Confirmation | A single score looks decisive even when the drivers explain little of the sleeve's returns. | The beta table shows R² for every sleeve, and a sleeve whose drivers explain under 10% of its 36-month returns is flagged "Drivers explain little of this sleeve". Contributions per driver are shown, not just the total. |
| Recency | A 36-month window describes only the latest period (for now, mostly 2023–2026). | Each driver's full-history univariate beta sits beside its 36-month beta, so you can see when the recent relationship has drifted from the long-run one. |

Further rulings from the check:

- **Percentile comparability.** The ICE BofA spread drivers have only about three years of history on FRED, so their z history is short. The **score** shown uses every available driver. The **percentile and bias word** are computed on the part of the score built from drivers with at least 60 months of z history, compared with the same part's own history. The drivers left out are listed on the card. This keeps the comparison like for like.
- **Units.** The z is a Macro-Terminal-style trend signal (short pace against long pace). The beta is a sensitivity of monthly sleeve return to a one-standard-deviation monthly driver move. Their product is a *driver-implied tilt*, not a return forecast. The info icon says so.
