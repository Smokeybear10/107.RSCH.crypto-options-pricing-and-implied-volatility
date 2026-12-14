**Verdict: PASS WITH NOTES**

# Review of protocol 011 v1.1 (JitoSOL DEX gap), frozen 2026-12-02T18:10:13Z

Independent and adversarial. Frozen list sha256 `7ba38b4fcf970e8808fed707138b8228223ee5896b8e230625bfe95810bb5c21`. No market data was requested or looked up. Every demonstration uses synthetic worlds through the protocol's own fake HTTP layer, or a server on 127.0.0.1. Scripts and logs are in `demos/` beside this file.

- **v1.0's F1 to F4 are repaired**, each shown by demonstration (§2).
- **The trading rules, costs, criteria and decision rule are v1.0's**, apart from the two-pool rule that answers F2 (§3).
- **I found no custody hole and no doc/code mismatch on a decision rule.**
- **One gate can still be passed by wrong data, and §10 discloses it** (N1). It needs an error in Kobe that shrinks smoothly to zero by the day of the capture. I know of no mechanism that would produce one.
- **One new check can fail on good data without this being disclosed** (F1). It can end the study as INCOMPLETE. It cannot produce SUPPORTED or NOT SUPPORTED.

**Recommended before the capture: a dry run of the Kobe and stake-pool requests only** (§5). It would show F1, N2 and most of N3 in advance, without touching a DEX price and without a new version.

## 1. Reproduction

| Item | Result |
|---|---|
| Frozen list | Its sha256 equals the pin. All 16 listed files match, and the folder holds nothing else. The hashes in `protocol-011-v1.1.frozen.json` and §13 match too. |
| CPython 3.13.5 | 1322 checks, 0 failed, 76 worlds |
| CPython 3.12.14 | 1322 checks, 0 failed, 76 worlds |
| CPython 3.11.16 | 1322 checks, 0 failed, 76 worlds |
| Cases digest | `1db032750217d843e2603a01ea2002fd455b1524dca18d5ba02613893d033c1a` on all three. It equals the frozen digest, and the `cases` objects are equal as well. |
| Mutation suite | Re-run in full: 151 of 151 caught, no survivors. |
| Plan | `capture-plan-011.json` equals `make_plan(inputs pools)`, 26 requests. |

I did not run 3.10, which the freeze also lists.

## 2. The v1.0 findings

| v1.0 finding | Status | Demonstration |
|---|---|---|
| **F1.** The level of the fair value was never checked | **Repaired** | `demo_replay_v10.py`. Zero-gap worlds with Kobe off by −20, −30, −150, +20, +40 and +60 bp, and with Kobe stuck (with and without an account that agrees): all INCOMPLETE. Constant errors that still pass (−2 to +4 bp in three seeds) gave no trade at all. N1 is what remains. |
| **F2.** A pool trading alone set the price | **Repaired** | Same script. All five lone-pool worlds that v1.0 turned into SUPPORTED give NOT SUPPORTED with no trade. With one pool silent, one right and one 3% off, there is also no trade. §4 no longer makes the false statement. |
| **F3.** The deadline was not enforced | **Repaired** | The tool refuses from 23:00:00Z and starts at 22:59:59Z. Gate A rejects a late or unreadable time in the record or a receipt (fixtures). Losing the first 85 h or 182 h of the window gives INCOMPLETE; losing 84 h passes, as §7 says. |
| **F4.** A cut body was saved as a success | **Repaired** | `demo_truncated_body.py`, loopback. A body cut short of its Content-Length is a network error. `run()` retries it once and completes 26 of 26. N3 lists related cases that are not retried. |

## 3. Doc against code

I read `protocol-011-v1.1.md`, `p011.py` and `capture_011.py` line by line.

**What changed from v1.0.** `diff_v10_v11.py` compares the syntax trees.
- `simulate`, `regain`, `bootstrap_ci`, `annualize`, `excess`, `criteria`, `decide`, `Fair`, `parse_kobe`, `parse_gt` and `descriptive` are identical.
- θ, the costs, fees, lock, cooldown, hurdle and every v1.0 gate limit are identical.
- What changed is what §11 states: the two-pool rule, the new gates, the Kobe windows, the chain read, the deadline and the retries. The probes, their records, the pools and the fees are the same.

