# Protocol 007a v1.1: Solana's share of provider-attributed USDC circulation capacity → SOL 7-day return (exploratory)

## Status
- **What v1.1 is.** A pre-outcome implementation and data-contract repair of 007a v1, following root's independent review of the v1 bundle.
- **The economic specification is unchanged:**
  - the measure;
  - 7-day share growth with a 2-day assumed lag;
  - the training-only nearest-rank 90th percentile;
  - positive direction;
  - a 7-day long/cash SOL hold;
  - the calendar and price conventions;
  - controls, finite cash and costs.
- **No sweep.** No sign, horizon, threshold or date sweep.
- **v1 is retained unchanged** in `protocol-007a/` (freeze `protocol-007a.frozen.json`, sha256 77e47fd6…).
- **Earlier results are untouched:**
  - original 007 stays a DATA GATE for the native point-in-time target (a measurement result, not an economic rejection);
  - 006/006a/006b and earlier negatives stand.
- **Nothing real has been computed.** No real supply, share, predictor, threshold, coefficient, return or PnL was computed, and zero data requests were made.
- **Root owns what comes next:** the BTC retrieval and the real execution, after review.
- **No validated edge exists.**

## Changes from v1 (all fixed before any GET or real-data computation)
1. **Coinbase boundary contract.**
   - The official candles page (read 2026-11-16) says a response may contain candles that precede the declared start. It states no ordering and no endpoint inclusivity.
   - The v1 manifest overstated inclusive endpoints and newest-first order as guarantees, and v1 rejected every out-of-window row.
   - v1.1 freezes the handling (see "Coinbase boundary contract" below). It keeps the exact six URLs and caps (`btc-request-manifest-007a-v1.1.json`).
   - Only the descriptive text of the manifest changed. The canonical sha256 of `requests` is f15a83a6…, identical to v1.
2. **The causal attempted schedule.**
   - In v1, a primary trade was taken only if both its primary and delayed future exit fixes existed. So E[T+8] availability could change a decision at T, and capital could be reallocated to a later signal.
   - v1.1 schedules trades from decision-time signals and fixed one-position timing only.
   - A scheduled trade with a missing price is **UNRESOLVED**. It is never skipped before entry, and its capital is never freed.
   - The delayed-entry stress uses the same schedule and cannot select it.
3. **Benchmark coverage.**
   - In v1, statistics silently dropped trades without an OLS forecast while C1 counted all trades.
   - v1.1 requires a defined, prior-matured forecast for every scheduled primary trade, or the incremental criteria are unresolved.
   - Insufficient history (< 300 matured rows) and singular fits are reported. The pivot test is relative: below 1e-10 × the largest entry.
   - The matured-label cutoff (rows j ≤ T−8) and the 8-day purge are unchanged.
4. **Wording corrections:**
   - The confirmation window "starting 2026-11-15" was **not** untouched at the 2026-11-16 00:58Z freeze. That claim is withdrawn, and confirmation is deferred (see below).
   - Non-overlapping trades are not proven independent events.
   - Momentum controls do not prove that reverse causality is absorbed.
   - A positive arithmetic mean does not guarantee compounded wealth growth.
   - The five-seed fixtures illustrate engineering and rough power. They do not calibrate a guaranteed detectable effect.
5. **Stricter input acceptance.**
   - The BTC retrieval must have STOPPED.json with reason COMPLETED, 6 reads, no_retry, bytes equal to the receipts' total, and elapsed ≤ 120 s.
   - Receipt times must be internally consistent. The same time checks apply to the provider receipts.
   - Root still implements and proves fsync, zero retries and redirects, monotonic spacing and terminal status in its native retrieval tool. p007a only checks the recorded evidence.

