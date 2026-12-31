# `noanswerbot/manifold-gem-scanner` — Public Scoreboard

**Mode:** PAPER (`DRY_RUN=1`) | **Strategy:** Hydrogen Only Batched (`gemini-4-hydrogen`, batch=6) | **Triage:** `gemini-3.5-flash-lite`

**Settings:** Liquidity-Scaled Tiers (`Ṁ2–Ṁ12`) | `MIN_LIQUIDITY=100` | `MIN_EDGE=0.12` | `HTTP_TIMEOUT=240s` | **Last Run:** 2026-12-31T23:01:50Z (#2)

**Daily Quotas (UTC):** Hydrogen `18/18` (2026-12-31) | Flash 3.8 Ensemble: `OFF` | **Dedup Cache:** `52` IDs

## Primary Graduation Gate (`DRY_RUN=0` Decision Metric)

**Progress:** `0 / 30–50` resolved paper trades — keep `DRY_RUN="1"` until 30–50 resolve with positive post-slippage ROI% & Net Ṁ P/L.

| Primary Metric | Value |
| :--- | ---: |
| **Realized Post-Slippage ROI%** | **—** |
| **Net Simulated Ṁ P/L** | **Ṁ+0.00** |
| Total Simulated Staked | Ṁ0.00 |
| Simulated Win Rate | — (0/0) |
| Logged (Total / Open / Resolved / Canceled) | 31 / 31 / 0 / 0 |
| Simulated Trades (Open / Resolved) | 0 / 0 |

## Reference Brier Scores (Lower Is Better — Selection-Bias Caveat)

> *Note: Filtered Brier Δ computed only on traded `>=12pp` edge bets suffers from selection bias and is shown for reference only. Use **Realized Post-Slippage ROI% & Net Ṁ P/L** above as the primary `DRY_RUN=0` gate.*

| Model | All Resolved (n) | Stage-4 Subset (n=0) |
| :--- | ---: | ---: |
| Blind Hydrogen (`gemini-4-hydrogen`) | — (0) | — |
| Blind 3.8 Flash (`gemini-3.8-flash`) | — (0) | — |
| Active Stage-3 Estimate | — (0) | — |
| Revised Hydrogen (Post Devil's-Advocate) | — | — |
| Manifold Crowd Entry Odds | — (0) | — |
| Raw Hydrogen Δ vs Manifold (ref only) | — | — |

## Open Simulated Positions

_No open simulated positions yet._

## Recent Resolved Predictions

_No resolved predictions yet._

## Latest Run Skipped Candidates

| Question | Stage / Reason |
| :--- | :--- |
| Will AI cause a disaster with 1 million deaths or $100 billion in… | `s0:rss_fetch_failed` |
| Will world electricity output leave its normal range by 2027? | `s0:rss_fetch_failed` |
| Will US investment in computers and software reach 5.7% of GDP by… | `s0:no_rss_headlines` |
| Will 2027 be a record year for extreme moves in physical goods pr… | `s1:irrelevant_rss` |
| Output of the 2027 New Year's Function? | `s1:non_objective` |
| Will a G20 nation, the EU, or a US state enact a dedicated tax on… | `s0:no_rss_headlines` |
| Will an AI exceed 50% on both the Remote Labor Index (RLI) and AP… | `s0:no_rss_headlines` |
| Will AI rights / AI welfare become an organized political movemen… | `s1:irrelevant_rss` |
| Will a verified Self-Sustaining AI Agent (earning ≥$10k & paying … | `s0:no_rss_headlines` |
| Will AI biological design win Science Breakthrough honors and ≥10… | `s1:irrelevant_rss` |
| Will ≥3 of OpenAI, Anthropic, Google DeepMind, and Microsoft AI r… | `s0:no_rss_headlines` |
| AI cause a disaster with 100,000 deaths or >$100 billion in damag… | `s1:non_objective` |
| An LLM beats Minecraft without "keep inventory" or any cheats/ext… | `s0:no_rss_headlines` |
| Will the highest ECI (Epoch Capabilities Index) by EOY 2027 be >=… | `s0:no_rss_headlines` |
| Will @LoganTCollins (Logan Thrasher Collins) ever win the Nobel P… | `s0:keyword_personal_or_joke` |
| Will there be More NO Holders Than YES Holders on this Market? | `s0:keyword_personal_or_joke` |
| will this question get me over 300 mana from YES answers in a day? | `s0:no_rss_headlines` |
| Will X Mail launch by the end of 2027? | `s1:irrelevant_rss` |
| Will FlexAir 9 release before the end of 2027? | `s1:irrelevant_rss` |
| Will Trump intervene or make public statements supporting Johnny … | `s0:no_rss_headlines` |
| Will Matt Walsh leave the Daily Wire by the end of 2027? | `s1:error:HTTPError` |
| Will the NRA reverse their stance of protecting gun rights for tr… | `s0:no_rss_headlines` |
| Will the US Navy continue their streak of never having a nuclear … | `s1:irrelevant_rss` |
| Will Eli Manning and Abby Mcgrew still be together at the end of … | `s1:non_objective` |
| Will roon score higher on the Mental Rotations Test at EOY 2028 t… | `s0:no_rss_headlines` |
