# Timing diagnostic 001: was the frozen slot-rate band [1.5, 4.0] justified?

## Verdict
- **NOT JUSTIFIED** for the current 200 ms slot regime. Four independent references agree on 4.658 slots/s (spread 0.3%), above the 4.0 ceiling; the frozen band would have tripped on 325 of 325 rec24 healthy one-minute intervals. The ceiling fits the pre-reduction 400 ms regime (2.5 slots/s nominal), not the official 200 ms regime in force since 2026-10-09 (5.0 nominal). The pilot reading of 4.671 slots/s is inside the rec24 healthy range.
- The 1.5 floor is not contradicted, but it is uncalibrated: it sits at 32% of the reference rate, so it would flag only a near-halt.
- **pilot-dq-002-native stays DATA-QUALITY FAIL** under its frozen rule. No threshold was widened, nothing was rerun, and no file of runs 001 or 002 was changed.
- Nothing here concerns LST prices, discounts, flows or trading.

## Question
- Pilot dq-002-native (recorder 2.0.1, native macOS) stopped after one state interval with `GUARD_SLOT_RATE_ANOMALY`: 280 slots over 59.945 s of monotonic time, 4.671 slots/s, above the frozen 4.0 ceiling.
- The band [1.5, 4.0] was introduced in the recorder v2 2.0.0 design (`pilot-dq-001.md`) and carried into 2.0.1. Neither pilot document cites a calibration source, and no recorded rate or official schedule was checked when it was set.

## What was read
- **rec24** (25 segments, 1,974 records; every segment sha256 verified): clock fields only. That is 379 state `getMultipleAccounts` replies (378 with a context slot; the account values are never decoded), 379 `getEpochInfo`, 24 `getRecentPerformanceSamples` and 62 `getBlockTime` replies, with local wall and monotonic receipt times.
- **pilot-dq-002-native** journal (sha256 `6bc706ee31ad…`): recorder-extracted slots, times, Date and cf-cache-status headers, the `getEpochInfo` counters, and Jupiter `contextSlot` values. No quote body was read.
- **Config check:** the journal's config hash is the canonical-JSON hash of the frozen config file (`cf0264a8…`): True.
- **Official documents** (read 2026-11-15): Solana reduced slot times (SIMD-0525), `getRecentPerformanceSamples`, `getBlockTime`, `getEpochInfo`; Python `time`; Apple `mach_absolute_time`.
- No request was made to any data provider, and every input was opened read-only.

## Time bases, kept apart
| Base | Source | Measures | Resolution and known effects |
|---|---|---|---|
| Local wall | `Date.now` (rec24), `time.time` (pilot) | civil time on the Mac | 1 ms; NTP slew (pilot: wall ran 25 ms ahead of monotonic over 60 s) |
| Local monotonic | `performance.now` (rec24), `time.monotonic` (pilot) | elapsed time while awake | sub-ms; stops while the Mac sleeps (rec24 lost 25,067 s); Python uses `mach_absolute_time` on macOS, which Apple documents as not incrementing during sleep |
| Server Date | HTTP `Date` header | the provider's civil time | 1 s, truncated: an accurate local clock shows offsets in (−1000, 0] ms |
| Chain time | `getBlockTime(slot)` | stake-weighted mean of validators' vote timestamps | 1 s; an estimate, independent of the Mac |
| Node rate | `getRecentPerformanceSamples` | slots recorded in the serving node's 60-second window | per sample; samplePeriodSecs is the node's nominal window |
| Provider slot | `getMultipleAccounts`/`getEpochInfo` (confirmed), Jupiter `contextSlot` | the slot the reply reflects | 1 slot; commitment lag and load-balanced backends differ by a few slots; `cf-cache-status: DYNAMIC` means no CDN cache |
| Official target | solana.com reduced slot times | target slot duration | 200 ms since epoch 1053 (2026-10-09), so 5.0 slots/s nominal; 400 ms before 2026-08-21, so 2.5 nominal |

## Four independent references
| Reference | Base | Slots/s |
|---|---|---|
| rec24 healthy one-minute intervals (n = 325), median | provider slot over local monotonic | 4.661 (p01 4.503, p99 4.786; range 4.318 to 5.031) |
| rec24 performance samples (n = 24), median | serving node, 60-s windows | 4.667 (range 4.567 to 4.733) |
| rec24 `getBlockTime` pairs ≥ 5 min apart (n = 53), median | chain time | 4.656 (range 4.623 to 4.693) |
| Official anchor: (slot − 454,896,000) since 2026-10-09 ~14:35Z | official schedule and local wall | 4.651 at the last rec24 sample (4.651 at the first) |

- **Agreement:** the spread is 0.3% of the median 4.659. That is 0.93 of the 5.0 nominal; slots running a little longer than target would produce this, but that was not diagnosed.
- **Long healthy runs:** 250 intervals from 05:19Z to 09:29Z at 4.660; 75 intervals from 16:22Z to 17:37Z at 4.654.
- **Epoch counters:** every `getEpochInfo` reply (n = 379) is in epoch 1087, which starts at slot 469,584,000, with 432,000 slots per epoch. This matches the official schedule: True.

