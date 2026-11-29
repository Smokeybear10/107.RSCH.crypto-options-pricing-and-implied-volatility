# Clock and coverage calibration rule v2 (PROPOSED, prospective)

## Status
- **PROPOSED.** It supersedes the v1 proposal; v1 stays unchanged and was never implemented or frozen.
- **Implementation.** `lst_recorder_v2_1_0.py` implements it, `verify_run_v2_1_0.py` recomputes it, and `test_recorder_v2_1_0.py` tests both with mocks. Root has not reviewed any of them.
- **No run.** This rule launches and authorizes no run, preflight or request. A future pilot needs root review and its own freeze.
- **Never retroactive.** pilot-dq-002-native stays DATA-QUALITY FAIL.
- **Exact constants** are in `clock-coverage-calibration-rule-v2.json` (`constants`, `budget`, `origins`). If this text and the JSON differ, the JSON governs and the difference is a defect, fixed only in a new version.

## Review findings resolved
1. **Epoch check.** v1's formula reduces to `absoluteSlot - slotIndex == 432,000 x epoch`. It is renamed **epoch-counter consistency** and cannot attest the 200 ms activation.
   - The official target is pinned explicitly (below). Its operating range is an **assumption**, not proof that a nominal target is a physical limit.
2. **Wording.**
   - The four timing rates are **cross-checks**, not independent sources: most share PublicNode or chain history.
   - 0/325 and 41/42 are **design fit on exposed rec24 data**, not holdout validation, and not proof of native Python suspend behavior.
   - Wall-versus-monotonic and boot-versus-monotonic events are **clock-divergence episodes**, not confirmed OS sleep. The guard is renamed `BOOT_MONO_DIVERGENCE`.
   - `cf-cache-status: DYNAMIC` rules out the Cloudflare edge cache only, not every upstream cache.
3. **Complete budget.**
   - At most 8 preflight reads plus the unchanged 52 scheduled reads, 60 in total; 52 stay reserved before any alternative.
   - Preflight at most 120 s, collection 600 s, total at most 720 s; 5 MB; at least 5 GB free; study at most 100 MB.
   - Block-time references are historical and at least 1,000 s apart, so there is no 1,000-s wait.
   - Resolved slots are stored after any step-down.
   - Only listed skipped, unavailable or null cases may use one alternative point. No generic retry loop.
4. **Definitions.** Reference ages, the median's sample set, the server-Date and cache policy, fewer-than-two-state behavior, clock-info provenance and the missing-boot-clock limits are defined below. Every threshold is pinned with its calibration origin.
5. **dq-001 freeze provenance.** 8/9 pins match, because a living README was edited after the freeze; see `pilot-dq-001-freeze-provenance-note.md`.
   - Future freezes pin immutable experiment files only, never READMEs.

## Pinned official target (operating assumption)
| Item | Value |
|---|---|
| Target slot time | 200 ms, so 5.0 slots/s nominal |
| Source | https://solana.com/upgrades/reduced-slot-times |
| Statement | SIMD-0525; final stage active from epoch 1053 (slot 454,896,000), 2026-10-09 at about 14:35 UTC; 432,000 slots per epoch |
| Read | 2026-11-15 by Claude; re-verified 2026-11-15 by root. The page carries no version number, so the pin is its content on that date. |
| Role | An assumption pinned before the run. No preflight read attests it. If the page changes, a new rule version is needed. |

## Complete budget
| Item | Limit |
|---|---|
| Preflight reads | at most 8 (4 planned; worst case 6, validated at start) |
| Scheduled reads | 52, unchanged from dq-002, reserved before any alternative point |
| Total reads | 60 |
| Preflight time | at most 120 s; each preflight read must be able to finish (send time + timeout) inside it |
| Collection window | 600 s, held to its end, as in 2.0.1 |
| Total time | at most 720 s, checked continuously |
| Bytes | 5,000,000 in total, of which preflight at most 100,000 |
| Disk and study | at least 5 GB free; study at most 100 MB, checked before the first read |

The recorder refuses a config whose budgets do not add up. If the window cannot fit after the preflight, it stops before t0 with `WINDOW_IMPOSSIBLE`.