## Hypothesis (direction fixed before outcomes; unchanged)
- **Mechanism.** A rise in Solana's share of provider-attributed USDC circulation capacity marks dollar liquidity arriving on Solana. That liquidity is deployed into SOL over the following days, so a positive 7-day SOL return follows. The effect should hold beyond SOL and BTC momentum and market drift.
- **Rival explanations:**
  - issuer or treasury inventory;
  - bridge and CCTP rebalancing;
  - exchange custody moves;
  - provider methodology changes and backfills;
  - price-responsive issuance (reverse causality). Momentum controls address part of it; they do not prove it is absorbed;
  - common beta and denominator effects;
  - unrelated uses.
- **Capacity is not buying.** Circulation capacity is not customer buying or deployed capital.

## Prior exposure (audit; unchanged)
- **SOL prices are exposed.** The Coinbase SOL-USD hourly series was used as outcomes in protocols 001–006, so the evaluation window is not an untouched holdout.
- **Daily data were also seen.** Daily Coinbase SOL and BTC candles up to 2026-11-06 were used in `public_sol_directional`.
- **The provider share is new.** It was never computed; root's probe inspected schema only.
- **Several hypotheses have been screened.** This is one of several screened hypotheses on exposed SOL outcomes.

## Measure and provider contract (root-reviewed; unchanged)
- **Formula:** q[d] = Solana.`totalCirculating.peggedUSD` / all.`totalCirculating.peggedUSD`, on exactly matching provider day keys, for asset 2 (USDC) at server pin 3a9df0a….
  - The price-multiplied `totalCirculatingUSD` is not used.
- **Name.** Provider-attributed circulation capacity share. It is not Circle issuance, certified circulation, buying or deployed capital.
- **Host.** `stablecoins.llama.fi`, per official SDK pin 5afce71…. The free docs list `api.llama.fi`; that discrepancy is preserved.
- **Accounting.** Native minted plus incoming bridged, minus tracked unreleased and exports, summed across chains globally. Coverage and fallback assumptions remain.
- **Vintage.** The current API vintage from root's probe of 2026-11-16T00:13:43Z.
- **Unknown.** Backfill scope, historical constituents, per-row revision lineage and correspondence with deployed code.
- **Provider behaviour that limits interpretation:**
  - The newest row can be replaced within 25 h.
  - Trailing missing days can be extended with the last balance.
  - A flat run is therefore not proof of fresh observations.
  - Keys are day keys, not publication times.
- **The 2-day lag is an assumption.**

## Inputs (`protocol-007a-v1.1-inputs.json`; paths relative to `/Users/thomasou/sol-research-staging-20261115/data`)
- **Unchanged from v1** (same sha256 pins):
  - the provider bodies `raw/00.body` (021e11f8…) and `raw/01.body` (33251f60…);
  - the probe receipts (14772be1…);
  - the 6 contract evidence files;
  - the SOL hourly CSV (5e41eccf…, exact header).
- **BTC.**
  - Manifest: `protocol-007a-v1.1/btc-request-manifest-007a-v1.1.json`, with requests identical to v1.
  - Run directory: `…/btc-coinbase-daily-007a/run-001/`, containing receipts.ndjson, raw/00..05.body and STOPPED.json.
  - It is not retrieved yet, so p007a_v1_1.py stops with DATA GATE in stage A and parses no value.

## Coinbase boundary contract (frozen before any GET)
- **Bodies.** Every response body is kept whole and never rewritten.
- **Valid rows.** Each row must be [time, low, high, open, close, volume], with:
  - six numbers;
  - an integer time on a UTC day;
  - all values finite;
  - 0 < low ≤ open, close ≤ high;
  - volume ≥ 0.
- **Pre-start extras (documented behaviour).** Rows with time < `window_start_unix` are excluded from that request's included series before cross-request uniqueness and joins. For each request, `results.json` records:
  - their count, date range and sha256;
  - how many equal or differ from a row included by another request (report only).
- **Rows that stop the run (MEASUREMENT GATE),** never silently clipped:
  - rows with time > `window_end_unix`;
  - malformed rows;
  - two rows for one bucket in one body.
