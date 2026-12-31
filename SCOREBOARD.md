# Manifold Low-Trader Scanner — Public Scoreboard

**Mode:** PAPER (`DRY_RUN=1`) | **Strategy:** Hydrogen Only (`gemini-4-hydrogen`) | **Triage:** `gemini-3.5-flash-lite`

**Settings:** Clip `Ṁ3.00` | `MIN_LIQUIDITY=100` | `MIN_EDGE=0.12` | **Last Run (UTC):** 2026-12-31T22:14:46Z (#1)

**Daily Quotas (UTC):** Hydrogen `5/15` (2026-12-31) | Flash 3.8 Ensemble: `OFF`

## Primary Graduation Gate (`DRY_RUN=0` Decision Metric)

**Progress:** `0 / 30–50` resolved paper trades — keep `DRY_RUN="1"` until 30–50 resolve with positive post-slippage ROI% & Net Ṁ P/L.

| Primary Metric | Value |
| :--- | ---: |
| **Realized Post-Slippage ROI%** | **—** |
| **Net Simulated Ṁ P/L** | **Ṁ+0.00** |
| Total Simulated Staked | Ṁ0.00 |
| Simulated Win Rate | — (0/0) |
| Logged (Total / Open / Resolved / Canceled) | 1 / 1 / 0 / 0 |
| Simulated Trades (Open / Resolved) | 0 / 0 |

## Reference Brier Scores (Lower Is Better — Selection-Bias Caveat)

> *Note: Filtered Brier Δ computed only on traded `>=12pp` edge bets suffers from selection bias and is shown for reference only. Use **Realized Post-Slippage ROI% & Net Ṁ P/L** above as the primary `DRY_RUN=0` gate.*

| Model | All Resolved (n) | Stage-4 Subset (n=0) |
| :--- | ---: | ---: |
| Blind Hydrogen (`gemini-4-hydrogen`) | — (0) | — |
| Blind 3.8 Flash (`gemini-3.8-flash`) | — (0) | — |
| Active Stage-3 Estimate (Hydrogen or Ensemble) | — (0) | — |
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
| Will a G20 nation, the EU, or a US state enact a dedicated tax on… | `s0:no_rss_headlines` |
| Will an AI exceed 50% on both the Remote Labor Index (RLI) and AP… | `s0:no_rss_headlines` |
| Will AI rights / AI welfare become an organized political movemen… | `s1:irrelevant_rss` |
| Will a serious real-world AI loss-of-control incident (rogue agen… | `s3:hydrogen_confidence_low` |
| Will a verified Self-Sustaining AI Agent (earning ≥$10k & paying … | `s0:no_rss_headlines` |
| Will world leaders (including the US and China) agree to a fronti… | `s2a:error:TimeoutError` |
| Will an AI-assisted cyberattack cause a major disruption to G20 c… | `s1:non_objective` |
| Will 100,000 or more commercial humanoid robots ship globally in … | `s2a:error:TimeoutError` |
| Will an API-accessible AI beat a panel of specialist doctors in a… | `s2a:error:TimeoutError` |
| Will AI biological design win Science Breakthrough honors and ≥10… | `s1:non_objective` |
| Will ≥3 of OpenAI, Anthropic, Google DeepMind, and Microsoft AI r… | `s0:no_rss_headlines` |
| Will the best open-weight AI model lag ≥6 months behind the close… | `s2a:error:TimeoutError` |