## 1. Preflight: every failure is a DATA GATE before the first scheduled request
All reads go to the RPC host, respect the frozen spacing and are journaled.

| Step | Read | Requirement | Gate |
|---|---|---|---|
| 0 suspend detector | none | a boot clock, or macOS with a `mach_absolute_time()` monotonic clock | `NO_DOCUMENTED_SUSPEND_DETECTOR` |
| 1 epoch counters | `getEpochInfo` (confirmed) | `slotsInEpoch` = 432,000; 0 ≤ `slotIndex` < 432,000; `absoluteSlot − slotIndex` = 432,000 × `epoch`. `s_now` = `absoluteSlot`. Does not attest the 200 ms activation. | `EPOCH_COUNTER_INCONSISTENT` |
| 2 node rate | `getRecentPerformanceSamples(60)` | at least 60 samples; the first 60 returned enter the median; each has `samplePeriodSecs` = 60 and `numSlots` > 0; slots strictly decreasing; newest sample within −150 to +900 slots of `s_now`; oldest at most 25,000 slots old. r_perf = median of `numSlots / 60`. | `PERF_INSUFFICIENT`, `PERF_INVALID` or `PERF_STALE` |
| 3 chain rate | `getBlockTime` at s_b = s_now − 150, then s_a = s_now − 5,400 | each point may use one alternative 4 slots earlier, only after a null result or error code −32004, −32007 or −32009; any other error fails closed; chain span ≥ 1,000 s; r_chain = (s_b − s_a) / (T_b − T_a), with resolved slots. | `BLOCKTIME_UNAVAILABLE`, `RPC_ERROR` or `CHAIN_SPAN_SHORT` |
| 4 agreement | computed | r_ref = (r_perf + r_chain) / 2; \|r_perf − r_chain\| ≤ 2% of r_ref | `TIMING_CROSS_CHECKS_DISAGREE` |
| 5 operating range | computed | 0.80 ≤ r_ref / 5.0 ≤ 1.01 (assumption) | `OUTSIDE_ASSUMED_OPERATING_RANGE` |
| 6 chain lag | computed | wall receipt of step 1 − (T_b + (s_now − s_b) / r_ref) within −2 to +4 s | `CHAIN_WALL_OFFSET` |
| every reply | header policy | uncached; Date present; Date inside the window below | `CACHED_REPLY`, `SERVER_DATE_MISSING` or `SERVER_DATE` |

- **No retry.** Rate limits (HTTP 429), transport errors, auth errors (401, 403, 407, 451) and every other HTTP status, parse error or JSON-RPC error fail closed. Clock guards during preflight are gated as `GUARD_*`.
- **Reference ages.**
  - `s_now` is at most one reply old at step 1.
  - Performance samples cover about the last hour (60 samples of 60 s).
  - s_b is about 30 s old and s_a about 18–19 minutes old.
  - r_ref is fixed at t0 and used for at most about 720 s after the preflight began. It is never updated mid-run.
- **Error codes.** The listed codes are Agave JSON-RPC custom errors as known to the implementer: −32004 block not available, −32007 slot skipped or missing after a snapshot jump, −32009 slot skipped or missing in long-term storage.
  - The official getBlockTime page lists unknown or unavailable times without the reply format.
  - **Neither was re-verified against a primary source in this offline job. Root must verify them before any freeze.**

## 2. Collection checks
- **Interval guard on both bases.** It applies to consecutive valid state samples with max(Δmono, Δwall) ≥ 30 s.
  - For dt = Δmono and dt = Δwall: |Δslot − r_ref × dt| ≤ max(25 slots, 5% of r_ref × dt). Otherwise `GUARD_SLOT_RATE_ANOMALY`.
  - Both residuals are journaled on every state receipt.
- **RPC header policy.**
  - A reply with an `Age` header other than 0, or with `cf-cache-status` HIT, STALE, UPDATING or REVALIDATED, stops the run: `GUARD_CACHED_RPC_REPLY`.
  - A Date outside [send wall − 999 ms − 1,000 ms, receive wall + 1,000 ms] stops it: `GUARD_SERVER_DATE_WINDOW`.
  - A missing Date is recorded, not stopped; the cumulative audit handles it.
