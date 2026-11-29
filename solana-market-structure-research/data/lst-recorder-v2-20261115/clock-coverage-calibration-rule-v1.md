# Clock and coverage calibration rule v1 (PROPOSED, prospective)

## Status
- **PROPOSED.** No recorder version implements it, nothing has frozen it, and it launches or authorizes no run.
- **Takes effect only** when a new, separately versioned recorder implements it with the offline tests below, and a new pilot freezes the sha256 of this file and of `clock-coverage-calibration-rule-v1.json` before its first request.
- **Never retroactive.** pilot-dq-002-native stays DATA-QUALITY FAIL under its frozen 2.0.1 rule. Its readings set or check no constant here.
- **Exact constants:** `clock-coverage-calibration-rule-v1.json`. If the two files ever differ, the JSON governs and the difference is a defect, fixed by a new version.

## Why
- `timing-diagnostic-001/` found the absolute band [1.5, 4.0] slots/s not justified. Four independent references agree on 4.658 slots/s (spread 0.3%), and the band would have tripped on all 325 healthy rec24 minutes.
  - Official schedule: 200 ms slots since epoch 1053 (2026-10-09), so 5.0 slots/s nominal.
- An absolute constant goes stale silently when the protocol changes. This rule calibrates the rate before each run from independent timing sources, checks them against each other and the official schedule, and freezes the result for that run.
- Calibration inputs: rec24 clock fields and official documents only.

## 1. Preflight: before t0; any failure is a DATA GATE and the run does not start
Every preflight reply is journaled before t0. Reads are public and keyless, count against the run's read cap and follow its spacing rules.

| Step | Read | Requirement | Failure |
|---|---|---|---|
| P0 schedule | `getEpochInfo` (confirmed) | `slotsInEpoch` = 432,000 and `absoluteSlot − slotIndex` = 454,896,000 + 432,000 × (epoch − 1053); `s_now` = `absoluteSlot` | `SCHEDULE_CHANGED` |
| P1 node rate | `getRecentPerformanceSamples` (limit 720) | ≥ 60 samples with `samplePeriodSecs` = 60; r_perf = median of `numSlots / samplePeriodSecs` | `PERF_INSUFFICIENT` |
| P2 chain rate | `getBlockTime` at s_a = s_now − 6,000 and s_b = s_now − 300 | chain Δt ≥ 1,000 s; r_chain = (s_b − s_a) / (T_b − T_a); a null result or RPC error steps that point down one slot, at most 20 times | `CHAIN_TIME_UNAVAILABLE` |
| P3 agreement | (computed) | r_ref = (r_perf + r_chain) / 2; \|r_perf − r_chain\| ≤ 2% of r_ref; 0.80 ≤ r_ref / 5.0 ≤ 1.01 | `TIMING_REFERENCES_DISAGREE` or `OUTSIDE_OFFICIAL_REGIME` |
| P4 local clocks | (P0–P2 replies) | record `time.get_clock_info('time')` and `('monotonic')`, and whether a boot clock exists; every server Date offset within −2,000 to +1,000 ms; chain lag = wall receipt of P0 − (T_b + (s_now − s_b) / r_ref), within −2 to +4 s | `SERVER_CLOCK` or `CHAIN_WALL_OFFSET` |
| P5 suspend detector | (local) | a boot clock, or on macOS a `mach_absolute_time()` monotonic clock | `NO_SUSPEND_DETECTOR` |

- **Why 2% agreement:** the rec24 references agreed within 0.3%. One-second block times over ≥ 1,000 s add at most 0.2%.
- **Why 0.80–1.01 of nominal:**
  - A reference above nominal would contradict the official schedule; 1% leaves room for measurement noise.
  - Below 0.80 means a degraded cluster or a changed schedule. The rule refuses to calibrate on that rather than adapting silently.
  - rec24 measured 0.93.
- **Why the lag window:** rec24 state replies arrived 0.23–1.44 s after the chain time of their slot. The window allows for one-second truncation and the 300-slot extrapolation.
- **Why P5:**
  - Python documents macOS `time.monotonic` as `mach_absolute_time()`, and Apple documents that this clock does not increment while the system is asleep. A sleep therefore appears as wall-versus-monotonic divergence.
  - The native route has no boot clock (`t0_boot_ms` null in pilot 002).
  - Whether a sleep really pauses this Mac's Python monotonic clock is not yet observed: pilot 002 had no sleep. The P5 record and the chain audit in section 3 cover that gap.