**These match the document:**
- **Signals** (p011.py:571-582), inclusive, at t + 1 h, r_lo for D and r_hi for P.
- **Entry** (583-594): first priced hour in [t+1, t+6], before T1, committed.
- **Gains, lock, cooldown** (595-609). The stress case re-costs the same trades.
- **Prices** (532-551): 2f shift, median of three, less favourable of two, none of one.
- **Criteria** (648-664) and **decision precedence** (668-676).
- **Gate A** (296-391) and **gate B** (680-768), every bullet of §7.

**One statement in §12 is too strong.** "Every gate B threshold just inside and just outside" is not true of the 1 bp drop limit and the [0.5, 3] close range (N5). The code is right in both places.

**Look-ahead.** None that favours a result. D uses snapshots dated at or before the hour. P uses a later snapshot, at or above the true rate, which raises its threshold and lowers its gains, so r_hi is a fair conservative stand-in. The used pools are chosen from the whole window, which an operator could not know, but that cannot pick a favourable price.

**Edge hours and paging.** The last window hour can signal but not enter. With every hour traded, the four pages cover the window with a 352 h overlap. Missing hours only make a page reach further back, and duplicates are merged.

**The stake-pool account.** From the field order of the SPL `StakePool` struct I get the mint at 162, `total_lamports` at 258 and `pool_token_supply` at 266, as in `parse_chain`. The pool and program addresses are the ones I know. This is from memory, since I sent no request.

**Pool provenance** (`check_records.py`, my own decode of the P3 bytes).
- P2's raw fields under the rule in §3 give exactly `Hp53…`, `ERgp…`, `2uoK…`, in that order.
- Fees: Orca `fee_rate` 100 / 1e6 (tick spacing 1 = fee tier 1, so not adaptive). Meteora DAMM v1 100 / 1,000,000. Raydium `trade_fee_rate` 100 / 1e6, with all dynamic-fee bytes zero. Each is 0.01%.
- Account types and mints are right. Pools and fees equal the inputs.
- The change of fee source after P2 is disclosed fairly. It turned "one pool, cannot run" into "three pools, can run", and §2 says so. The candidates were already fixed by P2's other rules, and no window price was known. I see no way it favours a positive result.

## 4. Findings

### F1 (Low, fails closed, not disclosed). One missing Kobe snapshot can fail the 7-day rise check although the fair value is complete

**Where.** p011.py:698-701. `fair.lo(t + WEEK)` is undefined when the last snapshot is more than 48 h old, and an undefined rise is a problem.

**What.** Snapshots come near 23:00Z with some minutes of scatter. When one day is missing, its neighbours are about 48 h apart. The window check asks at whole hours and still passes. The rise check asks at a snapshot's own minute, one week later. If that minute falls just after 48 h from the last snapshot, and before the next one, the rise is undefined and both legs become INCOMPLETE. §9 makes that final.

**Demonstration** (`demo_missing_snapshot.py`, synthetic dates, each snapshot removed in turn). With one of 178 missing, the fair value is complete every time, and the rise check still fails in **about 16%** of cases. This holds whether the scatter is 1 minute or 59.

**Why the fixtures miss it.** The boundary test says one missing snapshot passes (test_p011.py:1048), but its snapshots are exactly 24 h apart. `kobe_rise_011.py:45`, which set the limits, skips an undefined rise instead of failing it. The gate is stricter than its own calibration.

**Plausibility.** Low. Before the window, 1296 snapshots cover 1307 days, so 11 are missing. `kobe-rise-011.json` shows almost none missing in the last year. The check also now covers the weeks after the window, which no trade needs.

**Can it change a decision?** It can replace a valid result by a final INCOMPLETE. It cannot create SUPPORTED or NOT SUPPORTED.

**Minimal repair.** Allow 49 h in this check only. `demo_missing_repair.py`: failures with one missing snapshot go from 17.0% to 0.0%. A gap of two days inside the window still fails the fair-value check. No new version is needed if the dry run (§5) passes.

## 5. Recommended before the capture