- **Other hosts.** Cache headers are recorded, and replies with `Age` are excluded from Date offsets. The inherited 5-s server-time-jump guard stays.
- **Clock read at 450 s.** The wall receipt of the state reply that returned slot s, minus `getBlockTime(s)`, must lie within −2 to +4 s; otherwise `GUARD_CHAIN_WALL_OFFSET`. In-run reads get no alternative point: a null makes the clock sample invalid, so coverage fails.
- **Unchanged from 2.0.1:**
  - fixed whole-window denominators;
  - fresh send deadlines checked again immediately before each send;
  - no redirects;
  - wall-versus-monotonic (2 s), boot-versus-monotonic (2 s), stall (5 s) and wall-backward guards;
  - durable hash-chained journaling, duplicate-start refusal and fail-closed stops.

## 3. Cumulative elapsed-time audit (every checkpoint and the stop)
- **Span:** from the first to the latest valid state receipt.

  | Comparison | Tolerance |
  |---|---|
  | wall − monotonic | 2 s |
  | chain (Δslot / r_ref) − monotonic | max(25 / r_ref s, 2% of the monotonic span) |
  | chain − wall | max(25 / r_ref s, 2% of the monotonic span) |
  | server Date − wall | 2 s, over the first and latest state replies with an uncached, in-window Date |

- **At a checkpoint,** a breach stops the run: `GUARD_ELAPSED_TIME_DISAGREE`.
- **At the stop,** the final audit must PASS. It fails if:
  - fewer than two valid state samples exist (`NOT_EVALUABLE_FEWER_THAN_TWO_STATE_SAMPLES`);
  - fewer than two Date-bearing state replies exist (`server_date_unavailable`);
  - their span is under 300 s (`server_date_span_short`).
- **Before the second valid state sample,** checkpoints record the audit as not evaluable without stopping.

## 4. Clock provenance and the missing boot clock
- **Provenance.** The journal records `time.get_clock_info` for `time` and `monotonic`, the platform, the Python version and executable, and whether a boot clock exists. This is the CPython runtime's self-report, not an OS attestation.
- **Native macOS** has no boot clock (`CLOCK_BOOTTIME` is Linux-only). Sleep detection there rests on wall-versus-monotonic divergence.
  - Python documents macOS `time.monotonic` as `mach_absolute_time()`, and Apple documents that clock as not incrementing during sleep.
  - **This is documented, not observed on the native route.**
- **Limits.**
  - A pause under 2 s that keeps the slot count inside the allowance is undetectable. At 4.66 slots/s, the slot check needs about 5.4 s.
  - A pause that freezes every local clock is caught only by server Date, the chain checks or the slot guard.

## 5. Threshold origins
| Threshold | Origin |
|---|---|
| 200 ms target; 432,000 slots per epoch | official documentation |
| 0.80–1.01 of target | operating assumption (design choice) |
| 60 performance samples; age windows | official documentation (60-s samples, up to 720) and design choice |
| block-time points, one alternative 4 slots earlier, 1,000-s span | design choice |
| listed error codes and null | implementer knowledge, **not verified offline** |
| 2% agreement; −2 to +4 s lag; 25 slots or 5% allowance | **design fit on exposed rec24 data**, in-sample, not holdout |
| Date window 1,000 ms; 2-s Date audit; 300-s minimum span | first principles (1-s truncation) and design choice |
| cached cf-cache-status values | Cloudflare semantics as known to the implementer, not verified offline |
| 2% cumulative tolerance | design choice (rec24 long runs were stable within 0.13%, exposed data) |
| 30-s minimum interval; 2-s, 2-s and 5-s guards | inherited from 2.0.1 |
| budgets | root review 2026-11-15; the 100,000-byte preflight cap is a design choice |

## 6. Tests and change control
- **Tests.** 53 mocked checks over 66 recorder runs, with no network beyond loopback and no real sleep. They pass under cloud Python 3.10.20 and 3.13.18 and the Mac VM's Python 3.10.12; see `offline-checks/`.
  - Root should also run them under the native CPython 3.10.21 before any freeze.
- **Thresholds** are fixed before any run, from this file, never from a pilot's outcome.
- **Run-specific values** (r_perf, r_chain, r_ref, resolved slots) come only from that run's preflight.
- **Any change** to a constant, step or budget makes v3.
