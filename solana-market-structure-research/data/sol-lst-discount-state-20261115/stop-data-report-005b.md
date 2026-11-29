# Protocol 005b recording: STOP-DATA (recording failure; no outcome computed; mechanism untested)

## Decision
- **STOP-DATA.** The frozen 005b data gate became irrecoverable. This is a recording and data-completeness failure, not an economic result. No discount, flow, target, forecast or alpha quantity was computed.
- **The LST lagged-flow mechanism remains untested.** A healthy latest hour does not make the experiment complete or eligible.
- **Frozen rule (005b §Decision 1).** An LST is complete only with:
  - ≥ 90% of scheduled post-T_b quote cycles holding a valid $1k pair;
  - no gap over 30 minutes;
  - ≥ 95% of scheduled post-T_b state samples valid.
  - STOP-DATA applies if fewer than 2 LSTs are complete.
- **Denominators,** over (T_b = 2026-11-15T05:38:08Z, configured end 2026-11-16T05:18:29Z), full and never shrunk:
  - 284 quote cycles, of which 256 are required;
  - 1420 state slots, of which 1349 are required.

## Corroboration (metadata only)
- **What was read.** `stop_data_audit_005b.py` reads only seq, stream, label, send/receive times, HTTP status and the schedule fields of `meta` (cycle, LST, direction, size, kind). Response bodies, URLs and amounts are discarded unread.
- **Records.** 1974 records in 25 segments; sequence contiguous = True.
- **Generous bound at the last live export** (horizon 2026-11-15T17:10:10Z). Every remaining cycle and slot is counted as if perfect, and any cycle with both $1k legs present counts, whatever their status or timing:

| LST | cycles with both $1k legs | missing | best possible final pairs | runs of ≥ 6 missing cycles (gap > 30 min) |
|---|---|---|---|---|
| JitoSOL | 71 of 139 closed | 68 | 216 of 284 (need 256) | 2026-11-15T12:05:10Z to 2026-11-15T12:30:10Z (6 cycles) |
| JupSOL | 71 of 139 closed | 68 | 216 of 284 (need 256) | 2026-11-15T12:05:10Z to 2026-11-15T12:30:10Z (6 cycles) |
| bbSOL | 71 of 139 closed | 68 | 216 of 284 (need 256) | 2026-11-15T12:05:10Z to 2026-11-15T12:30:10Z (6 cycles) |

- **State:** 323 of 692 closed slots have a sample. The best possible final is 1051 of 1420, against 1349 needed.
- **Why closed cycles cannot recover.** The recorder loops compute their next due time with `nextAligned(now)`. A cycle missed during suspension is skipped, never backfilled.
- **The review loop's bound,** at its 16:10:07Z prefix, was 222/221/221 pairs and 1,062 state, with bbSOL missing 55 minutes. This audit corroborates it.
  - The small differences come from counting conventions: prefix horizon, legs that arrived late in their own cycle, and in-flight allowances.
  - During the suspended period, legs arrived up to about 30 minutes after their cycle; for example, the bbSOL 10:35Z sell leg came 904 s after its buy leg. A pair-level rule therefore sees the 55-minute bbSOL gap. The generous leg-level count still finds a 6-cycle run for all three LSTs.

## Stop and archive
- **Stop:** rec24 was stopped gracefully on request at 2026-11-15T18:01:03Z, reason `DATA_GATE_IRRECOVERABLE_005B_COVERAGE`. Its buffers were flushed into segments first. Final state was reached, with the final flush complete.
- **Configuration unchanged:** the configured end (2026-11-16T05:18:29Z) and the recorder configuration are as frozen. There was no restart, extension, backfill or denominator shrink, and no edit to frozen 005/005a/005b/005c code. Raw gaps are preserved.
- **Archive:** 1974 records in 25 segments, exported and verified on the Mac: gzip and raw sha256, sizes, manifest, contiguous sequence. Each segment was acknowledged only after verification.
- **Final observed coverage** at the stop, over the full denominators:

| LST | cycles with both $1k legs | share of 284 |
|---|---|---|
| JitoSOL | 80 of 284 | 28.2% |
| JupSOL | 80 of 284 | 28.2% |
| bbSOL | 80 of 284 | 28.2% |

- **Final state:** 359 of 1420 slots have a sample.

## Cause and what changes
- **Cause.** The recorder lived in browser memory in a hidden pane and needed a linked Claude session to export. While the Mac slept, from 09:33Z to about 16:10Z, its timers stopped. Nothing failed closed, and the checkpoints at 11:30Z and 14:30Z could not reach the Mac.
- **Change.** Any further collection uses the file-backed recorder v2 (`data/lst-recorder-v2-20261115/`). It writes durably on the Mac as it collects, counts expected against observed samples, detects suspension and gaps, and fails closed. It first has to pass a separate 10-minute data-quality pilot. Pilot dq-001 is NOT RUN: exact DATA GATE, because no native host available from this session keeps a process alive for 10 minutes.
- **Future messages.** Scheduled checkpoints only re-verify this terminal state. The 05:25Z message must not run original 005, and no 005b/005c analysis is run on this recording for decisions.
