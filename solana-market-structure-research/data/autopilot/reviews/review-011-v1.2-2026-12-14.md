**Verdict: PASS WITH NOTES**

# Review of protocol 011 v1.2 (JitoSOL DEX gap)

- **Reviewer and date:** a fresh, adversarial agent, 2026-12-13.
- **Object:** `data/sol-jitosol-dex-gap-20261201/protocol-011-v1.2/`, list sha256 `8ecb350b1b273f0bd2dbe3a1fc88f875ffc62a480878c38a920016533ce0b025`.
- **How I worked:**
  - I sent no network request. `capture_011.py` ran only through the fixtures' fake HTTP layer and 127.0.0.1.
  - I changed nothing in the frozen folders. I did not open `probe-011-P4/run-001/` or any capture or market data.
  - Everything I wrote is in `work/`. Each demo script is in `work/demos/`, with its output beside it in a `.log`.

## Summary
- **No REPAIR-level defect.** I found no fail-open gate, no custody hole, no doc/code mismatch on a decision rule, and no defect likely to change a decision.
- **v1.1's F1 and N3 are repaired**, shown by demonstration. Nothing changed from v1.1 in the trading rules, costs, criteria, thresholds or decision rule; a syntax-tree diff confirms it.
- **The pre-check matches the analysis.** It sees exactly the answers and times that the analysis sees. It did not raise an exception on any plausible input, and it stops the run before any DEX request.
- **F1 (Low–Medium) is the most important finding.**
  - The fair-value check lets through Kobe errors of about 5–9 bp, in the one direction that favours leg P. §10 says such errors are caught.
  - In worlds where P's result sits just below C5's edge, a Kobe error of −5 bp turned NOT SUPPORTED into SUPPORTED (provisional), with every gate passing.
  - It needs both an unexpected Kobe error and a near-edge result, and the result is provisional by design.
  - A mitigation in the report needs no new version.
- **F2 (Low).** Two unusable-answer paths from GeckoTerminal would end the study as a final INCOMPLETE, where the same fault sent as an HTTP error would allow a new capture.

## 1. Reproduction
**Fixture runs:**

| Interpreter | Checks | Failed | Worlds | Cases digest | Equal to frozen |
|---|---|---|---|---|---|
| CPython 3.13.5 | 1443 | 0 | 77 | `c320d512…da5f3` | yes |
| CPython 3.12.14 | 1443 | 0 | 77 | `c320d512…da5f3` | yes |
| CPython 3.11.16 | 1443 | 0 | 77 | `c320d512…da5f3` | yes |
| CPython 3.10.21 | 1443 | 0 | 77 | `c320d512…da5f3` | yes |

The `cases` objects are also equal to the frozen ones. Outputs: `work/repro/`.

**Other checks:**
- **The list.** `shasum -c` gives 16 of 16 OK. The folder holds exactly the listed files and the list. `frozen.json` and the hashes in §13 equal the list. The list sha256 is the pinned value.
- **The mutation record.** `mutation-sensitivity-011-001.json` reports 168 of 168 mutants caught, with no survivors. Its input hashes equal the frozen `p011.py`, `capture_011.py`, `test_p011.py`, `mutate_p011.py`, plan and inputs. I did not rerun it: I had no reason to, and it deletes folders.
- **The §9 analysis command under the Mac's `python3` (3.9.6).** `results.json` for `base_d_supported` is byte-identical to the 3.13.5 result (`work/demos/out-py39/`). See N7.

## 2. What v1.2 changed, and what it did not
`diff_v11_v12.py` compares syntax trees, with docstrings ignored.

**`p011.py`:**
- **New:** `RISE_STALE`, `gate_fair`, `precheck`.
- **Changed:**
  - names and version, `CAPTURE_SHA256`;
  - `T0` and `CAPTURE_BY`; `KOBE_WINDOWS` (13 → 12);
  - `Fair` (a stale parameter on `lo`) and `fair_value_level` (uses `RISE_STALE`);
  - `gate_b` (calls `gate_fair`) and `analyze` (one design key).
- **Identical:**
  - the functions `simulate`, `regain`, `leg_prices`, `criteria`, `decide`, `bootstrap_ci`, `annualize`, `excess`, `descriptive`, `gate_a` and every `parse_*`;
  - the constants `THETA`, `COST`, `COST_STRESS`, `WITHDRAW_FEE`, `DEPOSIT_FEE`, `LOCK`, `COOL_P`, `ENTRY_WAIT_MAX`, `FAIR_STALE`, `HURDLE`, `N_MIN`, `TOP_DROP` and `BOOT_*`;
  - the limits `CHAIN_*`, `RISE_MIN`/`RISE_MAX`, `RATIO_DROP_MAX` and every coverage and agreement limit;
  - `T1`, and the formulas of `GT_PAGE_ENDS` and `KOBE_FROM`.

