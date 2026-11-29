# Pilot dq-001 freeze: provenance qualification

## Status of the pins
- **8 of 9 pins in `pilot-dq-001.frozen` match.** It was frozen 2026-11-15T18:09:39Z. Claude re-checked the pins on 2026-11-15 after 19:40Z, and root reported the same result.
- **The mismatch is the folder `README.md`, which is living documentation.**
  - The freeze pinned `f685df84b30bb349385c0a6ea776298f39b63a1f5f1e02b1bbc56a187d8e6cd9`.
  - It first changed at 2026-11-15T19:21:21Z, when Claude added the timing-diagnostic notes. At that point its hash was `9cee44b36f11f0adbcb7991562a028c5153c7a33c9b2fa88b57428b3e47c5f26`.
  - Later documentation edits change it again, and the freeze pins none of those versions.
- **The other eight pins match:**
  - protocol `pilot-dq-001.md` and config `pilot-dq-001.config.json`;
  - code `lst_recorder_v2.py`, `verify_run_v2.py` and `integration_localhost_v2.py`;
  - tests `test_recorder_v2.py`;
  - offline results `offline-checks/container-py310-offline-tests.json` and `offline-checks/container-py310-localhost-integration.json`.
- **dq-001 never ran.** It made 0 public requests and remains NOT RUN, DATA GATE.

## What was not done
- Neither the old README nor `pilot-dq-001.frozen` was restored or rewritten to force a hash match.
- No other 001 or 002 file was changed.
- Do not claim that all nine dq-001 artifacts are unchanged.

## Rule for future freezes
- Pin immutable experiment files only: code, tests, verifier, config, protocol, rule files and test results.
- Never pin READMEs or other living documentation.
- The proposed dq-003 freeze list follows this rule.
