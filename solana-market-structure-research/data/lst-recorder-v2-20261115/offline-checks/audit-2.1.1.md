# Offline audit: recorder, verifier and tests 2.1.1 (2026-11-15)

## Status
- **Offline engineering only.** No public API, preflight or collector request was made, and nothing was frozen, launched or scheduled.
- **No other changes:** no Git commit or push, README edit, checksum regeneration, inventory edit, Codex goal restart or original-folder restoration.
- **Inputs:**
  - Source inventory `~/.codex/context/research-sources.json` (sha256 `1a0d881c2ea707db801ced0215552aaace4ae885b364cf35d703bf3446365b92`) was loaded first and left unchanged.
  - Root's archive `offline-checks/independent-review-2.1.0/` matches its `manifest-sha256.json`: 15 files, 0 mismatches.
- **Not a PASS claim.** A passing mock suite does not show that a 600-s window works, does not show native behavior, and is not a test of alpha or income.

## Root blockers and what 2.1.1 does
| Finding | 2.1.0 | 2.1.1 |
|---|---|---|
| Missing clock source (`chain_lag_state_seq=-1`) | COMPLETED; verifier PASS with a problem listed | verifier FAIL (`1 semantic problem(s)`); the recorder also refuses to send with `INTERNAL_CLOCK_SOURCE_MISMATCH` |
| 125-s calibration fsync | COMPLETED at 728.18 s total | DATA GATE `WINDOW_IMPOSSIBLE` at `when: after durable calibration`, before t0; 0 scheduled reads |
| Denominators tampered with a valid re-chained journal | 2.1.0 verifier PASS on the same copy | FAIL: config provenance and frozen-config counts are checked, plus "scheduled tasks without any outcome" |
| Malformed body still marked valid; body/sha256 mismatch; tampered slot; wrong clock source seq; wrong clock request slot | not recomputed from raw bodies | each FAILs from a raw-body recomputation (chain still valid) |

## Related gaps found while testing (fixed in 2.1.1; not in root's list)
- **Slow tail checkpoint.** A 150-s write in the completed-task tail made the 2.1.0 recorder report COMPLETED at 724.84 s. The 2.1.1 recorder stops with `TOTAL_TIME_CAP` (total_left_s −4.84).
- **Slow final checkpoint.** A 150-s final write ending at 753.18 s still got DATA-QUALITY PASS from the 2.1.0 verifier.
  - The 2.1.1 verifier also checks `STOPPED.json` and FAILs it.
  - The recorder still reports COMPLETED, because it decided before that I/O; this is the blocking-I/O limitation.
- **Reproducing the 2.1.0 figures.** The 2.1.0 numbers above come from the same two fixtures run under recorder and verifier 2.1.0. They are recorded, but not asserted, in `same_fixtures_under_2_1_0_not_asserted` of the check `slow_tail_and_final_io_fail_total_budget`.
- **Spinning fake clock.** Sub-microsecond tail sleeps advanced the fake clock 0 ns and the test hung. A remainder ≤ 1e-6 s now counts as reached.

## Commands and results
Every run was in the study folder (`data/lst-recorder-v2-20261115`) with a fresh scratch directory outside it. The `test_*` suites use FakeWorld clocks and mocked fetchers, so nothing really sleeps and there is no network; the only socket is a loopback redirect server.

| Runtime (who ran it) | Command | Result |
|---|---|---|
| Cloud Linux container, CPython 3.10.20 (Claude) | `python3.10 -B -I test_recorder_v2_1_1.py <scratch> --out offline-checks/test-recorder-v2.1.1-cloud-py31020.json` | 63/63 pass, 76 runs; 1 skipped (`root_fixtures_fail_under_2_1_1_verifier`: archive not in the cloud) |
| Cloud Linux container, CPython 3.13.18 (Claude) | `python3.13 -B -I test_recorder_v2_1_1.py <scratch> --out offline-checks/test-recorder-v2.1.1-cloud-py31318.json` | 63/63 pass, 76 runs; same skip |
| Mac's Linux VM, CPython 3.10.12, `clock_gettime(CLOCK_MONOTONIC)` (Claude) | `python3 -B -I test_recorder_v2_1_1.py "$HOME/v211test-<epoch>" --out offline-checks/test-recorder-v2.1.1-mac-vm-py31012.json` | **64/64 pass**, 76 runs, none skipped; both root fixtures FAIL under the 2.1.1 verifier |
| Cloud 3.10.20 and 3.13.18 (Claude) | `python3.1x -B -I test_recorder_v2_1_0.py <scratch> --out <scratch file>` (unchanged 2.1.0 suite) | 53/53, 66 runs; byte-identical to the preserved `test-recorder-v2.1.0-cloud-py31020.json` / `-py31318.json` |
| Mac's Linux VM 3.10.12 (Claude) | `python3 -B -I test_recorder_v2_1_0.py "$HOME/r210vm-<epoch>" --out <VM scratch file>` | 53/53, 66 runs. Differs from the preserved VM file only in one torn-tail byte offset (24902 vs 24903), because the journal records the process ID (pid 9 here). |
| **Native macOS CPython 3.10.21** | not run by Claude | Root reported 2.1.0: 53/53 (66 runs). **Root's next item:** the native 2.1.1 suite. |

