# Protocol 007a: Solana's share of provider-attributed USDC circulation capacity → SOL 7-day return (exploratory)

## Status
- **A separately labelled exploratory test, frozen before any real-data computation.** The author computed no real supply level, share, predictor, return, threshold, coefficient or PnL, and made no data request. Root runs the frozen pipeline after independent review.
- **Protocol 007 is unchanged.** It stays a DATA GATE for the native point-in-time measurement target. That gate is a measurement result, not an economic rejection, and no 007 file was edited.
- **This test uses a different measure.** It switches to the provider-defined measure that root specified after its source review. That switch was made before any financial outcome.
- **Acceptable outcomes:** DATA GATE, MEASUREMENT GATE, INCOMPLETE or NOT SUPPORTED. Any positive result is provisional (see Qualification).

### Corrections to 007, from root's review (`source-review-007a-001.json`, sha256 663b12f3…)
- Some provider methodology is documented, so 007's blanket "undocumented" claim was too strong.
- Adapter timestamp arguments do not prove that all history is recomputed or backfilled with current code.
- Finding no qualified point-in-time source does not prove that none exists.
- Root's native route saves large bodies durably, so the bridge-size limit was not a Mac limitation.

## Hypothesis (direction fixed before outcomes)
- **Mechanism.** A rise in Solana's share of provider-attributed USDC circulation capacity marks dollar liquidity arriving on Solana. That liquidity is then deployed into SOL over the following days, so a positive 7-day SOL return follows. The effect should hold beyond SOL and BTC momentum and market drift.
- **Fixed specification:**
  - trailing 7-day growth in the share;
  - a fixed 2-day signal lag;
  - positive direction;
  - a 7-day SOL holding horizon, long or cash only;
  - one training-only trigger.
  - No sign, horizon, threshold or date-window sweep.
- **Rival explanations (from 007), handled by baselines or disclosed:**
  - issuer or treasury inventory;
  - bridge and CCTP rebalancing;
  - exchange custody moves;
  - provider methodology changes and backfills;
  - price-responsive issuance (reverse causality, absorbed by the momentum controls);
  - common beta and denominator effects;
  - unrelated uses.
- **Capacity is not buying.** Circulation capacity is not proof of customer buying or of deployed capital.

## Prior exposure (audit)
- **SOL prices are exposed.** The Coinbase SOL-USD hourly series (2021-12-01 … 2026-11-15) was used as outcomes in protocols 001–006. The evaluation window is therefore **not an untouched holdout**.
- **Daily data were also seen.** Daily Coinbase SOL and BTC candles up to 2026-11-06 were used in `public_sol_directional` (006 audit).
- **The provider share is new.** It was never computed. Root's probe inspected schema, types, row counts and timestamp coverage only.
- **The analyst may know broad narratives,** for example USDC growth on Solana in 2024–2025 and SOL's broad price path. For that reason:
  - C4 requires beating evaluation-period drift (buy-and-hold) and simple momentum rules;
  - C2 requires positive excess over a benchmark fitted only on prior matured labels.
- **Several hypotheses have been screened.** This is one of several screened hypotheses on exposed SOL outcomes (001–006, 007a).

## Measure and provider contract (root-reviewed)
- **Formula:** q[d] = Solana.`totalCirculating.peggedUSD` / all.`totalCirculating.peggedUSD`, on **exactly matching** provider day keys, for asset 2 (USDC).
  - The registry at server pin 3a9df0a8c19b0cae0a5bbfbbc466de7aef32bd9d identifies asset 2.
  - The price-multiplied `totalCirculatingUSD` is **not** used.
- **Name.** Provider-attributed circulation capacity share. It is not pure native Circle issuance, certified issuer circulation, customer buying or deployed capital.
- **Host.** `stablecoins.llama.fi`, unauthenticated, per official SDK pin 5afce71ff77424e64e3c71537549daaf435137a8. The general free docs list `api.llama.fi`; that discrepancy is preserved.
- **Accounting (pinned core).** Native minted plus incoming bridged balances, minus tracked unreleased balances and tracked exports, summed across chains globally. Coverage and fallback assumptions remain.
- **Vintage.** This is the current API vintage from root's two-GET probe at 2026-11-16T00:13:43Z.
  - Both reads returned 200, 793,263 bytes in total, 1.39 s overall, with a 1.10 s gap between starts.
  - Both were Cloudflare cache HITs: age 168 s and 1,005 s; Last-Modified 2026-11-16 00:10:54 and 2026-11-15 23:56:59 GMT.