- **Absent requested buckets stay missing** (no fill); their count and days are recorded.
- **Order is normalised by time.** The raw order is recorded, not assumed.

## Calendar and instants (UTC; unchanged)
| Item | Rule / dates |
|---|---|
| Aligned table | J0 = 2022-05-12 … Z = 2026-11-14 |
| Decision instant | T 00:00:00; provider keys T−9 … T−2 assumed available |
| Feature fixes | SOL close of the candle T−1 23:00 and T−8 23:00; BTC daily closes of days T−1 and T−8 (observed by T 00:00) |
| Entry / exit / label maturity | E[T] at T 01:00 / E[T+7] at T+7 01:00 / label matures at T+7 01:00 |
| Delayed-entry stress | E[T+1] → E[T+8], for the same scheduled decisions |
| Training / purge / evaluation | 2022-05-21 … 2023-05-20 / 2023-05-21 … 2023-05-28 / 2023-05-29 … 2026-11-06 |
| Halves | 2023-05-29 … 2025-02-15 and 2025-02-16 … 2026-11-06 |

## Data rules (unchanged, plus BTC above)
- **Provider tail.** Keys ≥ (UTC day of the first provider send − 2 days), i.e. 2026-11-14 onward, are excluded.
- **Valid share day:** settled, finite, global > 0, and 0 < q ≤ 1.
- **Flat and break rules.** Flat days (equal to the previous day) and breaks (more than 1.5× either way) are flagged. A decision with a flat window endpoint or a break inside its window is invalid.
- **No filling.** No fill, interpolation or carry-forward, and no deletion or selection based on returns.

## Features, trigger and causal schedule
- **Features (unchanged):**
  - s(T) = q[T−2]/q[T−9] − 1;
  - m(T) = F[T−1]/F[T−8] − 1;
  - b(T) = B[T−1]/B[T−8] − 1;
  - VF(T) = provider-valid and both momenta defined.
- **Trigger (locked).** τ_s is the nearest-rank 90th percentile of s over the training VF days. Signal: VF(T) and s(T) ≥ τ_s.
- **Schedule (new).** Scanning evaluation decisions in order, a signal at T when no position is scheduled schedules a trade:
  - entry E[T], exit E[T+7];
  - the next allowed decision is T+7 (back-to-back trades pay both fees);
  - the schedule is fixed before any label is computed, and no future fix, label or delayed-entry availability enters it.
- **Resolution.**
  - A scheduled trade is **resolved** if E[T] and E[T+7] exist, and otherwise **unresolved** (missing entry or exit).
  - The delayed leg is resolved if E[T+1] and E[T+8] exist.
  - Unresolved trades stay in the schedule; their capital is never reallocated.
- **The same causal schedule** applies to the SOL-momentum and BTC-momentum rules.
- **Recorded denominators:**
  - signal days;
  - scheduled trades;
  - primary unresolved, delayed unresolved and forecast-undefined, each with lists.

## Baselines and benchmark
- **Drift.** Mean r over feature-valid evaluation days that have a label, if ≥ 99% of those days have one; otherwise unresolved. The counts are recorded.
- **Momentum rules.** SOL m ≥ τ_m and BTC b ≥ τ_b (training 90th percentiles). A rule's mean is resolved only if all of its scheduled trades are resolved.
- **Benchmark ŷ(T).** OLS of r on [1, m, b], refitted at every evaluation decision.
  - It uses only rows T′ ≤ T−8, whose labels matured before T; this is enforced at runtime.
  - At least 300 rows are required, and singular fits are rejected.
  - Excess: e = r − ŷ.
  - **Coverage gate:** C2, C5 and C7 are evaluated only if every scheduled primary trade is resolved and has a defined ŷ.