## 2. In-run checks, replacing the absolute band
- **Interval guard.** It applies to consecutive valid state samples with max(Δmono, Δwall) ≥ 30 s. It is checked on both bases, dt = Δmono and dt = Δwall:
  - pass when |Δslot − r_ref × dt| ≤ max(25 slots, 5% of r_ref × dt);
  - otherwise `GUARD_SLOT_RATE_ANOMALY`, fail closed, with r_ref, both residuals and the allowance journaled.
  - Checking both bases closes the gap found in the diagnostic: a sleep that freezes the monotonic clock shrinks Δmono, while Δwall stays honest.
- **Band at 60 s:** with the rec24 reference 4.658, it is 4.242 to 5.075 slots/s.
  - rec24 healthy minutes deviated −22.2 to +20.6 slots from the median rate.
  - Design check on rec24 (pilot not used): it trips 0 of 325 healthy minutes and 41 of 42 suspended intervals. The remaining interval is under 30 s on both clocks.
- **Sensitivity:**
  - A sleep of S seconds that freezes the monotonic clock inside a 60-s interval adds about r_ref × S slots, so S ≥ 5.4 s trips the guard.
  - A provider falling about 25 slots (5.4 s) further behind between samples trips it.
  - The 2-s wall-versus-monotonic guard stays the primary sleep detector: it fired on all 42 suspended rec24 intervals.
- **Unchanged:** the wall-versus-monotonic (2 s) and boot-versus-monotonic (2 s) guards, and stop-on-error, as frozen in 2.0.1.
- **Chain lag per clock read.** The wall receipt time of the state reply that returned slot s, minus `getBlockTime(s)`, must lie within −2 to +4 s. Otherwise `GUARD_CHAIN_WALL_OFFSET`.

## 3. Coverage and elapsed-time audit
- **Denominators** are fixed by the frozen schedule over the planned window. They are never recomputed from any clock and never shrunk.
- **At every checkpoint and at the stop,** measure the span from the first to the latest valid state sample on four bases:
  - monotonic;
  - wall;
  - chain, as Δslot / r_ref;
  - server Date, at one-second resolution.
- **Tolerances.** Any breach fails the run closed as DATA-QUALITY FAIL `ELAPSED_TIME_DISAGREE`.

  | Comparison | Tolerance |
  |---|---|
  | wall − monotonic | 2 s |
  | chain − monotonic | max(25 / r_ref s, 2% of elapsed) |
  | server Date − wall | 2 s |

  The 2% cumulative bound catches a steady bias that each 5% interval check would let through.
- **Observed samples.** A sample counts as observed only if it was sent before its deadline, was valid, and does not sit inside an interval that failed a guard. Anything else is MISSED, with its reason, and is never backfilled.
- **DATA-QUALITY PASS** needs both the frozen coverage thresholds on the fixed denominators and this audit passing at the stop.

## 4. Offline tests required before any implementation is frozen
All tests are mocked; none touches the network.
1. **Preflight pass** with agreeing references.
2. **Schedule changed:** wrong `slotsInEpoch`, or a wrong epoch start slot.
3. **Performance samples:** fewer than 60 valid samples.
4. **Block times:** a null block time and a skipped-slot RPC error, both stepped down; and all 20 steps exhausted.
5. **References:**
   - references 3% apart;
   - r_ref above 1.01 × nominal, and r_ref below 0.80 × nominal.
6. **Local clocks:**
   - a server Date offset of +1.5 s;
   - a chain lag of 6 s;
   - neither a boot clock nor a `mach_absolute_time()` monotonic clock.
7. **In-run interval guard:**
   - ±20-slot jitter passes;
   - a 6-s monotonic freeze inside an interval trips;
   - a 1.5-s freeze passes both guards (documented limit);
   - a provider stale by 30 slots trips;
   - a backend jump of +30 slots trips;
   - a wall jump trips on the wall base and on divergence.
8. **Coverage audit:**
   - a 3% cumulative chain bias fails at a checkpoint 300 s or more into the run;
   - a 3-s server-Date disagreement fails.
9. **Replay** of the rec24 healthy minutes through the guard: 0 trips, as in timing diagnostic 001.

## 5. Change control
- **Run-specific values** (r_perf, r_chain, r_ref) come only from that run's preflight, are journaled before t0 and are never updated mid-run.
- **Any change** to a constant or procedure makes v2. This file is not edited after a pilot freezes it.
- **Recorder 2.0.0 and 2.0.1 configs** are preserved unchanged but must not be reused for collection: their band trips on every healthy minute of the 200 ms regime.
- **No run is launched or authorized** by this document.
