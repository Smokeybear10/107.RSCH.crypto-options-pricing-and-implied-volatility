# Pilot dq-003-native, revision 2 (PROPOSED for root review; not frozen; not run)

## Status
- **Supersedes the first proposal.** This revision replaces `pilot-dq-003-native.PROPOSED.md` and `.config.json` as the proposal; those files are kept unchanged.
- **Proposal only.** Nothing was frozen, launched or requested, and no preflight or public API read was made.
- **Before any attempt,** root reviews the 2.1.1 artifacts. Root then freezes the exact files below by full sha256 and gives an explicit go-ahead.
- **dq-002-native stays DATA-QUALITY FAIL.** This pilot cannot rescue it, 005b or any LST hypothesis.

## What changed from the first proposal
- **Software:** recorder, verifier and tests are now 2.1.1. They fix root's two review blockers; see `clock-coverage-calibration-rule-v2-addendum-a.md`.
- **Verification:** the verifier must be given the frozen config, and any semantic problem fails the run.
- **Config:** `pilot-dq-003-native.PROPOSED-r2.config.json` differs from the first proposed config only in `version` (2.1.1), `status` and `purpose`.

## Unchanged
- **Route:** root's managed foreground session on the existing native Mac route (CPython 3.10.21).
  - No detach, nohup, caffeinate, power, security, account, key, permission or package change.
- **Sources:** the same four anonymous public sources: PublicNode Solana RPC, Jupiter lite quotes, Coinbase SOL-USD ticker and GeckoTerminal pool trades.
- **RPC methods (read-only):** `getEpochInfo`, `getRecentPerformanceSamples`, `getBlockTime`, `getMultipleAccounts`.
- **Budget:**
  - 8 preflight + 52 scheduled = 60 reads;
  - preflight ≤ 120 s, collection 600 s, total ≤ 720 s;
  - 5 MB, of which preflight ≤ 100 kB;
  - ≥ 5 GB free; study ≤ 100 MB.
- **Schedule, spacing and caps:** identical to dq-002, as are the endpoints, universe, sizes and DEX pools.
- **Rule v2 constants:** unchanged and not retuned.
- **Failure handling:** fail closed. No retry, resume, split run or automatic replacement.

## Files to freeze (immutable experiment files only)
| File | Role |
|---|---|
| `lst_recorder_v2_1_1.py` | recorder |
| `verify_run_v2_1_1.py` | verifier (run with `--config` of the frozen config) |
| `test_recorder_v2_1_1.py` | mocked tests: 53 carried-over checks plus 11 targeted checks |
| `clock-coverage-calibration-rule-v2.json`, `.md` | rule constants and text (unchanged) |
| `clock-coverage-calibration-rule-v2-addendum-a.md` | implementation corrections and source provenance |
| `pilot-dq-003-native.PROPOSED-r2.config.json` | config, or root's reviewed copy under a new name |
| `pilot-dq-003-native.PROPOSED-r2.md` | this protocol, or root's reviewed copy under a new name |
| `offline-checks/test-recorder-v2.1.1-*.json`, `offline-checks/audit-2.1.1.md` | test results and audit, plus root's native run |

- **Do not pin** any README or other living documentation.
- **Run ID:** `pilot-dq-003-native`. There must be no unfinished run in `runs/`.

## Remaining review items for root
1. **Native tests.** Run `test_recorder_v2_1_1.py` under the native CPython 3.10.21, where root's archive makes the fixture-replay check run. Record `time.get_clock_info('monotonic')` there.
2. **Verifier and fixtures.** Review the new recomputation and gating in `verify_run_v2_1_1.py`, and the targeted fixtures.
3. **Blocking I/O.** Accept, or bound with an external supervisor, the documented blocking-I/O limitation; no hard-kill guarantee is claimed.
4. **Official target.** Re-read the official slot-time page on the freeze day.

## Acceptance
**DATA-QUALITY PASS** requires all of the following:
1. `STOPPED.json` reason `COMPLETED`, with the preflight passed and recorded.
2. Every expected scheduled sample valid, with no guard and no miss.
3. The final cumulative audit PASS.
4. The full 600-s window held; total ≤ 720 s, with `total_over_budget_s` = 0 in both the stop record and `STOPPED.json`.
5. `verify_run_v2_1_1.py <run> --config <frozen config>` reports DATA-QUALITY PASS, with every check true and an empty `problems` list.
6. An independent receipt audit by root confirms:
   - deadlines;
   - hosts and methods;
   - no redirects;
   - the 8 + 52 read split;
   - preflight resolved slots;
   - and that no send occurred at or after 600 s.

**Other outcomes.** A preflight gate is reported as DATA GATE (preflight: reason), with no scheduled request sent. Anything else is DATA-QUALITY FAIL or DATA GATE with its exact reason. Rules are never relaxed after an observation.

**What a PASS does not establish:** 600-s hosting beyond that run, full semantic feed coverage, native suspend behavior, executable fills, licensing rights, any LST mechanism, alpha or income.