## Uncertainty (unchanged)
- **Bootstrap.** Month-cluster bootstrap by the decision day's calendar month: 43 months drawn per replicate, 10,000 replicates, mulberry32 seed 7007, with the same draws for e, net S1 and r.
- **Interval:** sorted[floor(q·(R−1) + 0.5)], q = 0.025 and 0.975.
- **Limitations:**
  - Dependence across months (persistent supply regimes) is not captured, so intervals may be too narrow.
  - e is conditional on the benchmark's forecasts.

## Costs and cash (unchanged; computed only for fully resolved schedules)
| Scenario | Cost per side | Basis (as read for protocol 006 on 2026-11-15; not re-read) |
|---|---|---|
| S0 | 0 | gross |
| S1 (criteria) | 10 bps | Binance.US Tier I taker 0.0190% plus about 8 bps for the book; eligibility unresolved |
| S2 Kraken Pro | taker tier set by the strategy's own trailing-30-day notional, plus 2.1 bps | $0+ 0.80%, $2.5K+ 0.60%, $10K+ 0.38%, $25K+ 0.35%, $50K+ 0.30%, $100K+ 0.25%, $250K+ 0.22%, $500K+ 0.20%, $1M+ 0.18% |
| S3 | 62 bps | Kraken $2.5K-tier taker plus 2 bps |

- **Cost sensitivity.** Grid of 0, 5, 10, 20, 40, 62 and 100 bps per side, plus the break-even cost per side.
- **Cash policy.** $1,000 and $10,000 total cash; all-in, long or cash only; no leverage, shorting or double allocation; idle cash earns 0.
- **Unresolved schedules.** A strategy whose schedule contains an unresolved leg gets **no** compounded cash result. Its capital path after that leg is unknown.
- **Reported:** final equity, drawdowns, exposure, round trips per year, notional and mean cost per side.
- **Not executable profit.** No maker fills, no universal fee floor, no execution-profit claim.

## Gates (all run before any statistical outcome)
| Stage | Gate | Rule | Failure → |
|---|---|---|---|
| A1 | contract evidence | 6 pinned files with matching sha256 | DATA GATE |
| A2 | provider | Receipts sha256 pinned. Per receipt: index, id, URL, 200, no redirect, eof, no error, parse success; bytes and sha256 match the pin. Times are internally consistent (below) | DATA GATE |
| A3 | SOL | sha256 pinned, exact header | DATA GATE |
| A4 | BTC | v1.1 manifest sha256 pinned; its requests' canonical sha256 equals the frozen six; limits equal the caps. Six receipts in order with the A2 checks; each body ≤ 400 KB, total ≤ 2 MB; times internally consistent (below); **STOPPED.json required** | DATA GATE |
| B1 | parse | Provider and SOL rules as in v1. BTC rows follow the boundary contract above | MEASUREMENT GATE |
| B2–B7 | values and coverage | as in v1: finite, ≥ 0, global > 0, share ≤ 1; joins ≥ 98%; flat ≤ 2%; breaks ≤ 2%; SOL fixes ≥ 99%; BTC closes ≥ 99% | MEASUREMENT GATE |
| C | feature coverage | ≥ 300 training VF days; ≥ 90% of evaluation days VF | MEASUREMENT GATE |

**Time consistency (A2, A4):**
- send ≤ receive;
- each request starts after the previous response was received (monotonic clock);
- `gap_start_s` equals the monotonic send difference (within 1e-6 s), is ≥ 1.1 s, and agrees with the wall-clock gap within 1 s;
- first send to last receive ≤ 120 s.

## Decision criteria (tri-state: pass, fail, or unresolved)
| Criterion | Rule | Resolved only if |
|---|---|---|
| C1 minimum events | ≥ 30 scheduled primary trades from ≥ 12 entry months. These are non-overlapping trades, **not proven independent** | always |
| C2 incremental | mean e > 0 and bootstrap 2.5% bound > 0 | every scheduled primary trade resolved and ŷ defined |
| C3 economic | mean net at S1 > 0 and bootstrap 2.5% bound > 0 | every primary trade resolved |
| C4 beats drift and naive rules | mean r > max(0, drift, the SOL- and BTC-momentum rules that traded) | primary, drift and both rules resolved |
| C5 stable | each half has ≥ 5 trades and mean e > 0 | as C2 |
| C6 delayed entry | mean net at S1 of the delayed legs > 0 | every delayed leg resolved |
| C7 not outlier-driven | mean e without the 3 largest e > 0 | as C2 |

