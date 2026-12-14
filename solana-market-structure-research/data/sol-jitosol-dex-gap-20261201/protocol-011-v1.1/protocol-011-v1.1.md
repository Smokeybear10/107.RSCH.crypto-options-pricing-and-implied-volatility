# Protocol 011 v1.1: JitoSOL DEX price against its stake-pool value

Pre-registration, frozen 2026-12-02T18:10:13Z. No JitoSOL DEX candle inside the study window was requested or seen by anyone on this project before the freeze. The pool probe 011-P2 requested only candles before and after the window, and the fee probe 011-P3 requested no candle at all. Both are frozen in this folder with their records. The frozen list `protocol-011-v1.1.sha256` names every file. Nothing here may change after the freeze; a repair is a new version in a new folder.

## 1. Question
Is there a tradable edge, for a US account of $1k–$10k and without a speed race, in the gap between JitoSOL's DEX price and its exact stake-pool value? There are two legs:
- **Leg D (discount).** The account holds SOL. When JitoSOL can be bought on a DEX below the value Jito's stake pool will pay for it, the account buys and redeems through Jito's direct unstake. The fee is 0.1%, and SOL returns after up to one epoch.
- **Leg P (premium).** The account holds JitoSOL. When JitoSOL can be sold above the value at which Jito mints it, the account sells and deposits the SOL into Jito's pool, ending with more JitoSOL.

**Why it could exist without a speed race.** Closing a discount through the pool locks capital for days, so arbitrage capacity is limited and a gap could last hours. A premium should close fast, because minting is instant, so P is expected to fail. It is tested because testing it costs nothing.

**Who would pay.** Impatient sellers (D) and impatient buyers (P), paying for immediacy.

## 2. Prior exposure (stated before the freeze)
- **Kobe ratio series.** Protocol 009 read it up to 2026-11-02. It is fair value only, not a market price. For v1.1 the limits on its rise (§7) were set from its history before the window only: `kobe_rise_011.py` and its output `kobe-rise-011.json`, both in this folder.
- **JitoSOL market data:**
  - Protocol 005's probe (2026-11-15 04:40Z) saw one GeckoTerminal trades response covering about 7.3 h before it, plus one Jupiter quote pair.
  - The 005b and lst-recorder-v2 runs recorded JitoSOL quotes on 2026-11-15.
  - None of these computed a discount. The window therefore ends at 2026-11-14T00:00Z.
- **Probe 011-P1** was written but never run. It is superseded, because it would have requested a few candles inside the window.
- **Probe 011-P2** (`probe_jitosol_pools_011_p2.py` and its record `probe-011-P2-001.json`, both in this folder) kept:
  - pool identifiers, names and fee tiers;
  - creation times and today's liquidity;
  - candle counts and times before and after the window, with one orientation flag.

  Its pool-list answer also held the prices and 24 h changes of that moment (2026-12-02, after the window). They were received and not kept.

  Its results: pool1_before_window: HTTP 200, 3 candles, first 2026-06-14T21:00:00Z, last 2026-06-14T23:00:00Z; pool1_after_window: HTTP 200, 3 candles, first 2026-11-14T00:00:00Z, last 2026-11-14T02:00:00Z; pool1_older_than_6_months: HTTP 401, None candles. P2 selected 1 pool of the 2 needed (`2uoKbPEidR7KAMYtY4x7xdkHXWqYib5k4CutJauSL3Mc`). P2 record sha256 `cfd6f2aca239274992d5ec05e42663471156737a1c48386cd42846cb9808f996`.
- **Probe 011-P3** (`probe_jitosol_fees_011_p3.py` and its record `probe-011-P3-001.json`, both in this folder) read the fee of each candidate pool from the chain. It asked for byte ranges that hold only the account type, the mints and the fee settings, so no price, tick, liquidity, reserve or volume was received.

  Its results: 8 reads, all HTTP 200; decision SELECTED; fees orca-whirlpool 0.01%, meteora-damm-v1 0.01%, raydium-clmm 0.01%. P3 record sha256 `57bb9bd15ede63817d62a81f4302d742d28126c68e96cdbf874de94f04f1daf3`.