## The frozen band, replayed
- On rec24's 325 healthy one-minute intervals, the frozen guard trips **325 of 325** (325 above 4.0, 0 below 1.5).
- The 4.0 ceiling sits below the slowest healthy minute (4.318). The band brackets the pre-reduction 2.5 slots/s and excludes the current 5.0 nominal.

## Pilot dq-002-native in context
- **State pair:** slots 469,834,558 to 469,834,838, 280 slots. Elapsed time: 59.944 s monotonic (guard 59.945), 59.969 s wall, 60 s by server Date (±1 s).
- **Rates:** 4.671 (monotonic), 4.669 (wall), 4.590 to 4.746 (server Date bounds). This reproduces the guard: True.
- **Against rec24:** 55% of rec24 healthy minutes were at or below 4.671, which is inside their range 4.318 to 5.031.
- **Paired `getEpochInfo`:** 0.949 s after the first state reply, it was +5 slots ahead, in epoch 1087 at slotIndex 250,563. This matches the official schedule: True. The second sample's epoch read was never sent, because the guard stopped the run.
- **Jupiter `contextSlot`** (an independent provider; 12 values over 33.1 s): 4.715 slots/s at the endpoints, 4.721 by least squares. It was ahead of the interpolated PublicNode confirmed slot by 4.0 slots (median; range 2.1 to 6.9).
- **Server Date offsets, in ms:** gt -61 to 60; jup -453 to -266; rpc -305 to -254. All are consistent with an accurate local wall clock. RPC `cf-cache-status`: DYNAMIC.
- **No boot clock** (`t0_boot_ms` null) on the native route. The wall-versus-monotonic guard is the remaining local suspend detector.

## rec24 clocks and known recording gaps
- **Wall versus chain:** wall elapsed minus chain elapsed between the receipts of the two slots of a `getBlockTime` pair. Over 31 awake pairs: median -0.009 s, range -0.817 to 0.954 s. Over 22 pairs spanning a Mac sleep: range -0.718 to 1.005 s. The wall clock kept chain time, even across sleep.
- **Monotonic versus chain:** across those sleeps, -2702 to -251 s. The browser's monotonic clock stopped while the Mac slept, losing 25,067 s in total.
- **Chain rate is unaffected by local sleep:** 4.660 for awake pairs, 4.651 for pairs spanning a sleep (medians).
- **Suspended state intervals:** 42, from about 09:29Z to 16:22Z and 17:37Z to 18:00Z. Their wall-based rate stayed 4.529 to 4.738; their monotonic-based rate was 5.3 to 637.2. These are the sleeps behind the rec24 STOP-DATA closure.
- **Provider receipt lag:** a state reply arrived 1.13 s (median; range 0.23 to 1.44 s, n = 57) after the chain time of its confirmed slot.
- **Cross-request offset:** `getEpochInfo` sent about 0.46 s after the state reply was +2 slots ahead (median). 43 of 378 were behind (minimum -21). The load-balanced provider's backends and commitment views differ by a few slots, occasionally about 20.
- **One-minute jitter:** healthy-minute slot counts minus the median rate × elapsed time: p01 -9.5, p99 7.5, extremes -22.2 to 20.6 slots.

## Secondary finding: check both time bases
- The 2.0.1 check measures Δt on the monotonic clock only, and runs when that Δt ≥ 30 s.
- rec24 scheduled samples by wall time, so a sleep shrank the monotonic Δt: only 8 of its 42 suspended intervals would have been checked. Recorder v2 schedules by monotonic time, so its state intervals stay about 60 s on that clock and the check would run.
- The 2-s wall-versus-monotonic guard fires on all 42 suspended rec24 intervals.
- The proposed rule v1 checks both bases whenever either Δt ≥ 30 s. On rec24 it would trip 0 of 325 healthy minutes and 41 of 42 suspended intervals; the remaining one is shorter than 30 s on both clocks. Its band at 60 s is 4.242 to 5.075 slots/s. This is a design check: the pilot was not used.

## Not concluded
- Whether the remaining 535 s of pilot-dq-002-native would have passed its other checks (the run stopped).
- That the provider is faulty or healthy beyond these timing fields.
- That the run was a 600-second success: pilot-dq-002-native stays DATA-QUALITY FAIL under its frozen rule.
- Anything about LST prices, discounts, flows or trading.
- Why the measured rate sits below the 5.0 nominal (slots running longer than target would explain it, but this was not diagnosed).

## Replay
```
python3 -I -B data/lst-recorder-v2-20261115/timing-diagnostic-001/timing_diagnostic_001.py --root . \
  --out data/lst-recorder-v2-20261115/timing-diagnostic-001/timing-diagnostic-001.json \
  --md data/lst-recorder-v2-20261115/timing-diagnostic-001/timing-diagnostic-001.md
```
It runs from the staging root, uses the standard library only, makes no network call and opens its inputs read-only. The rule proposal is in `../clock-coverage-calibration-rule-v1.md`.