**`capture_011.py`:**
- `rpc_error` became `bad_answer`.
- `run` gained the pre-check, `main` gained exit 4, and `_write_record` gained the pre-check fields.

**Byte-identical to v1.1:** `kobe_rise_011.py`, `kobe-rise-011.json`, both probes and both probe records. The inputs file differs only in its protocol label.

**v1.1 F1 is repaired** (`demo_rise_stale.py`):
- The test uses one synthetic Kobe series: daily stamps between 23:01 and 23:15, and epoch steps. One daily snapshot is removed at each position in turn.
- v1.1's rise check fails in 16.3% of 540 cases, as the v1.1 review found.
- v1.2's pre-check passes 100% of 510 cases.

**v1.1 N3 is repaired** (`demo_retries.py`):
- Both versions' real `run()` were given a fake transport whose first answer is unusable: an HTML body with HTTP 200, an empty 200, or an RPC answer with a null account.
- v1.1 makes 1 attempt and saves the unusable answer as a success.
- v1.2 retries, and saves the usable second answer.
- The fixture world `retry_unusable_200` passes.

## 3. Doc against code
I compared these line by line. There is no mismatch on any decision rule.

**Signal and entry** (`p011.py` 565–612):
- **Signal:** the close of hour t is compared with r_lo or r_hi at t+1h. The fair value is known at the end of hour t, so the rule has no look-ahead.
- **Entry:** the first priced hour in [t+1h, t+6h], before T1.

**Gains:**
- **D:** uses r_lo(e+1h)·(1−0.001). D's next signal comes at or after e+73 h.
- **P:** uses r_hi(e+1h), the upper bound. P has a 24 h cooldown.

**Prices:**
- Each close is moved by 2f toward the trader.
- The price is the median of three pools, or the less favourable of two. One pool alone gives no price.

**Criteria and decision:**
- C1–C6, annualization, the bootstrap (mulberry32, seed 20261201, 10,000 resamples), the halves by entry at 2026-09-07 and the top-3 drop all match the protocol.
- `decide()` follows the precedence of §6 lines 118–120.

**Gates:**
- Gates A and B match §7.
- The pre-check is exactly `gate_fair`, the part of gate B that uses no DEX price.

Inaccuracies in the prose that touch no rule are covered in F1 (§10) and N1.

## 4. Pool provenance and fees
`check_records.py` gave the following.

**Pool selection:**
- The §3 rule, applied to P2's rows, gives exactly the three pools in the inputs file, in order: `Hp53XEtt`, `ERgpKaq5`, `2uoKbPEi`.

**P3's account bytes, decoded independently:**

| Pool | What I decoded |
|---|---|
| Orca whirlpool | fee_rate 100 (1 bp); tick spacing 1; no adaptive fee |
| Meteora DAMM v1 | trade fee 100/1,000,000 (1 bp) |
| Raydium CLMM | AmmConfig trade_fee_rate 100 (1 bp); the config address equals the pool's; the dynamic-fee bytes are zero |

**Checks:**
- The mints are right.
- The decoded fees equal those in the inputs file.

