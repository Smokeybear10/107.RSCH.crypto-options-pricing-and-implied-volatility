# Pilot dq-003-native (PROPOSED for root review; not frozen; not run)

## Status
- **This is a proposal only.** Nothing here has been frozen, launched or requested. No preflight or public API read has been made for it.
- **Before any attempt,** root reviews it. Root then freezes the exact files below by full sha256 and gives an explicit go-ahead.
- **dq-002-native stays DATA-QUALITY FAIL.** This pilot cannot rescue it, 005b or any LST hypothesis.

## Purpose
- **One 600-second DATA-QUALITY pilot** of recorder 2.1.0 under clock-coverage-calibration-rule-v2.
- **Route:** the existing native Mac route used by dq-002 (root's managed foreground session, CPython 3.10.21).
- **What it tests:** transport, timing, durability and clock calibration only. It tests no signal, return, discount target or income.

## Route, sources and limits
- **Execution:** root's managed foreground session.
  - No detach, nohup or caffeinate.
  - No power, security, account, key, permission or package change.
  - No paid or keyed source.
- **Sources:** the same four anonymous public sources as dq-002: PublicNode Solana RPC, Jupiter lite quotes, Coinbase SOL-USD ticker and GeckoTerminal pool trades.
- **RPC methods (read-only):** `getEpochInfo`, `getRecentPerformanceSamples`, `getBlockTime`, `getMultipleAccounts`.
- **Complete budget:**
  - at most 8 preflight reads plus the unchanged 52 scheduled reads, 60 in total;
  - preflight at most 120 s, collection 600 s, total at most 720 s;
  - 5,000,000 bytes, of which preflight at most 100,000;
  - at least 5,000,000,000 bytes free; study at most 100,000,000 bytes.
- **Schedule and spacing:** identical to dq-002 (endpoints, universe, sizes, DEX pools, series, deadlines, required fractions, gap limit, caps). Spacing is 1,010 ms global, 3,010 ms for Jupiter and 4,010 ms for GeckoTerminal.
- **What changes from dq-002:**
  - the recorder version (2.1.0);
  - the clock rule: the absolute band is removed, and the preflight calibration, two-base interval guard, cumulative audit and header policy are added;
  - the `budget` section.
- **Failure handling:** any redirect, non-200 status, transport, auth, rate-limit, RPC or parse error, guard, cap or preflight gate stops the run. There is no retry, resume, split run or automatic replacement.

## Files to freeze (immutable experiment files only)
| File | Role |
|---|---|
| `lst_recorder_v2_1_0.py` | recorder |
| `verify_run_v2_1_0.py` | verifier |
| `test_recorder_v2_1_0.py` | mocked tests |
| `clock-coverage-calibration-rule-v2.json` | rule constants and origins |
| `clock-coverage-calibration-rule-v2.md` | rule text |
| `pilot-dq-003-native.PROPOSED.config.json` | config, or root's reviewed copy under a new name |
| `pilot-dq-003-native.PROPOSED.md` | this protocol, or root's reviewed copy under a new name |
| `offline-checks/test-recorder-v2.1.0-*.json` | test results, plus root's native run |

- **Do not pin** any README or other living documentation.
- **Run ID:** `pilot-dq-003-native`. There must be no unfinished run in `runs/`.

## Review items before any freeze
1. **Error codes.** Verify against a primary source that `getBlockTime` reports a skipped or unavailable slot as `null` or as JSON-RPC error −32004, −32007 or −32009. Otherwise change the list in a new rule version.
2. **Cache semantics.** Verify the `cf-cache-status` values treated as cached: HIT, STALE, UPDATING, REVALIDATED.
3. **Official target.** Re-read the official slot-time page on the freeze day. If the 200 ms target changed, write a new rule version.
4. **Native tests.** Run `test_recorder_v2_1_0.py` under the native CPython 3.10.21, and record `time.get_clock_info('monotonic')` there. Without a network read, it should report `mach_absolute_time()` with no boot clock.
5. **Design fit.** Confirm that the design-fit thresholds (2%, −2 to +4 s, 25 slots or 5%) are acceptable as in-sample choices. They are not holdout-validated.

## Acceptance
**DATA-QUALITY PASS** requires all of the following:
1. `STOPPED.json` reason `COMPLETED`, with the preflight passed and recorded.
2. Every expected scheduled sample valid, with no guard and no miss.
3. The final cumulative audit PASS.
4. The full 600-s window held, and the total within 720 s.
5. `verify_run_v2_1_0.py` reports DATA-QUALITY PASS with every check true. Exit code 0 alone is not enough.
6. An independent receipt audit by root confirms:
   - deadlines;
   - hosts and methods against the allowlist;
   - no redirects;
   - the 8 + 52 read split;
   - preflight resolved slots;
   - and that no send occurred at or after 600 s.

**Other outcomes.** A preflight gate is reported as DATA GATE (preflight: reason), with no scheduled request sent. Anything else is DATA-QUALITY FAIL or DATA GATE with its exact reason. Rules are never relaxed after an observation.

**What a PASS does not establish:** 600-s hosting beyond that one run, full semantic feed coverage, native suspend behavior (unless a divergence episode actually occurs and is caught), executable fills, licensing rights, any LST mechanism, alpha or income.
