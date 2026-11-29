# LST recorder v2 (file-backed; version 2.0.0)
This is a new, versioned folder in the staging root. Nothing older was changed, and the missing original project folder was not recreated.

## Why
rec24 (protocol 005) kept its data in browser memory and needed a linked Claude session to export it. While the Mac slept, its timers stopped. Scheduled samples disappeared silently (its loops skip to the next future slot), and nothing failed closed. Its 005b window was closed as STOP-DATA, documented in the LST study folder.

## What v2 does
- **Plain process.** It runs as a Python 3.10+ standard-library process and writes directly into this folder. It does not depend on browser memory or a linked session.
- **Journal.** Each receipt, miss, guard event and checkpoint is appended to a hash-chained NDJSON journal and fsync'd before the next request.
  - Files are created exclusively and only appended. They are never renamed, truncated or deleted.
  - A crash leaves at most one torn final line, which the verifier reports and never repairs.
- **Expected-sample accounting.** Every scheduled sample has a start deadline. One that cannot start in time is recorded as MISSED and never backfilled. Expected-versus-observed counts are kept per unit: state sample, ticker, $1k/$10k quote pair, DEX poll, clock read.
- **Guards:**
  - stall;
  - monotonic-versus-wall divergence;
  - boot-versus-monotonic divergence (suspend);
  - a clock going backward;
  - a server Date offset jump;
  - a Solana slot-rate anomaly, which also catches a host pause where the guest clocks freeze;
  - global and per-stream request spacing;
  - caps on requests, bytes, free disk, study size and wall time.
  - It stops (fails closed) on any HTTP 429 or non-200, fetch, JSON-RPC or parse error, any cap or guard, or as soon as required coverage or the gap limit can no longer be met.
- **Duplicate starts are refused** when:
  - another process holds the advisory study lock (if the filesystem supports `flock`);
  - an earlier run has no `STOPPED.json` (crashed or still live);
  - the run directory already exists.
  - A crashed run can be admitted again only after `verify_run_v2.py --close-crashed` records its findings.

## Files
- `lst_recorder_v2.py`: the recorder.
- `verify_run_v2.py`: offline verifier. It checks the chain, sequence, torn tail and hashes, and recomputes counts, spacing, caps and data quality.
- `test_recorder_v2.py`: offline mocked tests (no network). Scenarios:
  - a normal run;
  - 429, fetch, RPC and 500 stops;
  - a wall jump, suspend, stall, frozen-clock VM pause and wall going backward;
  - a stale slot and a late (missed) sample;
  - request, byte, disk, study-size and wall caps;
  - a partial-write crash and its closure;
  - duplicate starts, and reuse of a finished run id.
- `pilot-dq-001.md`, `pilot-dq-001.config.json`, `pilot-dq-001.frozen`: the one 10-minute data-quality pilot.
- `runs/<run_id>/`: run outputs (`RUN.lock`, `journal-NNN.ndjson`, `checkpoints.ndjson`, `STOPPED.json`). Only `runs/pilot-dq-002-native/` exists (see the update below).
- `offline-checks/`: test and integration results (Mac VM Python 3.10.12; cloud Python 3.10).
- `fs-probe-001/`: the staging-mount filesystem probe, left in place because deletion is off.
- `pilot-dq-001-result.md`, `pilot-dq-001-native-host-check.json`: the pilot was NOT RUN. Exact DATA GATE: this session has no native host that keeps a process alive 10 minutes.