Send the 13 Kobe requests and the one account request of the frozen plan from a small separate script, not from `capture_011.py`, which would use up the capture folder. Feed the answers to the frozen `parse_kobe`, `Fair` and `fair_value_level`. Log the run in `runs.ndjson`, as §9 asks of any test against the real hosts, and report it.

- **It carries no DEX price,** so nothing about the gap is learned. Kobe's ratio is fair value, which protocol 009 already read to 2026-11-02.
- **It tests what only a source reading supports today:** the answer to a window in the future, the level against the account, the 48 h age limit, the rise over every week, and the account layout.
- **If it fails,** nothing is spent, and a new version still fits before the deadline. Any limit changed then would be changed after seeing Kobe inside the window, and must be reported so.
- **It cannot rule out everything.** A snapshot missed between the dry run and the capture, or a one-off bad answer, could still fail the gate.

## 6. Economic design

- **Random noise does not manufacture a result.** `demo_small.py`: 18 zero-gap worlds with 5% or 20% of closes off by 1% or 3% at random, at three activity levels. No leg was SUPPORTED, and the largest mean gain of any leg was −0.05%. The committed next-hour entry does this work, and it also removes bid-ask bounce. At a 1 bp fee a one-sided print is about 2 bp off.
- **What could still manufacture one** is an error shared by two pools, or by all of them. Two pools 0.5% low together for 26 × 2 h, with the third right and trading, gives D SUPPORTED. The pools are on three DEXes, so this needs a fault in GeckoTerminal itself. All prices come from that one source, and §10 does not say so.
- **Costs.** 10 bp on top of 2f looks adequate for $1k to $10k in pools of $1.2M to $4.0M. This is a judgement; no depth was measured.
- **72 h lock.** Enough for one epoch of about two days plus a margin. The mass-unstake case has a descriptive variant.
- **Closes as fills.** They are last trades, not quotes. Two or three pools must agree, which makes a tiny odd trade harmless for a signal.
- **D benchmark.** Fair and slightly strict. At Kobe's pre-window rise, C4 needs about 18 bp a trade at n = 15, or a gap near 38 bp at entry.
- **1%/yr hurdle.** Weak for P alone (2.8 bp a trade at n = 15). C5 is the real guard, as §10 says.
- **n < 15 rule.** Sensible. Nothing is claimed from it.

## 7. Notes

- **N1. The residual of the fair-value check, in numbers.** §10 says an error that shrinks slowly towards the capture is not caught. It does not say how small that error can be. `demo_drift.py`, zero-gap worlds, three seeds each, all gates pass:

  | Kobe error at T0, falling to 0 at the chain read | Result |
  |---|---|
  | −40 bp (1.6 bp a week) | **P SUPPORTED** in 3 of 3, n = 68 to 71 |
  | −60 to −140 bp | **P SUPPORTED** in 3 of 3 |
  | +40 bp | NOT SUPPORTED |
  | +60 bp | **D SUPPORTED** in 1 of 3 |
  | +80 bp | **D SUPPORTED** in 3 of 3 |

  - **Why this is a note.** The error must be smooth, must vanish on the day of the read, and must sit in a ratio of two numbers read from one account at one moment. The plausible faults (a wrong definition, a stall, a jump) are caught. It is disclosed, and v1.1 adopted a repair that the v1.0 review itself offered.
  - **What to do.** If a leg is SUPPORTED, compare Kobe near T0 with an independent record of the stake-pool rate before relying on it. A trade count that fades through the window would be a warning sign.

- **N2. Kobe requests now reach into the future.** v1.0's windows all lay in the past. Before 2026-12-05 the 13th window lies wholly in the future. An empty list is fine. A 400 gives exit 3, and `{"ratios": null}` gives a final INCOMPLETE (`demo_fail_closed.py`). §3 cites Kobe's source code, which is not in the frozen folder, so I could not check it.
  - Starting on or after 2026-12-06 removes the empty window. T0 is then 174.5 days old.
  - Waiting has its own cost. P2 was answered for a time 170.7 days back and refused (401) at 191.7. At the last allowed start T0 is 179.0 days old. A dry run now is better than waiting.

- **N3. Some transient faults still exit 0 and are final.** The tool retries an RPC error answer, but not an HTTP 200 with an HTML page, an empty body, a close-delimited body cut short, or an account `value` of null (`demo_truncated_body.py`). Gate B then fails, and §9 calls every INCOMPLETE after exit 0 final. It fails closed. The repair would be to treat a 200 that is not JSON as a network error.

