**Verdict: REPAIR REQUIRED**

# Review of protocol 011 v1.0 (JitoSOL DEX gap), pre-freeze review candidate

Reviewer: independent, adversarial. Scope: everything in `/home/claude/work/p011_candidate`, reviewed as if frozen except the pools, the plan and the generated text. No price data were requested. No request was sent to any data host. All demonstrations run on loopback or on synthetic worlds served by the candidate's own fake HTTP layer. Scripts and logs are in `/home/claude/work/review011c/demos/`.

The code does what the document says, line for line. I found no doc/code mismatch on a decision rule and no favourable look-ahead. Custody gate A holds against the fixture's 15 tamper worlds and every additional case I traced. The repair is needed because of **gate B and the price definition**. One wrong or thin pool passes every data gate and can turn a world with zero real discount into **SUPPORTED** (F1, fail-open, demonstrated end to end). Fee-tier bounce under one-sided flow can do the same through the median of three (F2, demonstrated). Both fixes are small and both can be made before the freeze, because the pools are not yet chosen.

---

## 1. Reproduction results

| Item | Result |
|---|---|
| Frozen list | `protocol-011.sha256` sha256 = `88079e54048b0c536fff24a85fb8a62690c2bc5d5a6bdf31c5e10b51d20daa44` = the pin. `sha256sum -c` gives OK for all 10 listed files. The §12 hashes equal the list. |
| Mutation record | `inputs_sha256` equals the current files. `inputs_unchanged_during_run: true`. 74 of 74 caught. I checked the record's consistency only and did not re-run the 74 mutants. |
| CPython 3.13.5 | 722 checks, 0 failed, 44 worlds, cases digest `7363147d7d0ed965839272a17ea4fd873d522bae79d4593b74836c7d4bcff228`, 21 s |
| CPython 3.12.3 | 722 checks, 0 failed, same digest, 23 s |
| CPython 3.11.18 | 722 checks, 0 failed, same digest, 22 s |
| Frozen digest | All three equal `protocol-011.frozen.json` and `synthetic-tests-011-001.json`. The p011 sha256 is `e98dff6e…`, the capture tool's is `2f70e711…`. |
| Pool dependence (extra) | With other valid placeholder pools (`ZzzPoo1A…`, `ZzzPoo1B…`, `ZzzPoo1C…`), 722 checks pass but the digest becomes `ea140e9fa5b3605d7ce66a9c69586006b83ac9f457b884d83ac4856ef76f21ff`. Only the `gate_dup_conflict` case differs, because its problem strings carry `pool[:8]`. The frozen digest therefore **will change at the freeze** (N1). |

Commands: `python3.X -B -I copy/test_p011.py --protocol-dir …/review011c/copy --work …/runs/w3.X --out …/runs/tests-3.X.json`. Outputs are in `/home/claude/work/review011c/runs/`.

## 2. Doc against code

Every item below matches `protocol-011.md` exactly unless a note says otherwise.

- **Signal.**
  - D: `M[t] <= r_lo(t+1h)(1-θ)` (p011.py:480-482).
  - P: `M[t] >= r_hi(t+1h)(1+θ)` (483-485).
  - Both are inclusive, θ = 25 bp.
- **Entry.** The first hour e in [t+1h, t+6h] with a price and e < T1 (489-494). A signal with no such hour is missed and does not block (497-499).
- **Fair-value bounds.**
  - r_lo is used for the D signal and D value; r_hi for the P signal and P value (480-513).
  - Staleness is > 48 h, giving None (446-456).
  - The benchmark is `hi(T1)/lo(T0)` (705-706).
- **Gains, lock and cooldown.**
  - D: `g = r_lo(e+1h)·0.999/(m(e)(1+c)) − 1`, with the next signal hour ≥ e+73 h (506-507).
  - P: `g = m(e)(1−c)/r_hi(e+1h) − 1`, with the next signal hour ≥ e+24 h (513-514).
  - The stress re-cost keeps the same trades (519-528).