- **Pre-data revision of the pool rule.**
  - P2's rule took the fee from the pool name, and GeckoTerminal writes none for Orca and Meteora pools. One pool qualified, and two are needed.
  - The operator then chose to read the fee from the chain. Only the source of the fee changed. The 0.05% limit, the $1M floor, the creation date, the tokens, the order and the maximum of 3 pools are P2's.
  - The revision was made after P2's pool list was seen (names, creation times, reserves) and before any price inside the window.
- **This design was chosen without seeing any outcome.** θ, costs, lock, cooldown, hurdle, the pool rule and the gates come from documentation, earlier studies and the pre-freeze review below.

## 3. Data (public, keyless; no account)
- **Fair value:**
  - Request: `POST https://kobe.mainnet.jito.network/api/v1/jitosol_sol_ratio`, body `{"range_filter":{"start":ISO,"end":ISO}}`.
  - It is sent for 13 contiguous windows of up to 15 days, from 2026-06-08T00:00Z to 2026-12-11T00:00Z. A window that reaches past the capture returns what exists by then, which may be nothing (Kobe's published source code).
  - The answer is `{"ratios":[{"data":ratio,"date":ISO}…]}`, one snapshot a day near 23:00Z. The ratio rises at epoch boundaries, about every 2 days.
  - By Kobe's source code, the ratio is the stake pool's `total_lamports / pool_token_supply` at the snapshot.
- **Chain check of the fair value** (one request, after the Kobe requests):
  - Request: JSON-RPC `getAccountInfo` of Jito's stake pool `Jito4APyf642JPZPx3hGc6WWJ8zPKtRbRs4P815Awbb`, sent to `https://api.mainnet-beta.solana.com` (finalized, base64).
  - The rate is `total_lamports / pool_token_supply`, the two 8-byte integers at offsets 258 and 266 of the SPL stake-pool account. The account holds no DEX price.
- **DEX prices:**
  - Request: GeckoTerminal `GET https://api.geckoterminal.com/api/v2/networks/solana/pools/{pool}/ohlcv/hour?aggregate=1&before_timestamp=T&limit=1000&currency=token&token=J1toso1uCk3RLmjorhTtrVwY9HJ7X8V9yYac6Y7kGCPn`.
  - The answer holds hourly candles `[t, open, high, low, close, volume]`, close in SOL per JitoSOL. Hours without trades are omitted.
  - Four pages per pool end at T1−1 s, T1−1 s−1000 h, T1−1 s−2000 h and T0+1000 h−1 s. Each covers at least 1000 hours back from its end, so together they cover the window. Overlaps are merged, and duplicates must agree on the close.
- **Pools and fees.** Frozen in `protocol-011-v1.1-inputs.json`: `Hp53XEtt4S8SvPCXarsLSdGfZBuUr5mMmZmX2DRNXQKp`, `ERgpKaq59Nnfm9YRVAAhnq16cZhHxGcDoDWCzXbhiaNw`, `2uoKbPEidR7KAMYtY4x7xdkHXWqYib5k4CutJauSL3Mc` (JitoSOL / SOL, orca-whirlpool, created 2023-07-05T14:33:05Z, reserve $4019692 on 2026-12-02; JitoSOL / SOL, meteora-damm-v1, created 2024-03-20T03:23:17Z, reserve $1820104 on 2026-12-02; JitoSOL / SOL 0.01%, raydium-clmm, created 2024-02-08T02:04:35Z, reserve $1182269 on 2026-12-02); fees [0.0001, 0.0001, 0.0001]
  - These are probe 011-P3's `selected_pools`: up to 3 pools, in the order in which `GET /networks/solana/tokens/<JitoSOL>/pools?page=1` returned them to probe 011-P2, that meet all of these:
    - the tokens are {JitoSOL, wSOL};
    - created on or before 2026-06-01;
    - a fee of at most 0.05%, read from the chain by probe 011-P3 (for a fee that can vary: its maximum, or the pool is ineligible);
    - `reserve_in_usd` at least $1M on 2026-12-02 (probe 011-P2).
  - Fees are frozen as fractions (0.01% = 0.0001). At least two pools are required.
- **Window.** T0 = 2026-06-15T00:00Z to T1 = 2026-11-14T00:00Z, end exclusive: 3648 hours, 152 days. The halves split at 2026-08-30T00:00Z.
- **Capture:**
  - 26 requests (13 Kobe, 1 RPC, 12 GeckoTerminal), in the order of `capture-plan-011.json`, which must equal `p011.make_plan(pools)`.
  - Spacing: 2 s between Kobe requests and 15 s between GeckoTerminal requests.
  - Retries: up to 3 per request after a 429, a 5xx, a network error, a body shorter than its Content-Length or an RPC error answer, with 30 in total. Retry-After is honoured, from 20 to 90 s.
  - No redirects are followed.
  - It runs once, attended, on the operator's Mac.
  - **It must start before 2026-12-10T23:00Z and finish before 2026-12-11T00:00Z**, so the window start stays inside the free six months. The capture tool refuses a later start, and gate A rejects a later receipt or record.
- **Terms.** The GeckoTerminal data are used for non-commercial research with attribution. Raw responses (`capture-011-v1.1/raw/`) stay on the operator's Mac. They must be excluded from any repository push or export, including the existing public research repository.

## 4. Definitions
- **Hour t.** A candle start in [T0, T1). The candle closes at t + 1 h.
- **Used pools.** A frozen pool is used only if it has a candle (volume > 0) in at least 50% of window hours.
- **Executable price per leg.** Each used pool's close is moved to the trader's side by twice its fee, because the last trade may have been on the other side.
  - D buys at close·(1 + 2f).
  - P sells at close·(1 − 2f).
  - For hour t, with three used pools trading: the median. With two: the less favourable, max for D and min for P.
  - With one or none, the hour has no price: no signal and no entry. A pool trading alone never sets a price.
  - These are m_D(t) and m_P(t).
- **Fair value:**
  - r_lo(T) is the last Kobe snapshot dated at or before T. It is causal, and a lower bound, because the ratio only rises.
  - r_hi(T) is the first snapshot dated at or after T, an upper bound.
  - Either is undefined when its snapshot is more than 48 h away.
  - The operator would read the exact on-chain rate, which lies between them. Using r_lo for D and r_hi for P understates every gap, as long as Kobe is right. Gate B checks that (§7, "Fair-value level").

## 5. Trading rules (`p011.simulate`)
- **Signals.**
  - D signals at hour t when m_D(t) ≤ r_lo(t+1 h)·(1 − θ).
  - P signals at hour t when m_P(t) ≥ r_hi(t+1 h)·(1 + θ).
  - θ = 25 bp.
- **Entry.** At the first hour e in [t+1 h, t+6 h] with a price inside the window, at m(e). The entry is committed: it happens even if the gap has closed. If there is no such hour, the signal is missed.
- **D:**
  - g = r_lo(e+1 h)·(1 − 0.001) / (m_D(e)·(1 + c)) − 1.
  - The stake is withdrawn at once, paying the 0.1% fee.
  - SOL returns 72 h after the fill, with no staking credit for the lock.
  - The next signal hour is at or after e + 73 h. One position at a time.
- **P:**
  - g = m_P(e)·(1 − c) / r_hi(e+1 h) − 1, with no SOL deposit fee (none is documented; see §10).
  - The next signal hour is at or after e + 24 h. An attended operator is not watching every hour.
- **Cost c.** 10 bp per trade, or 25 bp under stress, for spread, impact and anything else not already in the 2f fee adjustment.

## 6. Criteria (each leg separately; `p011.criteria`)
- **C1.** n ≥ 15 trades.
- **C2.** Mean g > 0, and the 95% bootstrap CI of the mean is above 0.
  - 10,000 iid resamples of the trades.
  - PRNG mulberry32, seed 20261201.
  - The interval is sorted means[⌊q(R−1)+0.5⌋], q = 0.025 and 0.975.
- **C3.** The g of trades entered in each half of the window sums to > 0. A half with no trades fails.
- **C4.** Annualized excess over simply holding JitoSOL ≥ 1.0% a year, where annualized excess = exp(ln X·365/152) − 1.
  - P: X = Π(1+g). The capital stays staked.
  - D: X = Π(1+g) / B, with B = r_hi(T1) / r_lo(T0). B is the staking a SOL holder forgoes, overstated on purpose.
- **C5.** The same excess at stress cost (c = 25 bp, same trades) is ≥ 0.
- **C6.** Mean g without the 3 largest trades is > 0.

**Decision per leg** (`p011.decide`):
1. A data gate fails: **INCOMPLETE**.
2. Else, if n < 15: **INCOMPLETE (fewer than 15 trades; every other criterion met)** when C2–C6 all hold, otherwise **NOT SUPPORTED**.
3. Else, if C1–C6 all hold: **SUPPORTED (provisional)**.
4. Otherwise: **NOT SUPPORTED**.

An edge is claimed only for a SUPPORTED leg, and only provisionally (QUALIFICATION in `p011.py`). Before any money is used, a later window must confirm it. That window must be separately frozen, never seen, and backed by evidence from the time of the decision.

## 7. Data gates (any failure: both legs INCOMPLETE)
**Gate A, custody:**
- The frozen list matches, and its sha256 equals the list pin.
- `p011.py` is the listed one, and the listed capture tool is the one whose sha256 is embedded in `p011.py`.
- The inputs are listed: at least two distinct pool addresses and one fee in [0, 0.0005] per pool.
- The plan is listed and equals `make_plan(pools)`.
- The capture record's sha256 equals the pin from the chat, and the record names the frozen tools and list.
- The record's file list equals the files on disk; Finder files are ignored.
- Every receipt matches the plan in order (id, method, URL, request-body sha256) and its body's sha256.
- STOPPED.json's read count equals the number of receipts.
- The record and every receipt carry a readable time before 2026-12-11T00:00Z.

**Gate B, data:**
- **Retrieval.** Every planned request was answered HTTP 200 without error.
- **Kobe.** Every in-range entry has a readable UTC date (`Z` or `+00:00`) and a ratio in [1, 2]. Duplicates agree. No consecutive drop exceeds 1 bp.
- **Candles.** Every row has a readable time, close and volume; t is a whole hour; closes are in [0.5, 3]; duplicates across pages agree on the close; `meta` names JitoSOL and wSOL.
- **Fair value.** r_lo and r_hi are defined for every window hour.
- **Fair-value level.** Kobe must be the pool's own rate, on the day of the capture and without a stop or a jump before it.
  - The stake-pool account is readable, belongs to the SPL stake-pool program, is a stake pool and names the JitoSOL mint. Its rate is in [1, 2].
  - Against the last Kobe snapshot before the read (at most 48 h old), the chain rate is at most 1 bp lower and at most 7 bp higher.
  - Over every 7 days, from 2026-06-08 to the chain read, Kobe rises by 2 to 20 bp: r_lo(t + 7 d) / r(t) − 1 for each snapshot t.
  - **Where the limits come from** (history before the window, `kobe-rise-011.json`): 1296 snapshots from 2022-11-16 to 2026-06-14. Over 7 days the ratio rose by 7.48 to 25.17 bp in all of it, and by 8.3 to 12.79 bp in 2026. In 2026 the largest rise was 3.27 bp from one snapshot to the next and 6.21 bp over two.
  - The band is wide on purpose on the low side, in case the staking yield has fallen since.
- **Used pools.** At least 2 pools are used.
- **Coverage.**
  - At least 95% of window hours have a used pool trading.
  - At least 80% of window hours have a price, that is, two used pools trading.
  - Every 7-day block from T0 has a price in at least 50% of its hours. The last block has 5 days.
- **Each used pool:**
  - Orientation: median |close/r_lo − 1| ≤ 2%.
  - Agreement: median over the hours it shares with another used pool (at least 100) of |close / median(other used closes) − 1| ≤ 20 bp.
- **Benchmark.** r_lo(T0) and r_hi(T1) exist.

**Disclosed fail-closed formats.** Kobe dates without a time zone, with a space separator, with a lowercase `z`, or as epoch numbers make the study INCOMPLETE. Protocol 009 read real Kobe answers with `Z` dates.

## 8. Descriptive outputs (cannot change any decision)
- **Per leg:**
  - θ ∈ {10, 15, 50} bp;
  - entry at the signal hour's own close (a speed-race upper bound);
  - entry no earlier than 3 h after the signal;
  - c = 0;
  - the best used pool's executable price (min for D, max for P);
  - the plain median of raw closes (without the fee adjustment);
  - P only: a 1 h cooldown;
  - D only: a 168 h lock, for mass-unstake cooldowns, which can spread deactivation over several epochs exactly when discounts are largest;
  - a weekly block-bootstrap CI as a dependence check.
- **All of these** use only hours with two used pools trading.
- **Other:**
  - quantiles of the raw median / r_lo − 1;
  - the hours in which m_D or m_P is beyond ±θ;
  - `trades-D.csv` and `trades-P.csv`.

## 9. Procedure
1. **Before the capture.** Probes 011-P2 and 011-P3, then fixtures on several interpreters and mutation, then this freeze, then a fresh-agent review written to `autopilot/reviews/`.
2. **Capture,** attended, once, before the deadline in §3: `python3 -B -I <protocol dir>/capture_011.py --data-root <data>`.
   - It refuses before sending anything if:
     - the list does not match;
     - it is not the listed copy;
     - the plan is not `make_plan(pools)`;
     - it is 2026-12-10T23:00Z or later;
     - the capture exists;
     - the TLS preflight fails.
   - The printed `capture_record_sha256` is pinned in the chat and in `runs.ndjson` before any analysis.
   - Every capture run, including any test against the real hosts, is logged in `runs.ndjson`. Only the first pinned record is valid.
   - **If the capture exits 3** (a request failed, or it was stopped), it is not analyzed at all. The tool prints only ids, statuses and sizes, so nothing about the gap is learned. A later version may then capture again before the deadline, in new folders and after its own review, and both captures are reported.
   - Any other INCOMPLETE is final for 011.
3. **Analysis, twice:** `python3 -B -I <protocol dir>/p011.py analyze --data-root <data> --out <new dir> --record-sha256 <pin> --list-sha256 <list sha256>`.
   - It runs into `run-a/` and `run-b/`, which must be byte-identical except `run-info.json`.
   - The canonical digest rounds floats to 10 significant digits. That makes a last-digit libm difference between platforms very unlikely to change it, though not impossible.
4. **Report** in `outcome-011-001/`, with the bookkeeping. The result is final for 011: nothing is retuned after it is seen.

## 10. Known limitations
- **Hourly closes are last-trade prices, not quotes.** These mitigate it: the 2f fee adjustment, the committed next-hour entry, the median (or the less favourable of two) across used pools, and the cost charge.
- **Assumptions.**
  - The 72 h lock; the 168 h variant is descriptive.
  - No SOL deposit fee. The saved stake-pool account also holds the pool's current fees; the report states them, and they cannot change the decision. A 10 bp fee on P would be smaller than the stress-cost increment that C5 must survive.
  - Costs of 10 bp, and 25 bp under stress.
- **D's hurdle is stricter than 1% a year.** The lock earns no staking credit, although a withdrawn stake account still earns about one epoch, about 3 bp a trade.
- **The P hurdle is small in dollars.** At n = 15 it is about 2.8 bp a trade, or $10–$100 a year at $1k–$10k. C5 (stress cost) is the real guard, and a pass is provisional by design.
- **Fees and reserves are those of 2026-12-02,** after the window. A pool's owner can change its fee, and neither probe shows the fee during the window. Choosing pools by a later reserve also favours pools that survived.
- **Candle history is checked for one pool only.** P2 saw candles at both window ends for the Raydium pool. For the Orca and Meteora pools, the used-pool rule and gate B decide after the capture.
- **What the fair-value check cannot see.** The chain read proves the level on the day of the capture only. Before that, Kobe is held by its rise. An error that is constant is caught by the chain read, and a stop or a jump by the rise. An error that shrinks slowly towards the capture, inside the 2 to 20 bp band, is not caught. For a ratio of two numbers read from the chain, that kind of error is not expected.
- **Attention.** Both legs assume a fill within hours of a signal, at any time of day. The 3 h delay variant is descriptive.
- **Tax.** For a US account every trade is a taxable disposal, while holding JitoSOL is not. No tax is modelled, so a small excess before tax may be none after it.
- **One regime.** Free history covers about six months, so this tests one regime only.
- **The bootstrap treats trades as independent.** Trades are at least 24 h (P) or 73 h (D) apart. The weekly block CI is reported as a check.

## 11. Review history
### Candidate 1 (before v1.0)
Candidate 1 had placeholder pools and its own list `88079e54…`. A fresh agent reviewed it (`autopilot/reviews/review-011-candidate1-2026-12-02.md`) and returned REPAIR REQUIRED:
- **F1.** One wrong or thin pool passed every gate and could manufacture SUPPORTED.
- **F2.** Last-trade closes in fee pools could do the same under one-sided flow.
- **F3.** The pool probe was outside the frozen set and its order was unspecified.
- **F4.** The capture tool's network, cap and interrupt paths were untested.

v1.0 answered them:
- **F1:** used pools must trade in ≥ 50% of hours; per-pool orientation and agreement gates; the less favourable of two prices.
- **F2:** fee tiers of at most 5 bp, frozen per pool, with each close moved by 2f to the trader's side.
- **F3:** probe 011-P2 requests no window candle, uses the stated endpoint and order, and applies fee and liquidity floors. Probe 011-P3 reads the fees from the chain (§2). Both are frozen here with their records.
- **F4:** loopback tests of the real `_http` and `_preflight`; cap, retry-budget and SIGTERM tests; per-host spacing checks; a foreign-tool-hash tamper world; a halves-straddle test.
- **Notes:**
  - duplicates compared on the close (N3);
  - an overflow-safe number parser (N4);
  - exit 3 after a signal (N5);
  - fsync of bodies, receipts and folders (N6);
  - the n < 15 rule (N7);
  - the weekly block CI (N8);
  - the 168 h lock variant and disclosures (N9, N10);
  - digest wording (N11);
  - `n_problems` (N12);
  - logging every capture run (N13);
  - raw data excluded from any push (N14).

**Change to the fixtures after the pools were known (v1.0).** With the real fees (1 bp each), one fixture check failed. `print_side_only_p` puts a sustained 30 bp premium on all three pools and expects no SUPPORTED, which holds only when the 2f adjustment is large (pool fees near the 5 bp cap).
- The two `print_side_only` worlds now fix their fees at the cap, and they also check that no trade happens.
- The mutant that halves the 1% hurdle then survived, because no world had an excess between 0.5% and 1% a year any more. A unit test of the hurdle (0.99% fails, 1.01% passes, both legs) now catches it.
- `p011.py` and `capture_011.py` were not changed.
- In a 1 bp pool a one-sided print moves a close by about 2 bp. A sustained gap of 30 bp in three such pools is therefore treated as real, and can lead to SUPPORTED.

### v1.0
v1.0 was frozen on 2026-12-02 in `protocol-011/` (list `cdb98d78…`) and never captured. A fresh agent reviewed it (`autopilot/reviews/review-011-v1.0-2026-12-02.md`) and returned REPAIR REQUIRED. Its findings, and what v1.1 does:
- **F1. The level of the fair value was never checked.** A Kobe error of 20 to 40 bp turned a world without any gap into SUPPORTED.
  - v1.1 adds the chain read and the two checks under "Fair-value level" (§7).
  - The review's other option was a limit of 10 bp on the median gap between DEX price and Kobe. The operator chose the chain check. Redeeming costs 10 bp and a lock of days, so an ordinary discount could be about that large, and that limit could reject the case under test.
- **F2. A pool trading alone set the price.** 32 wrong hours of 3648 were enough for SUPPORTED.
  - v1.1 needs two used pools in an hour, at least 80% of hours with a price, and at least 50% in every week.
  - The 80% is lower than the 95% for hours with any trade, because two of the three pools may trade less often. An hour without a price gives no signal, and it can delay an entry within the 6 h limit; it never supplies a price.
- **F3. The deadline was not enforced.** v1.1 refuses a late start, checks the recorded times, and needs prices in every week of the window.
- **F4. A body cut short of its Content-Length was saved as a success.** v1.1 treats it as a network error and retries it. An RPC error answer, which arrives with HTTP 200, is retried too.
- **Notes:**
  - boundary tests just inside and outside every gate B threshold, and tests for the custody checks whose removal went unnoticed (N1);
  - two checks that could not fail are gone (N2);
  - the path after a failed capture (N4), attention (N6), tax (N7), P2's unkept prices (N9) and the wording of "hours beyond ±θ" (N11) are stated.
- **Also changed:** the synthetic worlds now rise about 3 bp an epoch, as Kobe did before the window. v1.0's rose 1.35 bp, and its §10 said 1.3 bp.

Nothing else in the trading rules, costs, criteria or decision rule changed from v1.0. No price inside the window had been requested or seen when v1.1 was frozen.

## 12. Fixtures and mutation (filled at freeze)
- `test_p011.py`: 1322 checks, all pass on CPython 3.13.5, CPython 3.12.14, CPython 3.11.16, CPython 3.10.21 with the identical cases digest `1db032750217d843e2603a01ea2002fd455b1524dca18d5ba02613893d033c1a`.
- 76 worlds: `base_d_supported`, `body_and_receipt_edited`, `ds_store`, `entry_gaps`, `extra_file`, `few_big`, `few_small`, `first_half_only`, `foreign_tools_sha`, `formats`, `gate_500`, `gate_chain_null`, `gate_chain_off`, `gate_chain_other_pool`, `gate_chain_rpc_error`, `gate_close_range`, `gate_coverage`, `gate_disagree`, `gate_dup_conflict`, `gate_few_priced_hours`, `gate_first_week_missing`, `gate_inverted_active_pool`, `gate_kobe_404`, `gate_kobe_bad`, `gate_kobe_bad_unused`, `gate_kobe_drop`, `gate_kobe_gap`, `gate_kobe_gap_after_window`, `gate_kobe_high`, `gate_kobe_low`, `gate_kobe_low_then_right`, `gate_kobe_stuck`, `gate_little_overlap`, `gate_meta`, `gate_network`, `gate_no_benchmark`, `gate_non200_valid_body`, `gate_not_json`, `gate_one_used_pool`, `gate_orientation`, `inputs_fee_too_high`, `inputs_pools_swapped`, `late_receipt`, `late_record`, `list_omits_inputs`, `listed_capture_swapped`, `lone_pool_high`, `lone_pool_low`, `marginal_costs`, `missing_file`, `missing_hours`, `mixed_both`, `noisy_d`, `null`, `p011_edited`, `plan_edited`, `plan_limits_edited`, `premium_p_supported`, `print_side_only_d`, `print_side_only_p`, `receipt_index`, `receipt_time_unreadable`, `record_list_sha`, `retry_429`, `sigterm`, `stopped_edited`, `tamper_body`, `tamper_body_rehash_record`, `tamper_receipt_rehash`, `tamper_record`, `tamper_request_body_sha`, `thin_burst_pool`, `twelve_trades`, `two_pool_hours`, `wrong_list_pin`, `wrong_pin`.
  - Each world is served by a fake HTTP layer with the real paging rule, captured by the real `capture_011.py` (fake clock and preflight) and analyzed by the real `p011.py` with the record and list pins. An independent reference engine in the test recomputes both legs, every criterion, the benchmark, the hour counts, the fair-value level and the descriptive trade counts from the world's own series and agrees to 1e-9 relative.
  - `gate_*` worlds must give gate B; tamper worlds must give gate A, except `ds_store`, which must change nothing.
  - The real `_http` and `_preflight` run against loopback servers (redirect, 429 with Retry-After, 500, oversize body, body cut short, POST headers; a refusing proxy and a broken TLS tunnel); the real `run()` hits the time, byte and consecutive-failure caps and the retry budget; RPC error answers are retried; a SIGTERM or SIGHUP during the capture still writes STOPPED.json and the record and analysis gives gate B.
- Boundary tests: every gate B threshold just inside and just outside, one thing off at a time.
- Unit tests: parsers (with the stake-pool account), fair-value bounds, the trading rules on crafted series, criteria, the decision rule, the plan.
- `mutate_p011.py`: 151 of 151 mutants caught (analysis and capture tool), inputs unchanged during the run.


## 13. Files
- `capture-plan-011.json`: sha256 `fda65f6408b8158ef763e604cd6d40889a0d1ad49107822a0740b4700e14e0cf`
- `capture_011.py`: sha256 `f55e805f5f4fa205e592302b01c84ce0505a8c3c1d1b9d714e4c70022ec37cff`
- `kobe-rise-011.json`: sha256 `f2336178f6736a1c3099f7ef291483e564ebeccafffa2987cdf574de665c2c7b`
- `kobe_rise_011.py`: sha256 `76e87b354df1d337163e850a1f0233a2905ae40b2d75b01f96dccf766485ce83`
- `mutate_p011.py`: sha256 `19cc81af9ed3d285f66192ed3b4f25adaa4bd0680913feaa2227bdcd987732db`
- `mutation-sensitivity-011-001.json`: sha256 `cb545b41d2206ecd0e6f34c4ecba728a0fabad1725b7087a27a34e50e99c44af`
- `p011.py`: sha256 `946adfa7a160185f75335104a3ef70d74a22b2fba7e46b74814c7206bd6562bf`
- `probe-011-P2-001.json`: sha256 `cfd6f2aca239274992d5ec05e42663471156737a1c48386cd42846cb9808f996`
- `probe-011-P3-001.json`: sha256 `57bb9bd15ede63817d62a81f4302d742d28126c68e96cdbf874de94f04f1daf3`
- `probe_jitosol_fees_011_p3.py`: sha256 `718be6611ef2cb2f7f6ed107665e0b7834b2fee0eee0a3e1104a6c69583e85fc`
- `probe_jitosol_pools_011_p2.py`: sha256 `5deaabd7a534f0ddc246db9fa65f4d1a6df3571672b39291dd9db70e3468e52c`
- `protocol-011-v1.1-inputs.json`: sha256 `5a1a5b4d04ad75a129c3bf70a694da9c18aebc71385bdc8bccb110321d4e55bb`
- `synthetic-tests-011-001.json`: sha256 `77fce62bd367eee090ac5169d5fa766c4b9a5faf4b2826723a813c055ea51312`
- `test_p011.py`: sha256 `6499ab99a24be6fb549aa621c84c7e48f82ade935401715abeae1668bf5d45a1`