- **Unknown.** Complete backfill scope, historical constituents, per-row revision lineage and correspondence with deployed code. The series is a **reconstruction as of the retrieval**, not what was known on each date.
- **Provider behaviour that limits interpretation:**
  - The newest daily row can be replaced with later hourly data within 25 h.
  - Trailing missing days can be extended with the last balance.
  - A flat run is therefore not proof of fresh observations.
  - Keys are Unix-second day keys rounded to the closest UTC day, not publication times.
- **The 2-day lag is an assumption,** not historical availability evidence.

## Inputs (frozen in `protocol-007a-inputs.json`; paths relative to the data root `/Users/thomasou/sol-research-staging-20261115/data`)
| Input | File | Pin |
|---|---|---|
| Solana USDC2 chart | `…/native-schema-probe-001/run-001/raw/00.body` | sha256 021e11f8…, 393,310 B |
| Global USDC2 chart | `…/run-001/raw/01.body` | sha256 33251f60…, 399,953 B |
| Probe receipts | `…/run-001/receipts.ndjson` | sha256 14772be1…; every field checked (index, id, URL, 200, no redirect, eof, no error, parse OK, bytes, hash) |
| Contract evidence | source review, probe freeze and manifest, acceptance, STOPPED | sha256 pinned; checked before any parse |
| SOL hourly | `shared-coinbase-SOL-USD-1h/coinbase-SOL-USD-1h-2021-12-01_2026-11-15.csv` | sha256 5e41eccf…, exact header, 43,427 rows |
| BTC daily (not yet retrieved) | `…/btc-coinbase-daily-007a/run-001/` (`receipts.ndjson`, `raw/00..05.body`) | must match `btc-request-manifest-007a.json` exactly |

- **BTC from 006b is not used.** The 006b BTCUSDT zips cover only 2025-06 … 2026-10, and they come from a different venue and quote currency.
- **Proposed BTC retrieval (root-owned, separate phase).**
  - Anonymous Coinbase Exchange `GET /products/BTC-USD/candles?granularity=86400`, 6 windows of at most 300 daily buckets, 2022-05-01 … 2026-11-14.
  - Caps: ≤ 2 MB in total, ≤ 400 KB per body, ≤ 120 s, ≥ 1.1 s between request starts.
  - No retries or redirects; the first failure stops retrieval.
  - Bodies and receipts are saved durably before the next request (`btc-request-manifest-007a.json`).
- **Until that retrieval exists, `p007a.py` stops with DATA GATE in stage A** and parses no value.

## Calendar and instants (UTC; frozen)
| Item | Rule / dates |
|---|---|
| Aligned table | every day J0 = 2022-05-12 (first Solana key) … Z = 2026-11-14 (last full UTC day of the SOL capture and of the BTC manifest) |
| Decision instant | T 00:00:00 |
| Provider keys used | T−9 … T−2, assumed available by T 00:00 |
| SOL feature fix F[d] | close of the hourly candle starting d 23:00, observed d+1 00:00 |
| SOL trade fix E[d] | close of the hourly candle starting d 00:00, observed d 01:00 |
| BTC close B[d] | Coinbase daily candle of day d, observed d+1 00:00 |
| Entry / exit / label maturity | E[T] at T 01:00 / E[T+7] at T+7 01:00 / label matures at T+7 01:00 |
| Delayed-entry stress | E[T+1] at T+1 01:00 → E[T+8] at T+8 01:00 |
| Training decisions | 2022-05-21 … 2023-05-20 (365 calendar days after the 9-day lookback) |
| Purge | 2023-05-21 … 2023-05-28 (8 days; every training label, including delayed ones, has matured before evaluation starts) |
| Evaluation decisions | 2023-05-29 … 2026-11-06 (1,258 days). The last decision's delayed exit uses E[Z]. |
| Halves (C5) | 2023-05-29 … 2025-02-15 and 2025-02-16 … 2026-11-06 |
| Coverage rule | a decision is in the study iff every day it needs lies in J0 … Z; this is the complete feasible overlap of Solana provider data, the SOL capture and the proposed BTC windows |