- **Criteria** (553-570).
  - C1: n ≥ 15.
  - C2: mean > 0 and the mulberry32 bootstrap lower bound > 0. The bootstrap uses 10,000 reps, seed 20261201, indices `floor(q·9999+0.5)` = 250 and 9749. The PRNG matches the JS reference: the first value of seed 1 is 0.6270739405881613.
  - C3: the sums of g by **entry** hour on each side of 2026-08-30 are both > 0.
  - C4: `exp(ln X·365/152) − 1 ≥ 1%`, with X/B for D.
  - C5: stress excess ≥ 0.
  - C6: the mean without the top 3 is > 0.
- **Decision** (573-580). Gate failure gives INCOMPLETE. With n < 15, it is INCOMPLETE if C4 holds, else NOT SUPPORTED. With all six true, SUPPORTED. Otherwise NOT SUPPORTED. This matches §6.
- **Gate A** (270-351). Every bullet of §7 is implemented:
  - the list and its pin;
  - p011's own hash;
  - the embedded capture hash;
  - the inputs and plan listed and plan = make_plan;
  - the record pin;
  - the record's tools and list;
  - the files on disk equal the record's list, with Finder files ignored;
  - receipts in plan order (id, method, URL, body sha) and their body sha;
  - STOPPED reads equal the receipts.
- **Gate B** (584-626). Every bullet of §7 is implemented. Nuance: "every row is readable" is checked only for t, close and volume, not open, high or low. The code compares duplicates on (close, **volume**), not close alone (N3).
- **P with r_hi.** r_hi is a fair, conservative stand-in.
  - The signal uses a future snapshot. That snapshot is ≥ the exact rate, so the threshold is stricter by at most one epoch step (about 1.4 bp). The value r_hi(e+1h) is also ≥ the exact rate, so every P gain is understated.
  - I found no route by which the future snapshot leaks price information.
  - D uses only causal snapshots.
- **Paging.** The four pages end at T1−1 s, T1−1000 h−1 s, T1−2000 h−1 s and T0+1000 h−1 s.
  - When every hour trades, they tile [T0, T1) with a 352-hour overlap (T0+648 h to T0+999 h). The overlap is de-duplicated by dict key.
  - Omitted hours only push pages further back.
  - The −1 s offset makes inclusive and exclusive `before_timestamp` equivalent.
  - If "before" were taken as the candle end, only the last window hour would be lost.
  - No double counting and no gap, as long as GeckoTerminal honours `limit=1000` and the history reaches T0 (N2).
- **Edge hours.**
  - The signal at T1−1 h is missed.
  - The entry at T1−1 h uses r(T1), which gate B covers.
  - A D trade's lock may run up to 72 h past T1 while B stops at T1. This is immaterial (N9).

## 3. Findings (ranked)

### F1 (High, fail-open gate). One wrong or thin pool passes every data gate and manufactures SUPPORTED

**Where**
- p011.py:459-465 (`market`: the median over whichever pools traded, so with two pools it is their mean).
- p011.py:606-622 (orientation and agreement are medians pooled over all hours and pairs).
- p011.py:427 (the per-candle range [0.5, 3] admits an inverted price, 1/1.28 = 0.78).
- protocol-011.md:41, 107-108.
- No per-pool orientation, agreement or coverage check exists.

**What.** In hours where only two pools traded, m(t) is the mean of two closes, so one bad close moves m by half its error. Hours where the bad pool trades are a minority, so the pooled medians stay clean.
- Orientation passes: in the demonstration, the median of |m/r_lo − 1| is 3.4 bp.
- Agreement passes: in the demonstration, the median pair difference is 0.6 bp.

The signal and the committed entry both fall inside the same burst, so the fake discount is also the fill price.

