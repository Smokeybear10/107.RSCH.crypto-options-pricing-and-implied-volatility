# Protocol 008: SOL-treasury capital raises → mandate-driven SOL buying (exploratory)

## Status
- **Frozen before any real-data computation.** No filing was retrieved, no real feature, threshold, coefficient, return or PnL was computed, and no market-data request was made.
- **Root owns the next steps:** the EDGAR retrieval (≤ 20 GETs, manifest below) and the real run, after independent review.
- **Prior results stand.** 007a v1.1 stays NOT SUPPORTED, and all earlier studies and failures are preserved unchanged.
- **Not a recycled rule.** 008 is not a retune, sign flip or relabel of 007a or of the epoch, funding, OI, positioning, premium, LST, RAY or USDC-share studies.
- **Acceptable outcomes:** DATA GATE, MEASUREMENT GATE, INCOMPLETE or NOT SUPPORTED. Novelty is a hypothesis.

## Mechanism (fixed before outcomes)
- **The flow.** A US-listed company that has adopted a SOL treasury strategy closes an equity raise and then spends the proceeds on SOL.
  - The purchases are mandate-driven and price-insensitive (non-informational about SOL).
  - They are spread over the days after the raise.
- **Who pays.** The treasury company and its new shareholders pay the market impact of that buying. Sellers into the accumulation, and anyone holding SOL ahead of it, receive it.
- **Decision-time observable.** The 8-K that reports an unregistered sale of equity securities (**Item 3.02**) and mentions a Solana/SOL treasury.
  - Its EDGAR filing date is an official, immutable public timestamp: the strongest publication-timing evidence of any lead considered.
- **Why small capital might keep capacity:**
  - deployment takes days, so there is no latency race;
  - the signal sits in regulatory filings rather than crypto-native feeds;
  - $1k–$10k orders take no meaningful liquidity.

  Professionals can read the same filings, so any edge is a hypothesis to test.
- **Rival explanations (tested or disclosed):**
  - **News attention, not capital:** tested by placebo 8-Ks from the same issuers (C5).
  - **Raises follow SOL rallies (reverse causality):** addressed by the prior-matured momentum benchmark (C2). This does not prove it is absorbed.
  - **Common crypto beta:** BTC momentum is in the benchmark.
  - **Proceeds that never reach the market:** locked or OTC SOL, or in-kind contributions. Disclosed; the test would simply fail.
  - **Hedged PIPE investors shorting SOL:** disclosed.
  - **An earlier press release** may already have moved the price before the 8-K: disclosed; the entry is conservative.
  - **One dominant issuer:** tested by C9.

## Lead selection (exactly three primary-source/metadata checks; `source-contract-008.json`)
1. **EDGAR full-text search schema,** from a probe of unrelated 2001 filings:
   - per-document hits with `form`, `file_date`, `adsh`, `ciks`, `display_names`, `items`, `file_type`;
   - `hits.total` with an exact relation;
   - page size 100.
2. **SEC fair-access policy:**
   - at most 10 requests/s;
   - a declared User-Agent;
   - EDGAR hours 6:00 a.m.–10:00 p.m. ET;
   - submissions after 5:30 p.m. ET may be dated and disseminated on the next business day.
3. **EDGAR full-text search FAQ:**
   - exact phrases and capitalised OR;
   - case-insensitive;
   - all attachments are searched, for filings since 2001;
   - results ranked by relevance.

