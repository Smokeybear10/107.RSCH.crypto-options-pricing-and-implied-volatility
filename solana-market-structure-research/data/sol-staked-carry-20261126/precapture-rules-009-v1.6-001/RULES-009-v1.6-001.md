# Pre-capture rules for protocol 009 v1.6 (binding; written before any 009 data request)

Written 2026-11-26 after the fresh-agent review of v1.6 returned PASS WITH NOTES (`autopilot/reviews/review-009-v1.6-2026-11-26.md`), and before any request to a 009 data host. They change no frozen file and no decision rule of `protocol-009-v1.6/` (list `93dda52b38eb013ae68c47100b78d456291a7109fc7c9dccd52fae3ddf14fce0`). They fix the order of the operator steps, what the report must state, and the later confirmation window. Paths are relative to `$HOME/sol-research-staging-20261115/data`; the operator is named by role.

## R1. Operator sequence (attended, once)
1. Check the frozen list on the Mac: `shasum -a 256 -c protocol-009-v1.6.sha256` in `sol-staked-carry-20261126/protocol-009-v1.6/` must print OK for every file, and the list's own sha256 must be `93dda52b…`.
2. Run the frozen fixtures natively with the operator's CPython (the quant-platform venv, 3.13): all checks must pass (1102) with the cases digest `d2f04ec1c2f659c9933a29f3186f8849d56566074f3998e45903b69183b62668`. A different digest or a failed check stops here; nothing is captured.
3. Run `capture_009.py` once, in Terminal, attended. It is never repeated: a second capture of v1.6 is not allowed, whatever the first one gave.
4. The operator pastes the printed `capture_record_sha256` into the chat. Root records it in `autopilot/runs.ndjson` at once, before any analysis. Only the first printed pin is valid.
5. `p009.py analyze` runs twice natively, each into a new folder, with `--record-pin` (the chat pin) and `--list-pin 93dda52b…`. The two outputs must match byte for byte except `run-info.json`; otherwise nothing is reported as a result.

## R2. The later confirmation window (review N5)
Phase 2 saves US funding for dates through 2026-11-04, so the saved bodies hold about 94–96 window-external hours after 2026-11-01. Any later confirmation window on the US venue therefore starts no earlier than **2026-11-06 00:00 UTC**, and it is frozen separately before its own data are captured. Nobody opens, prints or summarizes the Phase-2 bodies beyond what `p009.py analyze` writes.

## R3. What the report must state
- Every number in `results.json` that the decision rests on, with the decision and every named cause; nothing in 009 is retuned (§11).
- The sign/unit verdict. If it is `failed`, whether the level ratio is below 0.5 (a published rate possibly smaller than the true one) or not (review N1: then every documented alternative lies inside the readings, and INCOMPLETE is the protocol's policy, not a missing reading).
- If the verdict is `unverifiable` and the captured `funding_interval_minutes` is an integer other than 60, a NOT SUPPORTED is labelled "under the documented hourly unit": the readings do not cover a ×60/k rate (review N3).
- The number of hours without a US funding event. More than about 81 (61 closure hours plus about 20 maintenance hours) is reported as possible lost hours, bounded only by the fill (review N2: an undocumented page cap of 84–94 events).
- The capture's exit code and, for Phase 2, the count of answers by kind.

## R4. After the result
- PROVISIONALLY SUPPORTED is not alpha and allows no capital: §11's live checks and a separately frozen later window come first.
- NOT SUPPORTED or INCOMPLETE is final for 009. There is no v1.7 after the data have been seen. The next step is the WORKFLOW's Queue 2: the honest "no edge found" summary and a question to the operator before anything new.