- **N4. Single points that end the study,** unchanged from v1.0 and stated in §7. One candle outside [0.5, 3] among some 11,000 does it (`demo_fail_closed.py`), as does one used pool that is inverted. The range does cover the rounding of one-lamport trades. At least 80% of hours with two pools trading is also a guess, since P2 saw candles of the Raydium pool only.

- **N5. Extra mutants** (`demo_mutants.py`). I ran 18 more; 10 were caught and 8 survived. The frozen code is right in each place.
  - **Thresholds (3):** the drop limit at 0 instead of 1 bp, and the close range at [0.31, 3] and [0.5, 4.9].
  - **Harmless (4):** the record's time used for the chain read, the cut-body rule applied to every status, the cut-body rule without its chunked exception, and the RPC spacing (one request).
  - **The real clock (1):** the fixtures replace `WALL`, so a clock without a time zone would survive and then fail gate A on the real run. `demo_real_clock.py` shows that the frozen clock's format is read correctly.

- **N6. The deadline uses the Mac's clock.** Neither tool compares it with the `Date` headers, which are saved in the receipts. The report can make that comparison.

- **N7. Exit 3 and peeking.** After an exit 3 the candles already received are on disk. "Not analyzed at all" is then a promise, not a control. An operator could also stop a capture at the last request and take another. Both captures are reported, which is the right safeguard.
  - A SIGKILL or power loss leaves a capture folder without a record and is not exit 3. §9 does not say which rule applies.

- **N8. Two quoted figures come from 2026 only.** §7 gives 3.27 bp and 6.21 bp as the largest rises over one and two snapshots. The same JSON shows 3.9 and 7.39 bp for the last twelve months, and 7.39 is above the 7 bp limit. It matters only if the last snapshot is nearly 48 h old at the read. With a snapshot from the day before, one epoch step fits easily.

- **N9. Capture tool, safety and custody.**
  - The refusals before any request work as documented.
  - It sends a fixed User-Agent, `Accept`, dates and public addresses. There is no cookie, key or name. Only ids, statuses, sizes and hashes are printed.
  - A clean run is about 3 minutes, at 4 GeckoTerminal calls a minute.
  - The longest run I can construct from the time cap, timeouts and waits is about 2790 s, inside the 3600 s margin. A server that trickles bytes could exceed it, and gate A would then reject the capture.
  - I found no personal name, e-mail or home path in the frozen folder.

## 8. What I ran, and limits

- **Network.** All runs used the fake HTTP layer or 127.0.0.1. I confirmed this by reading the paths; no network block enforced it.
- **Frozen folder.** Read only. Its list still verifies after the review, and my copy is identical to it.
- **v1.0 folder.** Read only, for the comparison in §3. From the v1.0 review I unpacked the demonstrations into `v10-demos/`.
- **Not read.** Study 009's capture, or any other study's data. I reviewed `kobe_rise_011.py` by reading it: it drops every entry dated from 2026-06-15 on before computing anything. I did not recompute its figures.
- **Not checked.** The real behaviour of GeckoTerminal, Kobe or the RPC host; Jito's current fee and lock terms; pool depth; the fees during the window.

## 9. Demonstrations (`demos/`)

| Script | Shows |
|---|---|
| `repro.py`, `rerun_mutation.py` | the fixtures and the frozen mutation suite, in temporary folders |
| `check_records.py` | list, digests, own decode of P2 and P3, plan |
| `diff_v10_v11.py` | what changed from v1.0, by function and constant |
| `harness.py` | runs a world through the real capture tool (fake HTTP) and the real analysis |
| `demo_replay_v10.py`, `demo_truncated_body.py` | v1.0's F1 to F4 replayed |
| `demo_missing_snapshot.py`, `demo_missing_repair.py` | F1 and its repair |
| `demo_drift.py` | N1 |
| `demo_fail_closed.py` | N2, N3, N4 |
| `demo_small.py` | noise, an error shared by two pools, hurdle arithmetic, capture duration |
| `demo_mutants.py`, `demo_real_clock.py` | N5 |