- **INCOMPLETE (minimum event count not met)** if C1 fails.
- Otherwise **NOT SUPPORTED** if any resolved criterion fails (an unresolved item cannot rescue it).
- Otherwise **INCOMPLETE (unresolved: …)** if any criterion is unresolved.
- Otherwise **PROVISIONALLY SUPPORTED (EXPLORATORY; not alpha)**.
- **INCOMPLETE risk.** The SOL capture has 43,427 rows over the 43,442 hours from 2021-12-01T00:00Z to 2026-11-15T01:00Z, so 15 hours are absent; only timestamps were read. If an absent hour is a 00:00 trade fix that a scheduled leg uses, the run ends INCOMPLETE rather than silently skipping.
  - In the fixtures (12 random missing hours each), 6 of 25 runs had an unresolved leg.
  - They came from only 3 of the 10 seeds' missing-hour sets: s301 at four effect sizes, s302 at κ = 2.0, and s315.

## Qualification (carried inside `results.json`)
- **Not a point-in-time measure.** The measure is a provider-defined, current-vintage reconstruction with an assumed lag.
- **Outcomes are exposed.** The SOL outcomes are exposed, and this is one of several screened hypotheses.
- **A positive result is provisional.** It would need two further steps:
  - a separately frozen, genuinely unused later window with decision-time evidence;
  - executable checks on fees, fills, size, latency and adverse selection.
- **Limits of the controls.** Non-overlapping trades are not proven independent. Momentum controls do not prove reverse causality is absorbed. A positive arithmetic mean does not guarantee compounded wealth growth (see the cash results).

## Confirmation (deferred; nothing pre-claimed as untouched)
- **What v1 claimed.** v1 named decisions from 2026-11-15 as an untouched confirmation window. At the v1 freeze (2026-11-16T00:58Z), the data those decisions use already existed:
  - the provider keys through 2026-11-15;
  - the SOL candles through 2026-11-15 01:00.
- **That claim is withdrawn.**
- **What confirmation needs.** A separately frozen job on a genuinely unused later window, with decision-time evidence.
- **A later revised-history fetch is not point-in-time confirmation.** A forward collector would be root's decision and is not authorized here.

## Fixture evidence (`synthetic-tests-007a-v1.1-*.json`; engineering illustration only)
- **Runtimes actually used by the author:**
  - Anthropic cloud workspace, Linux x86_64, CPython 3.13.18;
  - the Linux VM behind the Mac bridge shell, CPython 3.10.12.
- **Not run by the author:** neither is root's native macOS Python 3.13.5.
- **Checks:** 31, all passing.
  - The 25-case fixed-seed size/power grid; fresh-process rerun; frozen calendar.
  - Decision-time causality: perturbing data from 2025-03-01 changes no earlier decision row.
  - Pre-start extras and unordered bodies leave every output table byte-identical.
  - Future-side, duplicate, malformed and off-day rows stop the run; absent buckets stay missing.
  - A missing STOPPED.json, a failure status, a short gap or overlapping requests stop the run; the seven v1 gates still hold.
  - Deleting a future primary exit and a delayed exit leaves the attempted schedule and every decision-time column identical. The trades become unresolved, the claim stops, and the v1 rule would have rescheduled.
  - A singular benchmark (BTC closes equal to the SOL feature closes) and insufficient history leave C2, C5 and C7 unresolved.
  - Tri-state criteria logic.
  - Independent cash, bootstrap and NumPy OLS replays.