## Prior exposure and multiple screening
- **SOL prices are exposed.** The Coinbase SOL-USD hourly capture (2021-12-01 … 2026-11-15) was used in protocols 001–007a, so the 2025–2026 evaluation window is **not untouched**.
- **BTC was seen too.** The Coinbase BTC-USD daily capture is root's accepted 007a v1.1 retrieval, reused read-only with no new request.
- **The analyst may know broad narratives** (the 2025 treasury-company boom, SOL's path). C4 and C5 compare against drift and against same-issuer placebo filings.
- **One of several screened hypotheses.** Any positive result is provisional.

## Inputs (`protocol-008-inputs.json`; paths relative to `/Users/thomasou/sol-research-staging-20261115/data`)
| Input | Status | Pin / requirement |
|---|---|---|
| SOL hourly CSV | local, exposed | sha256 5e41eccf…, exact header |
| BTC daily (6 bodies, receipts, STOPPED) | local (root's 007a v1.1 capture) | each file pinned; manifest 20cf69a6…; canonical requests f15a83a6…; receipt checks |
| Root BTC acceptance, 007a v1.1 freeze and verdict | local evidence | sha256 pinned |
| EDGAR full-text-search pages | **not yet retrieved** | `edgar-request-manifest-008.json`. `edgar-efts-008/run-001/` must hold receipts.ndjson (a prefix of the 20 requests), raw/NN.body, and STOPPED.json COMPLETED |

**Proposed EDGAR retrieval (root-owned):**
- **Requests.** GET `https://efts.sec.gov/LATEST/search-index` with q=`"Solana treasury" OR "SOL treasury"`, dateRange custom 2025-01-01 … 2026-10-29, forms=8-K, from = 0, 100, … 1900.
- **Stop rule.** Stop after a page with fewer than 100 hits, or once 100 × pages ≥ the total.
- **Caps:**
  - ≤ 20 GETs, ≤ 5 MB in total, ≤ 600 KB per body;
  - ≤ 120 s, with ≥ 1.1 s between starts;
  - zero retries or redirects.
- **Access.** No account or key; a declared SEC User-Agent (root's existing one).
- **Over budget.** More than 2,000 matching documents → DATA GATE.

## Events (frozen rule)
- **Unit.** Every hit is one document. Documents are grouped by `adsh` into filings.
- **Kept:** form exactly `8-K` (8-K/A and other forms are excluded and counted), with file date 2025-01-01 … 2026-10-29.
- **Consistency.** All documents of a filing must agree on file date, filer CIKs and items; otherwise MEASUREMENT GATE.
- **Primary event:** items include `3.02` (regex `^(item\s*)?3\.02$`, case-insensitive). **Placebo:** any other kept filing.
- **Decision instant:** T = file date D + 1 day, 00:00 UTC. That is ≥ 1.5 h after the latest acceptance that can carry filing date D (17:30 ET), across daylight-saving changes.
- **Issuer:** the filing's CIK set.

## Calendar and instants (UTC)
| Item | Rule / dates |
|---|---|
| Aligned table | 2022-05-01 … 2026-11-14 (first BTC bucket … last full UTC day of the SOL and BTC captures) |
| Benchmark history | feature decisions from 2022-05-09 |
| Evaluation decisions | 2025-01-02 … 2026-10-30 (file dates 2025-01-01 … 2026-10-29) |
| Features | SOL m = F[T−1]/F[T−8] − 1 (close of the 23:00 candle); BTC b = B[T−1]/B[T−8] − 1 (daily close); both observed by T 00:00 |
| Entry / exit / label | E[T] = close of the SOL candle T 00:00 (observed T 01:00) → E[T+14] (T+14 01:00); 14-day hold; the label matures at exit |
| Delayed-entry stress | E[T+1] → E[T+15], for the same scheduled decisions |

- **Why 14 days.** It is fixed before outcomes: closings typically follow announcement within days, and deployment within one to two weeks.
- **No other horizon is tested.**

## Schedule, outcomes, resolution (007a v1.1 engine)
- **Signals.**
  - Primary: the decision day has a primary filing and both momenta are defined.
  - Placebo: a placebo filing and no primary filing on that day.
- **Schedule.** When flat and signalled at T, a trade is scheduled and the next decision is T+14.
  - No future fix, label or delayed availability is consulted.
  - Primary and placebo run as separate one-position schedules.
- **Outcome:** r = E[T+14]/E[T] − 1.
- **Net return** at per-side cost c: (1−c)²(1+r) − 1.
- **Resolution.** A scheduled trade with a missing fix is **UNRESOLVED**. It is never skipped or reallocated, and it stops every claim that needs it.

## Baselines and benchmark
- **Drift:** mean r over labelled, feature-valid evaluation days, if ≥ 99% of those days are labelled.
- **Placebo filings:** the same universe's non-3.02 SOL-treasury 8-Ks, scheduled identically. They need ≥ 10 scheduled trades, all resolved.
- **Momentum benchmark.** Expanding OLS of r on [1, m, b], refitted at every evaluation decision.
  - It uses rows j ≤ T−15 only (labels matured before T; enforced at runtime).
  - At least 300 rows are required, and singular fits are rejected (relative pivot 1e-10).
  - Excess: e = r − ŷ.
  - Every scheduled primary trade needs a defined ŷ, or the excess criteria are unresolved.

## Uncertainty
- **Bootstrap.** Month-cluster bootstrap by the decision day's month, over the 22 months 2025-01 … 2026-10: 10,000 replicates, mulberry32 seed 8008, with the same draws for every statistic.
- **Placebo difference.** The primary-minus-placebo difference is bootstrapped on the same draws.
- **Interval:** sorted[floor(q·(R−1) + 0.5)], q = 0.025 and 0.975.
- **Not captured:** dependence across months and issuers. Scheduled trades are **not proven independent**.

## Costs and cash (route-specific; no maker fills, universal fee floor or execution-profit claim)
- **Cost scenarios:**
  - S0: 0.
  - S1 (criteria): 10 bps per side. Binance.US Tier I taker plus about 8 bps for the book; eligibility unresolved.
  - S2: Kraken Pro taker tier set by the strategy's own trailing-30-day notional, plus 2.1 bps book.
  - S3: 62 bps.

  These are as read for protocol 006 on 2026-11-15 and not re-read.
- **Cost sensitivity.** A grid of 0, 5, 10, 20, 40, 62 and 100 bps, plus the break-even cost per side.
- **Latency and adverse selection.** Entry is at least 1.5 h after the latest acceptance that can carry the filing date, and usually much later. Fills are fixed last-trade closes, never the best price inside a candle, and the +24 h stress is reported.
- **Cash policy.**
  - $1,000 and $10,000 total cash; all-in, long or cash only;
  - no leverage, shorting or double allocation; idle cash earns 0;
  - no compounded cash result for any schedule containing an unresolved leg.

## Gates (all run before any statistical outcome)
| Gate | Rule | Failure → |
|---|---|---|
| A1 | evidence files pinned | DATA GATE |
| A2 | EDGAR: manifest sha256 and canonical requests (93175148…) and caps; 1–20 receipts forming a prefix of the manifest; per-receipt status 200, no redirect, eof, parse success, bytes and sha256; times internally consistent; STOPPED.json COMPLETED with matching reads and bytes, no_retry, ≤ 120 s | DATA GATE |
| A3 | SOL CSV pin and header | DATA GATE |
| A4 | BTC: manifest and requests pinned; 6 receipts; every file's sha256 equals its pin; time checks; STOPPED | DATA GATE |
| B0 | EDGAR enumeration complete: one exact total on every page; full pages; unique document ids equal the total; pages = ceil(total/100) | DATA GATE |
| B1 | EDGAR hits well-formed and filings internally consistent; SOL rows well-formed; BTC Coinbase boundary contract (007a v1.1) | MEASUREMENT GATE |
| B6 / B7 | SOL fixes ≥ 99%; BTC closes ≥ 99% of table days | MEASUREMENT GATE |
| C | ≥ 90% of evaluation days feature-valid | MEASUREMENT GATE |

## Decision criteria (tri-state: pass, fail, or unresolved)
| Criterion | Rule |
|---|---|
| C1 minimum events | ≥ 15 scheduled primary trades, ≥ 5 issuers, ≥ 6 entry months (non-overlapping, not proven independent) |
| C2 incremental | mean e > 0 and bootstrap 2.5% bound > 0 |
| C3 economic | mean net at S1 > 0 and bootstrap 2.5% bound > 0 |
| C4 beats drift | mean r > max(0, drift) |
| C5 beats placebo filings | mean r(primary) − mean r(placebo) > 0 and bootstrap 2.5% bound > 0 (needs ≥ 10 resolved placebo trades) |
| C6 stable | chronological halves of the scheduled trades each have ≥ 5 trades and mean e > 0 |
| C7 delayed entry | mean net at S1 of the delayed legs > 0 |
| C8 not outlier-driven | mean e without the 3 largest e > 0 |
| C9 not one issuer | without the issuer with the largest Σe: ≥ 5 trades, mean e > 0 and bootstrap 2.5% bound > 0 |

- **INCOMPLETE (minimum event count not met)** if C1 fails.
- Otherwise **NOT SUPPORTED** if any resolved criterion fails.
- Otherwise **INCOMPLETE (unresolved: …)** if any criterion is unresolved.
- Otherwise **PROVISIONALLY SUPPORTED (EXPLORATORY; not alpha)**.
- **Further steps for a positive result:**
  - a separately frozen, genuinely unused later window with decision-time evidence (filings after 2026-10-29, prices after 2026-11-15);
  - executable checks on fees, fills, size, latency and adverse selection.

## Fixture evidence (`synthetic-tests-008-001.json`; engineering illustration only)
- **Runtime.** Anthropic cloud workspace, Linux x86_64 (glibc 2.39), CPython 3.13.18; NumPy 2.5.3 only for the OLS cross-check. 22/22 checks pass in about 27 s.
- **Not run by the author:** root's native macOS Python 3.13.5.
- **Fixture design.** Four fixed seeds per world. Each fixture has 8 synthetic issuers, 26 clustered raise filings (+40% follow-ons) and 70 placebo 8-Ks, giving 13–21 scheduled trades. Seeds and the two planted strengths were fixed in one calibration pass on these fixtures.
- **Results:**

  | World | Supported | Incomplete | Not supported |
  |---|---|---|---|
  | null | 0 | 0 | 4 |
  | raise flow +0.4%/day for 14 days | 0 | 0 | 4 |
  | raise flow +1.0%/day for 14 days | 4 | 0 | 0 |
  | attention only (any SOL-treasury 8-K) | 0 | 0 | 4 (C5 fails) |
  | single issuer | 0 | 0 | 4 |
  | reverse causality (raises after rallies, momentum) | 0 | 1 | 3 (C2 fails) |

- **What this means for power.** Only effects of roughly +10–15% per 14-day trade pass every criterion with this sample size. A NOT SUPPORTED result rejects large effects only.
- **Other checks:**
  - event mapping and exclusions (8-K/A, out-of-window);
  - timing margin ≥ 1.5 h over all dates;
  - causality: later prices and filings perturbed from 2025-12-01 change no earlier decision row;
  - deleting a future exit fix leaves the schedule identical, and the trade becomes unresolved;
  - 9 EDGAR enumeration/receipt gates and a BTC pin gate stop correctly;
  - fresh-process identity;
  - independent cash, bootstrap and NumPy OLS replays.

## Exact native commands (root; existing Python, no installs)
```sh
PY=/Users/thomasou/Github/RSCH/quant-platform/.venv/bin/python
DATA=/Users/thomasou/sol-research-staging-20261115/data
ST=$DATA/sol-treasury-raise-flow-20261115
cd "$ST"
shasum -a 256 -c protocol-008.sha256
"$PY" -B -I test_p008.py --protocol-dir "$ST" --work "$(mktemp -d)/w" --out "$ST/synthetic-tests-008-native-root.json"
# before retrieval: must stop at DATA GATE (A2) without parsing any input value
"$PY" -B -I p008.py --data-root "$DATA" --inputs "$ST/protocol-008-inputs.json" --out "$ST/run-008-dryrun-root"
# separate root-owned retrieval: <= 20 GETs exactly as edgar-request-manifest-008.json, saved to
#   $ST/edgar-efts-008/run-001/{receipts.ndjson,raw/NN.body,STOPPED.json} with a declared SEC User-Agent
"$PY" -B -I p008.py --data-root "$DATA" --inputs "$ST/protocol-008-inputs.json" --out "$ST/run-008-001"
"$PY" -B -I p008.py --data-root "$DATA" --inputs "$ST/protocol-008-inputs.json" --out "$ST/run-008-002"
for f in events.csv aligned_daily_table.csv decisions.csv trades.csv equity_daily.csv results.json; do shasum -a 256 "$ST"/run-008-00{1,2}/$f; done
```
- **Outputs:**
  - `events.csv`: every kept filing, with class, issuer, items and decision day;
  - `aligned_daily_table.csv`: prices and the filings deciding each day;
  - `decisions.csv`: features, signals, schedules, labels, ŷ status and e;
  - `trades.csv`: every scheduled primary and placebo trade, with resolution status;
  - `equity_daily.csv`;
  - `results.json`: gates, EDGAR counts and item tokens, statistics with attrition, tri-state criteria, cash, sha256 values and a canonical digest;
  - `run-info.json`: excluded from the digests.

## What this can and cannot show
- **Can show:** whether SOL-treasury raise filings carry large incremental 14-day SOL returns over 2025–2026, beyond momentum, drift and same-issuer non-raise filings, and whether that could plausibly survive retail costs.
- **Cannot show:**
  - actual purchases, their size or venue;
  - press-release timing;
  - executable fills or depth;
  - eligibility;
  - causality;
  - independence;
  - performance on unused data.