## Data rules (fixed before outcomes; no fill, interpolation or carry-forward)
- **Provider tail.** Keys on or after (UTC day of the first provider send − 2 days) are excluded. For the frozen probe that is 2026-11-14 onward, so the last settled key is 2026-11-13. Evaluation uses keys ≤ 2026-11-04.
- **Valid share day:** settled, both values present and finite, global > 0, and 0 < q ≤ 1.
- **Flat day.** A day whose value exactly equals the previous day's, in either series, is flagged. A decision whose window endpoint (T−9 or T−2) is flat is invalid.
- **Break.** A day with q[d] > 1.5·q[d−1], or 1.5·q[d] < q[d−1], is flagged. A decision whose window (days T−8 … T−2) contains a break is invalid.
- **Provider-valid decision:** all 8 keys T−9 … T−2 are valid share days, with no break and no flat endpoint.
- **Feature-valid decision (VF):** provider-valid, and both SOL and BTC momentum are defined.
- **Missing trade fixes.** A signal whose E[T], E[T+7], E[T+1] or E[T+8] is missing is skipped and counted. This rule depends on availability, never on values, and nothing is filled.
- **Returns never select data.** Nothing is deleted or selected on the basis of returns.

## Features, trigger and trades
- **Features:**
  - s(T) = q[T−2]/q[T−9] − 1;
  - SOL momentum m(T) = F[T−1]/F[T−8] − 1;
  - BTC momentum b(T) = B[T−1]/B[T−8] − 1.
- **Trigger (locked).** τ_s is the nearest-rank 90th percentile of s over the training VF days. It is computed from features only, before any label exists.
- **Primary signal:** VF(T) and s(T) ≥ τ_s.
- **Trades.** Evaluation decisions are scanned in order. When flat and signalled:
  - buy at E[T] and sell at E[T+7];
  - the next allowed decision is T+7 (back-to-back trades pay both fees);
  - there is one position at a time, with no overlap or double allocation.
- **Delayed-entry stress.** The same decisions, entering at E[T+1] and exiting at E[T+8].
- **Outcome:** r(T) = E[T+7]/E[T] − 1, a simple return on Coinbase last-trade proxies.
- **Net return** at per-side cost c: (1−c)²(1+r) − 1.
- **Portable arithmetic.** Only + − × ÷, sqrt and `math.fsum` are used, so every digest is platform-portable.

## Baselines and benchmark
- **B0 no trade:** 0.
- **Drift (buy-and-hold):** the mean r over all eligible evaluation days (VF and all four trade fixes present).
- **SOL momentum rule:** m ≥ τ_m. **BTC momentum rule:** b ≥ τ_b. Both thresholds are the training 90th percentiles on the same VF days, and both rules use the same trade engine.
- **Benchmark ŷ(T).** OLS of r on [1, m, b], refitted at **every** evaluation decision.
  - It uses only rows T′ ≤ T−8, whose labels matured at T′+7 01:00, before T 00:00. The code raises an error otherwise.
  - At least 300 rows are required.
  - Excess: e = r − ŷ.
  - It is never fitted on outcomes at or after the decision. Training and purge labels are used once they have matured.

## Uncertainty (dependence-aware)
- **Month-cluster bootstrap.** Trades are clustered by the calendar month of the decision day.
  - Each replicate draws the 43 evaluation months (2023-05 … 2026-11) with replacement and pools their trades.
  - 10,000 replicates, mulberry32 seed 7007, with the same draws for e, net S1 and r.
  - Replicates with no trade are dropped and counted.
- **Interval:** sorted[floor(q·(R−1) + 0.5)], q = 0.025 and 0.975.
- **Limitations:**
  - Dependence across months (persistent supply regimes) is not captured, so intervals may be too narrow.
  - e is conditional on the benchmark's forecasts.

## Costs and cash (no universal fee floor, no free maker fills, no execution-profit claim)
| Scenario | Cost per side | Basis (as read for protocol 006 on 2026-11-15; not re-read) |
|---|---|---|
| S0 | 0 | gross |
| S1 (criteria) | 10 bps | Binance.US Tier I taker 0.0190% plus about 8 bps for the book; state eligibility unresolved |
| S2 Kraken Pro | taker tier set by the strategy's own trailing-30-day traded notional, plus 2.1 bps | tiers $0+ 0.80%, $2.5K+ 0.60%, $10K+ 0.38%, $25K+ 0.35%, $50K+ 0.30%, $100K+ 0.25%, $250K+ 0.22%, $500K+ 0.20%, $1M+ 0.18% |
| S3 | 62 bps | Kraken $2.5K-tier taker plus 2 bps |