- **Repeatability.** Cloud 2.1.1 outputs are byte-identical across repeated runs.
- **Copy check.** One re-commit to the Mac first delivered stale content. The sha256 check caught it, and the files were committed again from a fresh path. The hashes below are the ones read back on the Mac.
- **Coverage limits.** The VM and the cloud containers are Linux, so they do not exercise macOS clocks or suspend behavior.

## New files (full sha256)
| File | sha256 |
|---|---|
| `lst_recorder_v2_1_1.py` | `079d1e34b7ff5e4ba7568a58d1da39d0d334fae02744a2c3d7e9d8b37df94e20` |
| `verify_run_v2_1_1.py` | `5c26439694252234ef2884a80c5ed0f0bac2b3b9f2717fb7ab7bb0e8d718e8cb` |
| `test_recorder_v2_1_1.py` | `9211c00908748a05f742f73aa86b457031e194a7a474d91d1ac6368906304242` |
| `clock-coverage-calibration-rule-v2-addendum-a.md` | `e89fe7de915f4f40666139f37032ce5625df59c593dd129b42aa5ab94883e112` |
| `pilot-dq-003-native.PROPOSED-r2.config.json` | `dc33fff23ad962f2bd7e46dd9c1cdf1d32c85c5c892f2671cd0ec266a56dd012` |
| `pilot-dq-003-native.PROPOSED-r2.md` | `315c8d8bf1a789935c486b029e86ce747a7163ba93b97970f3815dc588a57bba` |
| `offline-checks/test-recorder-v2.1.1-cloud-py31020.json` | `9ce925ad0a6f67146a253479d6ba7fd6ce6ea556468e351316e598ff491acbe5` |
| `offline-checks/test-recorder-v2.1.1-cloud-py31318.json` | `b0ed92227495f185a41b5c7c0baf7841593656f3f30e2c8bfba918b54ce517c3` |
| `offline-checks/test-recorder-v2.1.1-mac-vm-py31012.json` | `537e7287b62a16e923871fcca7e526e8f46085c43755670e6e32fcbffdb3a73b` |

- **Config change.** The r2 config differs from `pilot-dq-003-native.PROPOSED.config.json` only in `version` (2.1.1), `status` and `purpose`.
- **Constants and budgets unchanged:**
  - 8 + 52 = 60 reads;
  - 120 + 600 ≤ 720 s;
  - 5 MB in total, of which preflight ≤ 100 kB;
  - ≥ 5 GB free; study ≤ 100 MB;
  - the same sources, universe and schedule.

## Preservation
- **Study folder.** The sha256 list after this job differs from the list before it only by additions: these nine files plus this audit. Nothing was modified or removed.
- **Unchanged files include:**
  - 2.1.0 recorder, verifier and tests: `70c72296…`, `7e38f7ce…`, `f9979f59…`;
  - rule v1: `d6293411…`, `14207f92…`;
  - rule v2: `7e7b9201…`, `532e2209…`;
  - dq-003 r1: `27b6a639…`, `49f7409a…`;
  - dq-001 frozen `90755fdd…`; dq-002 frozen `09fa8d4d…`;
  - the dq-002 run's journal, STOPPED, checkpoints and RUN.lock: `6bc706ee…`, `9f41e22c…`, `ab42519d…`, `487305c2…`;
  - README `fcac079f…`.
- **Staging root.** `SHA256SUMS.txt` (2,171 entries, sha256 `0885e3e0…`) verifies with `sha256sum -c` exit 0. It was not regenerated, so the new files are not listed in it.

## Limitations
- **Blocking I/O.** One blocking call (fsync, write, statvfs or the study-size walk, DNS, TLS, or a trickled body) can overrun a budget by its own duration. The overrun is detected afterwards and the run fails.
  - No hard-kill guarantee is claimed.
  - See addendum A.
- **What the verifier recomputes.** Presence and shape rules, requests, slots, headers, clock source and lag, denominators and budgets. It does not judge price or quote semantics.
- **Source checks.** Root did the primary-source checks, and Claude did not fetch them again. They do not attest PublicNode's deployed version.