**Concrete scenario** (`demos/demo_f1_one_bad_pool.py`, log `.log`). The world has zero true discount (mu = 0, σ = 2 bp). Pool 1 trades every hour and pool 2 trades in a random half of the hours, both at the true price. Pool 3 trades in 26 bursts of 6 h. Each world is captured by the real `capture_011.py` and analysed by the real `p011.py`; gates A and B pass in all four.

| Pool 3 | Gate B stats | D result | D using pools 1 and 2 only |
|---|---|---|---|
| inverted (1/price) | coverage 1.000, orientation 0.00034, agreement 0.00006 | **SUPPORTED**, n = 26, mean g = +9.4% | n = 0, NOT SUPPORTED |
| 3% under (a thin pool) | same | **SUPPORTED**, n = 26, mean g = +0.39%, CI [+0.10%, +0.68%], excess +24.5%/yr, stress +13.4%/yr | n = 0 |
| correct in 30% of other hours, 3% under only in bursts | same | **SUPPORTED** (same stats) | n = 0 |
| 1% under | same | NOT SUPPORTED | n = 0 |

**Plausibility.** The pool rule takes "the first three in GeckoTerminal's own order" with no liquidity or fee floor (protocol-011.md:29). A third pool that is thin and bursty is plausible. Thin-pool prints a few percent off are not executable at $1k–$10k. A pool that is silent or empty for months also passes silently, because nothing requires each pool to contribute; m is then the mean of the other two.

**Can it change a decision?** Yes: false SUPPORTED, by the prompt's definition of a fail-open gate.

**Minimal repair** (`demos/demo_f1_repair.py`, which patches a review-only copy in `repair_copy/`):
1. Add a per-pool orientation gate: each pool's median |close/r_lo − 1| ≤ 2%. Better still, also add per-pool agreement with the other pools' median (≤ 50 bp) and a minimum per-pool candle count.
2. With exactly two closes, use the **less favourable** close for the trading price: max for D, min for P. Keep the median with three. Gates and descriptive outputs keep the plain median.

Result of the repair:
- inverted: INCOMPLETE (gate B: "pool 3 orientation 0.40").
- 3% under: INCOMPLETE (pool 3 orientation 0.030).
- correct-but-bursty: NOT SUPPORTED (n = 0).
- The fixture's genuine-edge world `base_d_supported` is still SUPPORTED with identical stats (n = 26, mean g = 0.00401).

The reference engine in `test_p011.py` needs the same two changes, plus a world for each case.

### F2 (High–Medium, economic; can change a decision). Last-trade closes include the fee on the last trader's side

**Where**
- protocol-011.md:29 (the pool rule has no fee tier).
- protocol-011.md:60 (c = 10 bp is described as covering the pool fee, spread and impact).
- protocol-011.md:140 (limitation 1).
- p011.py:506 and 513 (fills at m(e)).

**What.** In a pool with fee f, arbitrage keeps the mid within ±f of the exact value. A seller's print is mid·(1−f) and a buyer pays mid·(1+f). Under one-sided flow, the last print sits about 2f below (or above) the price at which the other side can actually trade.
- With deep 1–5 bp pools this is negligible.
- If the **middle** pool has a fee of about 15–25 bp (Raydium AMM v4 is 25 bp; CPMM and DLMM tiers can be higher), persistent sell pressure produces medians about 2f under the exact value. The protocol buys at that print. A real buyer pays about the exact value.
- c is charged once, per trade, against the print. It does not cover the print-to-executable gap.

**Demonstration** (`demos/demo_f2_fee_bounce.py`). The world has zero true discount and all three pools trade every hour, which is the protocol's best case for a true median of three. Fees are 1 bp, f, f.

| Case | Protocol | Same trades at the best executable price |
|---|---|---|
| iid bounce, f = 30 bp | NOT SUPPORTED. D: n = 48, mean −0.185%. P: n = 131, mean −0.101%. | negative |
| iid bounce, f = 22 bp | no trades | n/a |
| 40 sell-pressure episodes, f = 22 bp | **D SUPPORTED**: n = 40, mean +0.174%, CI [0.122%, 0.217%], excess +15.5%/yr, stress +0.02%/yr | D mean **−0.203%** |
| 26 buy-pressure episodes, f = 22 bp | **P SUPPORTED**: n = 26, mean +0.191%, excess +12.6%/yr, stress +2.6%/yr | P mean **−0.103%** |
| 40 sell episodes, f = 5 bp | no trades | n/a |