- **Size/power grid (5 fixed seeds per level):**

  | Synthetic world | Supported | Incomplete | Not supported |
  |---|---|---|---|
  | null | 0 | 2 | 3 |
  | κ = 0.3 | 1 | 2 | 2 |
  | κ = 1.0 | 2 | 2 | 1 |
  | κ = 2.0 | 2 | 3 | 0 |
  | momentum only | 0 | 2 | 3; C2 failed wherever it was resolved |

  Every fully resolved κ = 2.0 run that met C1 was supported. One κ = 2.0 run (s302) is INCOMPLETE only because a SOL-momentum baseline entry fix is missing; v1 had silently skipped that trade.
- **Scope.** The grid illustrates engineering and rough power with SOL-like fixture noise. It does not calibrate a guaranteed detectable economic effect.

## Exact native commands (root; existing Python, no installs)
```sh
PY=/Users/thomasou/Github/RSCH/quant-platform/.venv/bin/python
DATA=/Users/thomasou/sol-research-staging-20261115/data
ST=$DATA/sol-usdc-share-capital-allocation-20261115
P=$ST/protocol-007a-v1.1
cd "$P"
# 1. freeze check (v1.1 files only)
shasum -a 256 -c protocol-007a-v1.1.sha256
# 2. native replay of the fixture suite (temporary work dir outside the study)
"$PY" -B -I test_p007a_v1_1.py --protocol-dir "$P" --work "$(mktemp -d)/w" --out "$P/synthetic-tests-007a-v1.1-native-root.json"
# 3. before BTC retrieval: must stop at DATA GATE (A4) without parsing any input value
"$PY" -B -I p007a_v1_1.py --data-root "$DATA" --inputs "$P/protocol-007a-v1.1-inputs.json" --out "$ST/run-007a-v1.1-dryrun-root"
# 4. separate root-owned retrieval: exactly the 6 GETs in btc-request-manifest-007a-v1.1.json (identical to v1), saved to
#    $ST/btc-coinbase-daily-007a/run-001/{receipts.ndjson,raw/00.body..raw/05.body,STOPPED.json}
# 5. real run into a fresh directory, then an independent fresh-process replay; the digests must be identical
"$PY" -B -I p007a_v1_1.py --data-root "$DATA" --inputs "$P/protocol-007a-v1.1-inputs.json" --out "$ST/run-007a-v1.1-001"
"$PY" -B -I p007a_v1_1.py --data-root "$DATA" --inputs "$P/protocol-007a-v1.1-inputs.json" --out "$ST/run-007a-v1.1-002"
for f in aligned_daily_table.csv decisions.csv trades.csv equity_daily.csv results.json; do shasum -a 256 "$ST"/run-007a-v1.1-00{1,2}/$f; done
```

## Outputs
- **`aligned_daily_table.csv`:** every day J0 … Z with presence, settled, flat, break and validity flags, and no fill.
- **`decisions.csv`:** every decision with:
  - signals and schedules for all three rules;
  - UTC instants;
  - labels;
  - OLS row counts, ŷ status and ŷ;
  - e.
- **`trades.csv`:** every scheduled trade, with primary and delayed resolution status.
- **`equity_daily.csv`:** resolved strategies only.
- **`results.json`:**
  - gates;
  - the BTC boundary report;
  - training thresholds;
  - statistics with attrition and denominators;
  - resolution flags;
  - tri-state criteria;
  - cash;
  - input and output sha256 and a canonical digest.
- **`run-info.json`:** environment and wall clock, excluded from the digests.

## What this can and cannot show
- **Can show:**
  - whether the provider-attributed share has large incremental predictive content for 7-day SOL returns over 2023-05 … 2026-11, beyond SOL/BTC momentum and drift;
  - whether its gross size and frequency could plausibly exceed retail costs.
- **Cannot show:**
  - point-in-time availability or the historical vintage;
  - issuance, buying or deployed capital;
  - executable fills, depth or latency;
  - eligibility;
  - causality;
  - independence of events;
  - performance on unused data.