The fee source (the chain account rather than GeckoTerminal's field) is disclosed fairly.

## 5. Window, paging, deadline
**Window:**
- T0 is 2026-07-01, T1 is 2026-11-14, and the window has 3264 h.
- The halves split at 2026-09-07.
- There are 20 weekly blocks, and the last has 72 h. The code computes this; the comment at `p011.py:77` says 5 days (N1).

**Requests:**
- **Paging:** four pages of 1000 rows per pool cover every window hour. This holds when every hour trades (the oldest row is exactly T0) and also when every third hour is missing.
- **Kobe:** 12 windows, from 2026-06-24 to 2026-12-18.
- **Plan:** the plan equals `make_plan(pools)`, with 25 requests.

**Free history:**
- P2 ran between 2026-12-02 15:36Z and 17:15Z. Its answered request returned candles 170.78–170.84 days old. Its refused request asked 191.7 days back.
- At the latest allowed start, T0 is 169.96 days old. That is inside the range P2 proved, with 0.8 day to spare.
- An earlier start widens the margin: T0 is 166.5 days old at 2026-12-14T12:00Z.

**Deadline:**
- The tool refuses to start from 2026-12-17T23:00Z.
- The worst case under the caps is about 47 minutes, so a capture started in time finishes before 2026-12-18T00:00Z (see N8).

## 6. The pre-check
- **It sees what the analysis sees** (`demo_precheck_equivalence.py`).
  - I ran 11 fixture worlds: 5 that pass the pre-check and 6 that fail it.
  - In every world, the bodies and receipt times the pre-check used equal what gate A rebuilds. `gate_fair` at analysis gives the same problem count.
  - The failing worlds exit 4, with no DEX request sent.
- **It does not raise on plausible input.**
  - 4000 random answer sets gave 0 exceptions. They included wrong types, nulls, odd dates and broken base64.
  - Only JSON nested 100,000 levels deep raised an exception (N6).
- **Can it fail open?** It is `gate_fair` itself, so it passes only what gate B passes. F1 is what both let through.
- **Can it fail closed on plausible data?**
  - **One missing snapshot:** it no longer fails, unless the stamps straddle a whole hour (N2).
  - **Two consecutive missing days inside the window:** it fails with exit 4. This is disclosed.
  - **`RISE_MAX` of 20 bp:** the largest 7-day rise since 2025-06 is 15.28 bp, so there is room.

## 7. Findings

### F1 (Low–Medium). Kobe errors of about 5–9 bp in P's favour pass every gate, and §10 says they are caught

**Where:**
- `p011.py:681–706`: the chain band (−1 to +7 bp) and the 7-day rise (2 to 20 bp).
- `p011.py:717–719`: only falls are limited (1 bp).
- Protocol §7, lines 144–148.
- Protocol §10, line 209: *"An error that is constant is caught by the chain read, and a stop or a jump by the rise."*

**What passes** (`demo_fair_tolerance.py` part 1: the pre-check on a synthetic series like 2026's):

| Kobe error | Result |
|---|---|
| Stuck for 2–5 days (errors up to 6.4 bp) | passes |
| Stuck for 6 days or more | fails on the rise |
| Too low by 3–9 bp before a date in the window, right after it (a one-snapshot jump about 9 bp above normal; the largest in 2026 was 3.27 bp) | passes everywhere I tested |
| Too low by 10 bp, the same way | passes in one of the two positions I tried |
| Constantly low | passes while chain − last Kobe ≤ +7 bp, which allows up to 7 bp minus the epoch steps since the last snapshot |
| Too high by 2 bp, in a step or constantly | fails (the 1 bp drop limit, the chain −1 bp limit) |

**The pattern:**
- Constant or step errors that favour D are caught at about 1 bp.
- Errors that favour P (Kobe low: higher P gains and more P signals) are allowed up to about 5–9 bp.

**A concrete mechanism (not evidence):**
- The stake-pool account also stores the totals as of the last epoch.
- A Kobe series computed from those totals would be one epoch behind. At 2026 rates it would read 3–4 bp low.
- At the read it would show chain − Kobe of about +3 to +8 bp. That is inside the band most of the time.
- The chain read cannot tell this apart from an honest snapshot taken just before an epoch boundary.
- I could not check how Kobe computes its ratio without reading Kobe's code or data.

**Can it change a decision? Yes, for P, near C5's edge** (`demo_fair_tolerance.py` part 2: real capture with fake HTTP, real analysis):
- I ran 18 worlds with a real P premium of 28–32 bp, each captured twice: once with Kobe exact, once with Kobe 5 bp low.
- With Kobe 5 bp low, chain − Kobe was +5.0 bp, the capture exited 0, and gates A and B passed.
- Two worlds flipped from NOT SUPPORTED to SUPPORTED (provisional):
  - seed 63, premium 28 bp: n went 27→30, mean gain 14.83→20.02 bp, stress excess −0.15%→+4.08% a year, and C5 went from fail to pass;
  - seed 66 flipped the same way.
- One seed moved to chain − Kobe = +8.1 bp and stopped at the pre-check (exit 4).
- **The exposure is narrow.** P's true mean gain at base cost must lie within about the error (≈5 bp) below the roughly 15 bp a trade that C5's 25 bp stress cost requires.
- **The confirming window does not remove it.** SUPPORTED is provisional and needs a separately frozen confirming window (§6, line 123). If that window also used Kobe, it would inherit the same error.

**Why not REPAIR:**
- It needs an error that a ratio of two chain numbers is not expected to have, and also a near-edge result.
- The effect is bounded at a few bp.
- The v1.1 review judged the larger smooth-drift residual (its N1) to be a note.

**Minimal repair, with no new version:**
- In the report, print the measured chain − last-Kobe deviation (`results.json`, gate B stats, `chain_over_last_kobe_minus_1`).
- Next to it, print P's margin per trade over the stress cost (mean gain at base cost minus about 15 bp).
- Call a P SUPPORTED whose margin is under 7 bp fragile. Say that the fair-value check cannot exclude a Kobe error of that size.
- This changes no decision.
- Correct §10 in any later version.

**Stronger repair, only in a v1.3:**
- The chain answer already holds `last_update_epoch`, the last-epoch totals and, in its context, the slot.
- Require Kobe's last snapshot to equal the current epoch's rate or the previous epoch's rate, within 1 bp. Require the current rate when that epoch began well before the snapshot.
- Add a per-snapshot rise limit, for example 8 bp a gap, which is above any two steps in 2025–26.

### F2 (Low). Two unusable-answer paths end 011 as a final INCOMPLETE instead of a re-capturable exit 3

**Where:**
- `capture_011.py:99–109` (`bad_answer`) and line 290: only bodies that are not JSON, and RPC errors or nulls, are retried.
- Protocol §9, lines 190–193: *"Any other INCOMPLETE is final for 011."*

**Scenarios** (`demo_retries.py`, real `run()` and real analysis):
- **A GeckoTerminal page answers HTTP 200 with JSON but no candles,** such as `{"errors":…}` or an empty `ohlcv_list`.
  - The answer is not retried and is saved as a success.
  - The capture exits 0 after all 12 DEX requests.
  - Gate B reports "gt-pool1-page0: no data.attributes.ohlcv_list", so both legs are INCOMPLETE, and that is final.
  - The same fault sent as an HTTP 5xx would be retried, or would end in exit 3, after which a new capture is allowed.
- **GeckoTerminal caps `limit` below 1000.** P2 used `limit=3`; the 1000 rests on the API's documentation.
  - The capture exits 0, and gate B fails on coverage: a final INCOMPLETE.
- **Kobe answers HTTP 200 with a JSON error.**
  - The answer is not retried, and the capture stops with exit 4.
  - A later version may capture again, but only after the window's Kobe answers were seen.

**Impact:**
- It cannot produce a SUPPORTED or a NOT SUPPORTED. It can waste the one capture.
- It is unlikely: GeckoTerminal normally sends errors with a 4xx or 5xx status.

**Repair:**
- None in v1.2 without a new version.
- If a v1.3 is made for another reason, make `bad_answer` treat as unusable a GeckoTerminal 200 without a non-empty list and a Kobe 200 without `ratios`. Such answers would then be retried, with exit 3 once the retries run out.

## 8. Notes

**N1. Prose that touches no rule:**
- §10, line 209: see F1.
- §11, line 276, says *"Two missing days still fail … the rise check after it."* After T1 the pre-check passed 33 of 75 such cases (44%; `demo_rise_stale.py`). This is harmless, because those days carry no trade.
- The comment at `p011.py:77` says the last weekly block has 5 days. It has 3. §7 is right, and the code computes the number.

**N2. A missing snapshot whose neighbours straddle a whole hour** (fails closed, undisclosed, unlikely):
- **The case:** one daily snapshot is missing, the snapshot before the gap is stamped before HH:00, and the one after it is stamped after HH:00. The window-hour check (48 h, at whole hours) then fails.
- **How often:** in 19.8% of single missing days with stamps scattered from 22:50 to 23:10. Never with stamps from 23:01 to 23:15. The only two stamps in `kobe-rise-011.json` are 23:01:55 and 23:09:40.
- **Effect:** exit 4, with no DEX request sent.

**N3. Page 4 reaches back before T0 for pools that do not trade every hour** (`demo_page4_reach.py`):
- **How far:** at the latest start, a pool that trades in 95% of hours gets rows 172 days old; at 70%, 188 days. Both are older than any age P2 saw answered.
- **Why it probably does not matter:**
  - Those rows come before T0 and are not used.
  - P2's refusal was tied to the requested `before_timestamp` (191.7 days back). Page 4 asks for 128 days back.
- **If GeckoTerminal instead refused a page whose rows go past six months:** page 4 would fail, giving exit 3, and a new capture would be allowed.
- **Risk:** untested and low. An earlier start lowers it.

**N4. The last Kobe window ends in the future** (2026-12-18):
- This is disclosed, based on Kobe's source code, but no probe has verified it.
- If Kobe refused the request, the capture would stop with exit 4 before any DEX request.

**N5. The fee constants are not checked against the account:**
- D's 0.1% withdrawal fee and P's zero deposit fee are constants.
- The captured stake-pool account contains the pool's fee fields, but they are not read.
- A nonzero SOL deposit fee would overstate P's gains by that fee.
- The report should say the fees are assumed. A v1.3 could check them from the answer it already has.

**N6. Exit 1:**
- **When it happens:** an exception inside `run()` other than the handled signals. The only one I could produce needs absurd input: JSON nested 100,000 levels deep raises `RecursionError` in `bad_answer` or the pre-check.
- **What happens then:** `STOPPED.json` (reason `INTERRUPTED`) and the record are written, no further request is sent, and the process exits 1 with a traceback.
- **Why it matters:** §9 lists only exits 0, 2, 3 and 4. Treat exit 1 like exit 3.
- **Related:** the analysis does not refuse a record whose reason is not `COMPLETED`. Keeping such a capture out of analysis is procedural (v1.1 review, N7).

**N7. Which interpreter runs the analysis:**
- §9 runs the analysis with `python3`, which is 3.9.6 on this Mac. The fixtures never use 3.9.
- My spot check gave identical results (§1).
- Run `run-a` and `run-b` with the same interpreter, and record which one it was.

**N8. The deadline:**
- The worst case is about 47 minutes.
- Only a server trickling bytes just under the per-read timeout could push a receipt past 2026-12-18T00:00Z. Gate A would then reject it, giving a final INCOMPLETE.
- Start well before the deadline; that also widens the free-history margin (§5).

**N9. Two fixture gaps** (`extra_mutants.py`; both mutants survive all 1443 checks):
- **Mutant (a):** the 1 bp drop check applied only inside the window.
- **Mutant (b):** the gate's age limit for window hours loosened from 48 h to 60 h.
- **What is missing:** no fixture has a Kobe drop outside the window, or a window gap between 48 h and 60 h.
- **Effect:** the frozen code is right on both points. These are gaps in the tests only.

## 9. Economic design
- **Costs:**
  - 10 bp a trade at base and 25 bp under stress.
  - On top of that, each close is moved 2f toward the trader, and entry waits for the next hour.
  - For 1 bp CLMM pools at $1k–$10k this is adequate, although pool depth was not measured.
- **The 72 h lock for D:** one epoch (about 2.2 days) plus a margin. Fine.
- **Can closes be traded, and can noise manufacture a positive?** No, by `demo_noise.py`. All of these use zero-gap worlds, where the pools' mid price equals the true rate:

  | Noise in the closes | Result |
  |---|---|
  | Last-trade bounce of up to 20 bp per pool | no trade at all |
  | Bounce of up to 50 bp | gate B fails (the pools disagree) |
  | All three pools 40–80 bp off on the same side, for one hour, in 5–10% of hours | negative mean gains (D −16 to −23 bp, P −7 to −19 bp); no SUPPORTED |
  | Deviations lasting about 3 hours, which are real gaps rather than noise | SUPPORTED |

- **The D benchmark,** B = r_hi(T1)/r_lo(T0) (staying in JitoSOL): fair, and slightly strict, because the lock earns no staking credit (§10).
- **The 1%-a-year hurdle:** small for P, about 2.8 bp a trade at n=15. C5 is the real guard, and F1 is exactly what can wear it down.
- **n < 15:** INCOMPLETE when everything else holds. Sensible.

## 10. Demos (`work/demos/`, each with a `.log`)
| Script | Shows |
|---|---|
| `check_records.py` | the list, the digests, the P2/P3 decoding and §3 rule, the plan, window, paging, P2 timing and the free history |
| `harness.py` | loads the frozen copy and runs the real capture with fake HTTP, then the real analysis |
| `diff_v11_v12.py` | what changed from v1.1, by function and constant |
| `demo_rise_stale.py` | v1.1 F1 repaired; N1 (two missing days); N2 (hour straddle) |
| `demo_retries.py` | v1.1 N3 repaired; F2 |
| `demo_precheck_equivalence.py` | §6: the pre-check sees what the analysis sees; fuzzing |
| `demo_fair_tolerance.py` | F1, parts 1 and 2 |
| `demo_noise.py` | §9: noise gives no SUPPORTED |
| `demo_page4_reach.py` | N3 |
| `extra_mutants.py` | N9 |

## 11. Not done, and limits
- **Unverified, because I sent no network request:**
  - GeckoTerminal's limit of 1000;
  - its behaviour on rows older than six months;
  - Kobe's future window;
  - how Kobe computes its ratio.
- **Not rerun:** the mutation suite. Its record was verified by hashes instead.
- **Disk use:** `work/` holds 672 MB, all in the scratchpad: 373 MB of fixture reproductions and 298 MB of demo runs. Nothing was deleted.
