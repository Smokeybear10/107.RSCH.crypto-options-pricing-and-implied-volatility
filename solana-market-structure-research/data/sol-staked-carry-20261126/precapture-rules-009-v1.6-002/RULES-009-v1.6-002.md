# Pre-capture rules for protocol 009 v1.6, addendum 002 (binding; written before any 009 data request)

Written 2026-11-26 after the operator's native fixture run and before any request to a 009 data host. It amends one step of `precapture-rules-009-v1.6-001/RULES-009-v1.6-001.md` (sha256 `f5a4d1ad2607c1f39c68d4d4d949383a2bcb66144c9a4a3d2e7f240ce9f50995`), which stays unchanged. It changes no frozen file and no decision rule of `protocol-009-v1.6/` (list `93dda52b…`).

## What happened
- The native fixture run on the operator's Mac (CPython 3.13.5, macOS arm64) passed every check (1102/1102) but gave the cases digest `883b643d0af67a0b59cb0029d2c17f1665f305a60c06cd51b34d36b9adb6eb17`, not the frozen `d2f04ec1…`. Rule 001 R1 step 2 stopped the sequence there, as written: nothing was captured. Record: `handoff-009-v1.6-native-001/synthetic-tests-009-v1.6-native.json` (sha256 `01ba3be79f863bd7…`).
- Only 6 of the 112 worlds differ: the six where the FRED CSV is not retrieved (`fred_blocked`, `fred_blocked_flip`, `fred_blocked_no_marks`, `fred_blocked_no_marks_negative`, `fred_blocked_us_negative`, `fred_html`). In each, the decision, every criterion and every displayed number are identical; only the world's `numbers_sha256` differs.
- A diagnostic native run of two of them (`handoff-009-v1.6-native-001/diag-fallback/`, record sha256 `8c0319e3187da17a…`) reproduced the Mac values exactly and showed that, apart from capture timestamps and the hashes that follow from them, the one value that differs is the descriptive `primary.S0.sd_x`: `0.0006607771593783097` in the container and `0.0006607771593783096` on the Mac, 1 unit in the last place.
- CPython 3.13.5 on Linux reproduces the frozen value, so the cause is the platform's floating-point library, not the interpreter version or the code. The only library call on that path is `x ** 2` (C `pow`); `math.fsum` and `math.sqrt` are correctly rounded on both. `sd_x` enters no criterion. The other `** 2` use is in the US sign/unit check, where a 1-ulp difference could matter only at an exact threshold tie.

## Amendment to rule 001 R1 step 2
Step 2 now passes when the native run passes every check (1102) and its digest is either the frozen `d2f04ec1…` or the Mac-native `883b643d…` recorded above, provided the only worlds that differ from the frozen record are the six listed and their decisions and criteria are identical. Both conditions hold for the record above, so the sequence continues with step 3, the capture. Every other step of rule 001 is unchanged: the two `analyze` runs are both native on the same Mac and must match each other byte for byte except `run-info.json`.

## For the report (adds to rule 001 R3)
The report states that numbers computed on the operator's Mac can differ from a Linux replay in the last digit, through the platform's `pow`, and that the decision is taken from the native runs.