The good news is that pure iid bid-ask bounce does **not** manufacture a result. Committing to the next hour fills at a fresh draw, so iid bounce only adds losing trades. The risk is persistent one-sided prints, which is exactly the "impatient sellers" regime the hypothesis targets. The magnitude depends on microstructure I cannot observe here: in practice, flow routes mostly to the deepest pool, and arbitrage prints track it. Treat the table as a mechanism and a bound, not a forecast.

**Can it change a decision?** Yes, a false SUPPORTED for either leg, if the probe selects fee pools.

**Minimal repair** (any one):
- (a) Probe 011-P1 records each pool's fee tier. The pool rule admits only pools with fee ≤ 5 bp. If fewer than three qualify, freeze two and apply F1's less-favourable rule.
- (b) Adjust each close to its worst-case executable side before taking the median: close·(1+2f_k) for D, close·(1−2f_k) for P, with f_k frozen in the inputs.
- (c) Add f_k of the pool that sets m to the per-trade cost.

### F3 (Medium, pre-registration integrity). Probe 011-P1 is outside the reviewed and frozen set, and its outputs are in tension with the no-exposure claim

**Where**
- protocol-011.md:3 says the protocol was frozen "before any JitoSOL DEX price or volume inside the window was **requested** or seen".
- protocol-011.md:17 says the probe keeps "candle counts and times, and one orientation flag".
- protocol-011.md:29 gives the selection rule.
- `protocol-011.frozen.json` has `probe_record_sha256: null`.
- The probe tool is not in the list.

**What.**
- Counting candles "and times" for the selected pools across the window most naturally means requesting OHLCV pages inside the window. Those pages carry closes and volumes even if the probe discards them, which would falsify line 3.
- "GeckoTerminal's own order" does not name the endpoint, the sort or the page, so the selection cannot be reproduced and cannot be reviewed for F1 or F2 risk.

**Scenario.** The probe fetches page 3 of each candidate pool to check the history reaches T0. Window prices were then requested before the freeze, and the header claim is false.

**Can it change a decision?** Not directly. It can invalidate the pre-registration, and an unspecified rule can pick the thin or fee pools behind F1 and F2.

**Minimal repair.**
1. List the probe tool and its record in the frozen list. Fill `probe_record_sha256`.
2. Restrict the probe to pool-metadata endpoints (tokens, creation time, fee tier, reserve or liquidity), plus OHLCV only after T1 if at all.
3. State the endpoint and sort that define "GeckoTerminal's own order", and add fee and liquidity floors (F2a).
4. If any in-window page was requested, say so in §2.

### F4 (Medium-Low, tests). The capture tool's network paths, caps and interrupt path are never executed by the fixtures; 14 of 19 plausible extra mutants survive

**Where**
- test_p011.py:399-400 replaces `HTTP`, `PREFLIGHT`, `SLEEP` and `CLOCK`, so `_http`, `_NoRedirect` and `_preflight` (capture_011.py:57-127) never run.
- No world triggers TIME_CAP, BYTE_CAP, CONSECUTIVE_FAILURES, retry-budget exhaustion or a signal.
- test_p011.py:797-799 checks spacing as **total** sleep across both hosts.
- No tamper world uses a record whose `tools_sha256` differs.

