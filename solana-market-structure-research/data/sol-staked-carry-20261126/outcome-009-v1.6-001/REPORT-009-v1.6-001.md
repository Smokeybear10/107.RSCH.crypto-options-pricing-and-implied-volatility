# Protocol 009 v1.6 outcome 001: NOT SUPPORTED

The SOL staked carry was long JitoSOL plus a short SOL perpetual, with a 60% margin target and 25 bp a side. It did not beat 3-month T-bills over 2022-12-01 .. 2026-11-01. It failed six of the seven primary criteria; only the drawdown criterion (C6) passed. Under the frozen decision rule (§8 of `protocol-009-v1.6/protocol-009-v1.6.md`), any false criterion gives NOT SUPPORTED. The US-venue criteria (C8, C9) are unresolved, because the venue's instrument list was not retrieved, and that cannot change the decision. Nothing in 009 is retuned (pre-capture rules 001 R4).

## Custody
- **Frozen protocol:** `protocol-009-v1.6/`, list sha256 `93dda52b38eb013ae68c47100b78d456291a7109fc7c9dccd52fae3ddf14fce0`. Its fresh-agent review gave PASS WITH NOTES (`autopilot/reviews/review-009-v1.6-2026-11-26.md`).
- **Operator steps (rules 001 R1, addendum 002):**
  - The frozen list checked OK on the Mac.
  - The native fixtures passed 1102/1102 (CPython 3.13.5, macOS arm64). The cases digest was `883b643d…`, accepted by addendum 002: six FRED-fallback worlds differ only by one last-digit rounding in a descriptive number.
  - The capture was run once, attended.
- **Capture record:**
  - The record pin `6ddfeee079865a8df9815620d8dc2285e5210ba0c627955227d7611379099c4b` was pasted by the operator in the chat. It was recorded in `autopilot/runs.ndjson` before any analysis, and equals the file on disk.
  - Phase 1 COMPLETED: 105 reads, 0 retries, 212,410 bytes. The requests were 6 Binance klines (all 200), 1 FRED (200) and 97 Kobe windows (all 200).
  - `cde-instruments` answered HTTP 401, so the plan was `US_SKIPPED_INSTRUMENTS_NOT_RETRIEVED` and Phase 2 did not run: there were no Phase-2 answers and no US funding was captured. The capture stopped at `plan2` with 108 files.
- **Analysis:**
  - `p009.py analyze` ran twice natively, into `run-a/` and `run-b/`. Both gave NOT SUPPORTED with `results_canonical_sha256` `a95c8540917ad5ddf249f63589346f13471f9bf1cb76c5ee700c42ce4cce182a`.
  - The two folders are byte-identical except `run-info.json`.
  - `results.json` sha256 is `bc7163748bc32c247a5c22ca5813535e83465f4a5bebd8068dfbeeeb554179c7`.
- **Gates:**
  - Gate A passed, with no problems.
  - Gate B passed, with no problems:
    - cash source FRED DGS3MO, 1,040 cash days;
    - 1,425 JitoSOL ratio observations;
    - 4,292 Binance funding events in the window, largest gap 8 h;
    - 34,344 primary hours;
    - 15 SOL candle hours filled from Binance klines (2023-03-04, 2025-10-25, 2026-05-08), none missing.

## Criteria (S1 = 25 bp a side, 47 months)
| | Criterion | Result | Value |
|---|---|---|---|
| C1 | 95% block-bootstrap CI of the mean monthly excess above 0 | **false** | mean −0.046%/month, CI −0.472% .. +0.364% per month |
| C2 | 12 × mean monthly excess ≥ 2.0%/yr | **false** | −0.56%/yr |
| C3 | Both halves positive | **false** | first 23 months +0.033%/month, last 24 months −0.123%/month |
| C4 | Excess at stress costs (S3, 62 bp a side) ≥ 0 | **false** | −3.20%/yr |
| C5 | No liquidation | **false** | 4 liquidations, at SOL hourly highs of $16.91 (2023-01-09), $23.41 (2023-01-14), $54.38 (2023-11-10) and $263.56 (2025-01-18) |
| C6 | Max daily drawdown ≥ −10% | true | −8.58% |
| C7 | Mean excess without the top 3 months > 0 | **false** | −0.195%/month |
| C8 | US window hurdle and funding | unresolved | US venue not captured (instruments HTTP 401) |
| C9 | US $10k whole-contract replay | unresolved | same |

## Where the money went (S1, as a fraction of starting capital over 47 months)
- **Strategy total return: +17.09%.**
- **Staking (JitoSOL ratio growth): +17.46%.**
- **Binance funding received on the short: +8.14%.**
- **Price legs:** long +208.31%, short −206.14%, so +2.17% net (hedge slippage between rebalances).
- **Trading costs: −7.51%.**
- **Liquidation penalties: −3.18%.**
- **T-bills over the same months:** +20.0%. The mean is 0.389% a month, about 4.76% a year compounded.

The carry earned about 25.6% of capital gross (staking plus funding). Costs and liquidations took 10.7% of it, and cash beat what was left.

## Variants (12 × mean monthly excess)
| Variant | Excess | Liquidations |
|---|---|---|
| S0, no costs | +1.23%/yr (CI on the monthly mean −0.289% .. +0.509%) | 4 |
| S1, base | −0.56%/yr | 4 |
| S3, stress costs | −3.20%/yr | 4 |
| Funding only (no staking) | −4.66%/yr | 4 |
| 15% maintenance | −0.08%/yr | 0 |
| 35% maintenance | −2.80%/yr | 18 |

Even with no costs at all, the excess stays under the 2% hurdle. No margin variant reaches it.

## Items required by rule 001 R3
- **Sign/unit verdict:** none. No US funding was captured, so the check did not run.
- **US hours without a funding event, and Phase-2 answers by kind:** none (Phase 2 did not run).
- **Capture exit code:** the capture stopped at `plan2` with the primary series complete. This is exit 3 under §9; the code itself was not printed in the chat.
- **Platform (addendum 002):** both runs were native on the operator's Mac. A Linux replay may differ in the last digit of some numbers through the platform's `pow`.

## What this means
In this window, staked SOL carry, delta-neutral at retail costs and retail margin, was not an edge over T-bills. Its gross carry was real, about 6.5% a year of capital, but it was too small to pay for rebalancing, the liquidations in sharp rallies, and a 4–5% cash rate. This result is final for 009 (rule 001 R4): there is no v1.7 after the data have been seen. The next item is the workflow's Queue 2: the "no edge found" summary of the screened mechanisms, and a question to the operator before anything new.

The US-venue part was never tested: the Coinbase Derivatives instrument list now needs authentication. Any later look at a US venue would be a new, separately frozen study with its own window starting no earlier than 2026-11-06 (rule 001 R2).