## Update: 2.0.1, native pilot dq-002 and timing diagnostic 001
- `lst_recorder_v2_0_1.py`, `test_recorder_v2_0_1.py`: version 2.0.1, made by root and an independent code agent. It fixes stale send deadlines after fsync/checkpoint and hidden urllib redirects. 34/34 offline checks pass under native CPython 3.10.21 (`offline-2.0.1-preflight.json`).
- `native-route-lifetime-preflight-001.json`: root's managed foreground session (CPython 3.10.21, Darwin arm64) kept a network-free process alive for 210.037 s.
- `pilot-dq-002-native.md`, `.config.json`, `.frozen`, `runs/pilot-dq-002-native/`, `pilot-dq-002-native-result.md`, `-verifier.json`, `-independent-acceptance.json`: one live attempt. **DATA-QUALITY FAIL** after 65.118 s on `GUARD_SLOT_RATE_ANOMALY` (4.671 slots/s against the frozen 4.0 maximum); 18 reads, all HTTP 200.
- `timing-diagnostic-001/`: a read-only replay of recorded clock fields, with no data-provider request. The absolute band [1.5, 4.0] is **not justified**: four cross-checks (most sharing PublicNode or chain history, so not independent sources) agree on 4.658 slots/s under the official 200 ms slots (5.0 nominal), and the band trips all 325 healthy rec24 minutes.
- `clock-coverage-calibration-rule-v1.md`, `.json`: **PROPOSED** per-run calibration, a two-base interval guard and an elapsed-time audit. Not implemented or frozen; it authorizes no run.
- The 2.0.0 and 2.0.1 configs stay unchanged but must not be reused for collection: their absolute band trips on every healthy minute.

## Update: recorder 2.1.0, rule v2 and proposed dq-003 (offline only; not reviewed, frozen or run)
- `clock-coverage-calibration-rule-v2.md`, `.json`: **PROPOSED** corrected rule; v1 is preserved unchanged.
  - The epoch check is epoch-counter consistency only. The 200 ms target is a pinned operating assumption.
  - Complete budget: 8 preflight + 52 scheduled = 60 reads; 120 + 600 = 720 s; 5 MB.
  - Each block-time point may use one alternative, for listed null or skipped cases only.
  - Every threshold carries its calibration origin; several are design fit on exposed rec24 data.
- `lst_recorder_v2_1_0.py`, `verify_run_v2_1_0.py`, `test_recorder_v2_1_0.py`: minimal new versions under new filenames; 2.0.0 and 2.0.1 are unchanged.
- `offline-checks/test-recorder-v2.1.0-cloud-py31020.json`, `-cloud-py31318.json`, `-mac-vm-py31012.json`: 53/53 mocked checks over 66 recorder runs, no public request, no real sleep.
- `pilot-dq-003-native.PROPOSED.md`, `.config.json`: a reviewable proposed pilot with the unchanged dq-002 schedule. Not frozen; no preflight or request made.
- `pilot-dq-001-freeze-provenance-note.md`: 8/9 dq-001 pins match, because this living README changed after the freeze. Nothing was restored or rewritten.
- Wording corrections for timing diagnostic 001 (its files are unchanged):
  - its 0/325 and 41/42 replays are design fit on exposed rec24 data, not validation;
  - its "suspended" intervals are clock-divergence intervals, not confirmed OS sleep;
  - `cf-cache-status: DYNAMIC` rules out the Cloudflare edge cache only.

## Commands
```
python3 -I test_recorder_v2.py <scratch dir outside this folder> --out <results.json>
python3 -I lst_recorder_v2.py --config pilot-dq-001.config.json --study-dir . --run-id pilot-dq-001
python3 -I verify_run_v2.py runs/pilot-dq-001 --out verify-pilot-dq-001.json
python3 -I -B timing-diagnostic-001/timing_diagnostic_001.py --root ../.. --out /tmp/td1.json --md /tmp/td1.md   # read-only replay
python3 -I -B test_recorder_v2_1_0.py <scratch dir outside this folder> --out <results.json>   # 2.1.0 mocked tests
python3 -I verify_run_v2_1_0.py runs/<run_id> --out <report.json>   # 2.1.0 offline verifier
```
Public, no-key reads only. No wallet, keys, signatures, orders, accounts or paid services. A data-quality PASS validates collection only, never an LST hypothesis.