- **Coinbase Advanced** fees need sign-in, so they are unverified and not used.
- **Cost sensitivity.**
  - Mean net per trade and $1,000 final equity at 0, 5, 10, 20, 40, 62 and 100 bps per side.
  - The break-even cost per side is 1 − sqrt(1/(1 + mean r)).
- **Cash policy.**
  - Start with $1,000 or $10,000 **total** cash.
  - Long or cash only, with all current equity committed at each entry.
  - No leverage, shorting or double allocation; idle cash earns 0.
- **Strategies simulated:** primary, delayed primary, the SOL and BTC momentum rules, and one buy-and-hold leg (first to last eligible evaluation day).
- **Reported for each strategy:**
  - final equity and total return;
  - drawdown at daily 01:00 marks and at trade closes;
  - exposure, as a fraction of the evaluation span;
  - trades per year;
  - traded notional;
  - mean cost per side.
- **What this is.** Conditional PnL on proxy closes, not validated executable profit.

## Gates (all run before any statistical outcome)
| Stage | Gate | Rule | Failure → |
|---|---|---|---|
| A1 | contract evidence | 6 pinned evidence files present with matching sha256 | DATA GATE |
| A2 | provider receipts and bodies | receipts sha256 pinned. Each of the two receipts: index, id, URL, status 200, response_url = URL, eof, no error, parse success. Body bytes = receipt = file size; body sha256 = receipt = pin | DATA GATE |
| A3 | SOL capture | sha256 pinned, exact header | DATA GATE |
| A4 | BTC | manifest sha256 pinned. Six receipts in order with the same per-receipt checks. ≤ 400 KB per body, ≤ 2 MB total, start gaps ≥ 1.1 s, first send to last receive ≤ 120 s; STOPPED.json COMPLETED if present | DATA GATE |
| B1 | schema and parse | arrays of rows; digit-string or integer day keys that are multiples of 86,400 and strictly increasing; numeric `totalCirculating.peggedUSD` (no NaN or Infinity); well-formed, unique SOL hours and BTC days inside their windows | MEASUREMENT GATE |
| B2 | values | on settled days in J0 …: finite, ≥ 0, global > 0, share ≤ 1 (zero violations) | MEASUREMENT GATE |
| B3 | join coverage | valid share days ≥ 98% of settled calendar days | MEASUREMENT GATE |
| B4 | flat days | ≤ 2% per series | MEASUREMENT GATE |
| B5 | breaks | ≤ 2% of days | MEASUREMENT GATE |
| B6 | SOL fixes | E and F each present on ≥ 99% of the table days | MEASUREMENT GATE |
| B7 | BTC closes | present on ≥ 99% of the table days | MEASUREMENT GATE |
| C | feature coverage | ≥ 300 of 365 training days VF; ≥ 90% of evaluation days VF | MEASUREMENT GATE |

## Decision criteria (evaluation period)
| Criterion | Rule |
|---|---|
| C1 independent events | ≥ 30 primary trades from ≥ 12 distinct entry months |
| C2 incremental | mean e > 0, and the bootstrap 2.5% bound > 0 |
| C3 economic | mean net at S1 > 0, and the bootstrap 2.5% bound > 0 |
| C4 beats drift and naive rules | mean r of primary trades > max(0, buy-and-hold mean r, SOL-momentum mean r, BTC-momentum mean r), counting a rule only if it traded |
| C5 stable | each half has ≥ 5 trades and mean e > 0 |
| C6 delayed entry | mean net at S1 of the delayed trades > 0 |
| C7 not outlier-driven | mean e excluding the 3 largest e > 0 |

- **INCOMPLETE** if C1 fails.
- **PROVISIONALLY SUPPORTED (EXPLORATORY; not alpha)** only if C1–C7 all pass.
- **NOT SUPPORTED** otherwise.

## Qualification (carried inside `results.json`)
- **Not a point-in-time measure.** It is a provider-defined, current-vintage reconstruction with an assumed lag.
- **Outcomes are exposed.** The SOL outcomes were exposed earlier, and this is one of several screened hypotheses.
- **A positive result is provisional.** It would need two further steps before any alpha claim:
  - a separately frozen, truly untouched window;
  - executable checks on fees, fills, size, latency and adverse selection.

## Untouched confirmation (pre-registered; only after PROVISIONALLY SUPPORTED)
- **When.** A later, separate job applies this exact rule, with τ_s unchanged, to decisions 2026-11-15 … 2027-05-14. It runs after 2027-05-23, on data retrieved then.
- **Confirmation requires:** ≥ 12 trades, mean e > 0 and mean net at S1 > 0.
- **Still a reconstruction.** A later provider vintage is still a reconstruction. Point-in-time evidence would need a forward daily snapshot collection, which is not started here and is root's decision.