**Demonstration** (`demos/demo_mutants.py` runs the candidate's own `mutate_p011.run_one`; results in `extra-mutants.json` and `.log`). Survivors:
- `redirects_followed`
- `preflight_proxy_refusal_ignored`
- `retry_budget_ignored`
- `retries_per_request_10`
- `gt_spacing_7_5s_kobe_10s`: GeckoTerminal at 8 calls/min passes, because Kobe sleeps fill the total-sleep check.
- `body_too_large_retried`
- `time_cap_ignored`
- `byte_cap_ignored`
- `consecutive_stop_ignored`
- `interrupt_recorded_as_completed`
- `halves_by_signal`
- `agree_min_hours_1`
- `close_min_0_2`
- `record_tool_hash_unchecked`

Caught: `ratio_drop_gate_10bp`, `fair_stale_30h`, `d_value_at_entry_start`, `p_cooldown_from_signal`, `d_lock_from_signal`.

**Current behaviour is correct.** `demos/demo_capture_paths.py` checked it on loopback:
- A 302 is recorded with its Location and **not followed**; the target was never fetched.
- A 429 keeps Retry-After 45, giving a 45 s wait.
- A 6 MB body is cut at 5,000,000 bytes with `BODY_TOO_LARGE`.
- A proxy 403 gives the refusal `proxy refused: HTTP/1.1 403 Forbidden`.
- A proxy 200 followed by a broken TLS handshake gives a refusal (`SSLEOFError`).
- SIGTERM at request 8 writes STOPPED `{"reason":"INTERRUPTED","reads":7,"ok":7}` and the record, prints the pin, and analysis gives INCOMPLETE (gate B).

**Can it change a decision?** Not with this code. The frozen "74 of 74" overstates the protection for later edits.

**Repair.** Add fixtures that:
- run the real `_http` against a loopback server (302, 429 with Retry-After, 500, oversize);
- run the real `_preflight` against a loopback proxy;
- add a SIGTERM world, a cap world for each cap, and a retry-budget world;
- assert per-host minimum spacing;
- add a tamper world with a foreign `tools_sha256`;
- add a trade whose signal and entry straddle T_HALF.

## 4. Notes

- **N1. The freeze changes more than stated.** At the freeze, these files must also change, and with them the list's own sha256 (the chat pin):
  - `protocol-011.frozen.json` (candidate flag, pools, probe sha);
  - `synthetic-tests-011-001.json` (the cases digest depends on the pool addresses, shown in §1);
  - `mutation-sensitivity-011-001.json`;
  - `protocol-011.sha256` itself.

  §11 must quote the new digest. Reviewers must not expect `7363147d…`.
- **N2. GeckoTerminal history horizon.** §10 says free history covers about six months. T0 is 170 days before 2026-12-02, and page 3 needs candles back to T0. No capture deadline is stated. A late capture fails closed: an error gives gate B, and a short page gives coverage loss. A loss under 5% passes silently while annualisation still uses 152 days, which is conservative. Have the probe confirm that page 3 reaches T0, and state a capture-by date.
- **N3. Deliberate-looking fail-closed formats that are not disclosed** (`demos/demo_small.py`).
  - Kobe dates without `Z` or `+00:00`, with a space separator, with a lowercase `z`, or as epoch integers make the whole protocol INCOMPLETE.
  - Duplicate candles that agree on close but differ in volume (123.4 vs 123.41) fail gate B.
  - The real formats quoted in the prompt pass (fixture `formats`).
  - Protocol 009 already read Kobe, so the risk is low, but disclose it in §7.
- **N4. Crash instead of a gate.** p011.py:126-127: `float(int)` overflows on a JSON integer with more than about 308 digits. The analysis raises OverflowError and writes no results.json, instead of recording a gate-B problem (`demo_small.py` b). This is implausible input; wrap it in try/except.
- **N5. Exit code on interrupt.** capture_011.py:16 says "3: anything else". On SIGINT or SIGTERM, `main` re-raises KeyboardInterrupt, so the exit is a traceback (130 or 1), not 3. Files and the pin are still correct (demo). Fix the docstring or catch the exception at the top level.
- **N6. Durability.**
  - `write_atomic` does not fsync the directory after `os.replace`.
  - Raw bodies and receipts are flushed but never fsynced.
  - A power loss after the pin is printed can leave files that do not match the pinned record. That fails closed and permanently, because the capture is once only.
- **N7. The n < 15 rule.** With 12 trades (three at +6%, nine at −0.4%), C2, C3 and C6 fail but C4 and C5 hold, and the result is `INCOMPLETE (fewer than 15 trades, but C4 met)` (`demo_small.py` a). It is harmless, since nothing is claimed. It would read better as INCOMPLETE only when every criterion other than C1 holds, else NOT SUPPORTED.
- **N8. Bootstrap independence.** P trades 24 h apart within one multi-day regime are dependent, so the iid CI is too narrow. This is disclosed (§10). Report a weekly block bootstrap as a descriptive cross-check.
- **N9. D benchmark, lock and hurdle.**
  - B = r_hi(T1)/r_lo(T0) is fair for an account that holds idle SOL, and slightly overstated (about 153 days of staking against 152).
  - The model also gives no reward during the lock, although a withdrawn stake account still earns about one epoch (about 1.2–1.4 bp per trade). With n = 30, that is about 0.4% over the window, roughly 1%/yr more hurdle for D. This is conservative only.
  - 72 h covers one epoch (about 48–50 h) with margin. A mass-unstake cooldown, which is exactly when D discounts are largest, can stretch deactivation over epochs, so n can be overstated in D's best episodes.
- **N10. The 1%/yr hurdle.** For P, 1%/yr is about 0.42% over the window, about 2.8 bp a trade at n = 15. That is the same order as the print-versus-executable errors in F2, so C5 (stress cost) is the operative guard. In dollars it is $10–$100 a year, which supports the "provisional, confirm in a new window" framing rather than "tradable".
- **N11. Canonical digest.** §9.3 says rounding to 10 significant digits means a libm difference "cannot change" the digest. Rounding makes a change unlikely, not impossible: a value near a rounding boundary can still flip. The trades CSVs use only IEEE arithmetic, so they are fine.
- **N12. Cosmetic.**
  - When the benchmark is missing (p011.py:707-709), a problem is appended but `n_problems` is not updated.
  - §8 "hours beyond ±θ" uses r_hi on the upper side.
  - The placeholder pools share the prefix `TestPoo1`, so problem strings cannot tell them apart. Real addresses will differ.
- **N13. Custody is procedural for "once".** Nothing stops a second capture into a different `--data-root`. Only the rule that the first pin sent to the chat is valid prevents shopping between captures. State in §9 that any capture run, including tests on the real hosts, must be logged in `runs.ndjson`.
- **N14. GeckoTerminal terms.** Raw responses must stay local (§3). If this study folder is later pushed to a repository with raw data included, exclude `capture-011/raw/` (for example in `.gitignore`).
- **N15. Privacy and requests.**
  - The capture sends only a fixed User-Agent, `Accept`, and a Kobe body containing dates. There are no cookies.
  - Proxy credentials, if any, go only to the proxy.
  - The record holds no absolute paths, and the printed record path is relative.
  - Nothing price-related is printed before the pin.

## 5. Demonstration index (`/home/claude/work/review011c/demos/`)

| Script | Shows |
|---|---|
| `harness.py` | loads the candidate's own fixture harness; real capture and real analysis |
| `demo_f1_one_bad_pool.py` | F1: one inverted or thin pool gives SUPPORTED, all gates pass |
| `demo_f1_repair.py` | F1 repair: a per-pool orientation gate plus the less-favourable close of two |
| `demo_f2_fee_bounce.py` | F2: iid bounce is harmless; one-sided flow in 22 bp pools gives D or P SUPPORTED, while executable g < 0 |
| `demo_mutants.py`, `extra-mutants.json` | F4: 14 of 19 extra mutants survive |
| `demo_capture_paths.py` | F4 and N5: the real `_http`, `_preflight` and SIGTERM path work as documented |
| `demo_small.py` | N3, N4, N7 |
