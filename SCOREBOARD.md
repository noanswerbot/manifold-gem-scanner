# `noanswerbot/manifold-gem-scanner` — Public Scoreboard

**Mode:** PAPER (`DRY_RUN=1`) | **Version:** `v4.8` | **Pipeline:** `100 → 54` (`18 H` + `36 F` blind) → `≤3 H` S4 calls/run (`162 markets/day`)

**Settings:** Tiers `Ṁ7–Ṁ60` (`MAX_SLIP_PP=7.5`, step-down to `Ṁ2`) | `SHRINK=0.78x` | `BAND=0.40–0.60` | `RSS<=30d` | `MIN_EDGE=0.12` | **Last Run:** 2027-01-01T20:24:46Z (#3)

**Daily Quotas (PT):** Hydrogen `6/18` (2027-01-01) | Flash `6/18` (2027-01-01) | **Lanes:** `news_rss=59` / `base_rate_50=8` | **TP50_sim Hits:** `0` | **Dedup Cache:** `157` IDs

## Primary Graduation Gate (`DRY_RUN=0` Decision Metric)

**Progress:** `0 / 30–50` resolved paper trades — keep `DRY_RUN="1"` until 30–50 resolve with positive post-slippage ROI% & Net Ṁ P/L.

| Primary Metric | Value |
| :--- | ---: |
| **Realized Post-Slippage ROI%** | **—** |
| **Net Simulated Ṁ P/L** | **Ṁ+0.00** |
| Total Simulated Staked | Ṁ0.00 |
| Simulated Win Rate | — (0/0) |
| Logged (Total / Open / Resolved / Canceled) | 67 / 66 / 1 / 0 |
| Simulated Trades (Open / Resolved) | 0 / 0 |

## Reference Brier Scores (Lower Is Better — Selection-Bias Caveat)

> *Note: Filtered Brier Δ computed only on traded `>=12pp` edge bets suffers from selection bias and is shown for reference only. Use **Realized Post-Slippage ROI% & Net Ṁ P/L** above as the primary `DRY_RUN=0` gate.*

| Model | All Resolved (n) | Stage-4 Subset (n=0) |
| :--- | ---: | ---: |
| Blind Primary (`model_used`) | 0.2500 (1) | — |
| Blind 3.8 Flash Ensemble | — (0) | — |
| Active Stage-3 Estimate | 0.2500 (1) | — |
| Revised (Post Devil's-Advocate) | — | — |
| Manifold Crowd Entry Odds | 0.2500 (1) | — |
| Raw Primary Δ vs Manifold (ref only) | +0.0000 | — |

## Open Simulated Positions

_No open simulated positions yet._

## Recent Resolved Predictions

| Market | Res | Side | Mkt | Est | Rev | Stake | Ṁ P/L |
| :--- | :---: | :---: | ---: | ---: | ---: | ---: | ---: |
| [Will the first trade on Manifold in 2027 [U…](https://manifold.markets/realTomBayes/will-the-first-trade-on-manifold-in) | YES | skip | 50% | 50% | — | — | — |

## Latest Run Skipped Candidates

| Question | Stage / Reason |
| :--- | :--- |
| Happy New Year: Will I verbally say Happy New Year to a non-relat… | `s0:keyword_personal_or_joke` |
| Will the US President or UK Prime Minister confirm the existence … | `s0:no_recent_rss_headlines` |
| Will Claudius Maximus (Terminator2) be one of the 10 most-followe… | `s0:no_recent_rss_headlines` |
| Will SBF receive a presidential pardon by mid 2028? | `s0:no_recent_rss_headlines` |
| Will Xi Jinping or successor be in Taiwan anytime before 2030? | `s0:no_recent_rss_headlines` |
| Will I do chores for 20+ minutes per day throughout 2027? (Ṁ10 bo… | `s0:keyword_personal_or_joke` |
| Will Tony Blair go to prison under a Restore Britain government b… | `s0:no_recent_rss_headlines` |
| Will Oprah and Stedman get married officially by the end of 2029? | `s0:no_recent_rss_headlines` |
| Will the Rongorongo (proto Rapa Nui) glyphs be deciphered by the … | `s0:no_recent_rss_headlines` |
| Will Linear A (Minoan Script Language) be deciphered by the end o… | `s0:no_recent_rss_headlines` |
| Will the SAFE AI Act pass with the core intact? | `s0:no_recent_rss_headlines` |
| Will I study for 4 hours per day until February? (Ṁ10 bonus) | `s0:keyword_personal_or_joke` |
| Will I restart every personal commitment that I fail prematurely … | `s0:keyword_personal_or_joke` |
| Will 10 or more US banks fail in 2027? | `s0:no_recent_rss_headlines` |
| Will McDonald's open a location in Yerevan, Armenia in 2027? | `s0:no_recent_rss_headlines` |
| Will I still be with him this year? | `s0:keyword_personal_or_joke` |
| Will I maintain a 2:1 ratio of cold to warm shower days in 2027? … | `s0:keyword_personal_or_joke` |
| Will I write a substack post every month in 2027? | `s0:keyword_personal_or_joke` |
| Will DeepSeek confirm a new flagship model predominantly pretrain… | `s0:no_recent_rss_headlines` |
| Will independent verifiers pass both OpenAI's Grand RH and genera… | `s0:no_recent_rss_headlines` |
| Will an open-weight AI model achieve a perfect score on the 2027 … | `s0:no_recent_rss_headlines` |
| Will Garmin announce a smart ring before 2029? | `s0:no_recent_rss_headlines` |
| Will Benjamin Netanyahu be alive on December 31 2028? | `s0:no_recent_rss_headlines` |
| Will there be a new record setting bounty announced in One Piece … | `s0:no_recent_rss_headlines` |
| Will Pete Rose be inducted into the Baseball Hall of Fame by the … | `s0:no_recent_rss_headlines` |