## Power and size (synthetic fixtures only; `synthetic-tests-007a-001.json`)
- **Fixture design.** Five fixed seeds per level, with SOL-like noise (about 4% per day). The planted SOL drift on day d is κ·(q[d−2]/q[d−9] − 1), which uses decision-time provider information only.
- **Results:**

  | Synthetic world | Supported | Incomplete | Not supported | Mean e by seed (bps per trade) |
  |---|---|---|---|---|
  | null | 0 | 2 | 3 | −742 … +286 |
  | κ = 0.3 | 1 | 2 | 2 | −570 … +437 |
  | κ = 1.0 | 2 | 2 | 1 | −163 … +791 |
  | κ = 2.0 | 3 | 2 | 0 | +419 … +1,293 |
  | momentum only (no incremental content) | 0 | 1 | 4 | raw mean r was positive in all 5 seeds, but C2 failed in all 5 |

- **Trade counts.** The five synthetic share paths produced 19–40 trades, so INCOMPLETE is a realistic outcome.
- **Weekly volatility.** The fixtures' 7-day return volatility is about 12%, a SOL-like noise level chosen for the fixtures; it was not measured on the real series.
- **What is detectable.** Only effects of several hundred bps per 7-day trade are reliably detectable. A NOT SUPPORTED result rejects large effects only.

## Exact native commands (root; existing Python, no installs)
```sh
PY=/Users/thomasou/Github/RSCH/quant-platform/.venv/bin/python
DATA=/Users/thomasou/sol-research-staging-20261115/data
ST=$DATA/sol-usdc-share-capital-allocation-20261115
P=$ST/protocol-007a
cd "$P"
# 1. freeze check (007a files only)
shasum -a 256 -c protocol-007a.sha256
# 2. optional native replay of the synthetic checks (fixtures only; temporary work dir outside the study)
"$PY" -B -I test_p007a.py --protocol-dir "$P" --work "$(mktemp -d)/w" --out "$P/synthetic-tests-007a-native-root.json"
# 3. before BTC retrieval: must stop at DATA GATE (A4) without parsing any input value
"$PY" -B -I p007a.py --data-root "$DATA" --inputs "$P/protocol-007a-inputs.json" --out "$ST/run-007a-dryrun-root"
# 4. separate root-owned retrieval: exactly the 6 GETs in btc-request-manifest-007a.json, saved to
#    $ST/btc-coinbase-daily-007a/run-001/{receipts.ndjson,raw/00.body..raw/05.body} (same receipt fields as native-schema-probe-001)
# 5. real run into a fresh directory, then an independent fresh-process replay; the digests must be identical
"$PY" -B -I p007a.py --data-root "$DATA" --inputs "$P/protocol-007a-inputs.json" --out "$ST/run-007a-001"
"$PY" -B -I p007a.py --data-root "$DATA" --inputs "$P/protocol-007a-inputs.json" --out "$ST/run-007a-002"
for f in aligned_daily_table.csv decisions.csv trades.csv equity_daily.csv results.json; do shasum -a 256 "$ST"/run-007a-00{1,2}/$f; done
```
- **Run outputs.** A gate stop writes `results.json` and `run-info.json`; the aligned table is added if stage B ran.
- **Full outputs:**
  - `aligned_daily_table.csv`: every day J0 … Z with presence, settled, flat, break and validity flags, and no fill;
  - `decisions.csv`: every decision, with all candidate signals, UTC instants, labels, OLS row counts, ŷ and e;
  - `trades.csv`: primary, SOL-momentum and BTC-momentum trades, with the delayed variant;
  - `equity_daily.csv`;
  - `results.json`: gates, training thresholds, statistics, bootstrap, criteria, cash, input and output sha256, and a canonical digest;
  - `run-info.json`: environment and wall clock, excluded from the digests.

## What this can and cannot show
- **Can show:**
  - whether the provider-attributed share has large incremental predictive content for 7-day SOL returns over 2023-05 … 2026-11, beyond SOL/BTC momentum and drift;
  - whether its gross size and frequency could plausibly exceed retail route costs.
- **Cannot show:**
  - point-in-time availability or the historical provider vintage;
  - Circle issuance, buying or deployed capital;
  - executable fills, depth or latency;
  - state or account eligibility;
  - causality;
  - performance on untouched data.
