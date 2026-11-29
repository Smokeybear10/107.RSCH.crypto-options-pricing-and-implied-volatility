#!/usr/bin/env python3
"""Write the scoped STOP-DATA report for the 005b recording from the metadata-only audits (stdlib only).
No price, discount, target, forecast or alpha field is read or written.

usage: python3 -I write_stop_report_005b.py <study_dir> <audit_bound_1710.json> <audit_terminal.json> <final_status.json>
"""
import datetime, json, os, sys


def iso(ms): return datetime.datetime.fromtimestamp(ms / 1000, datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def main():
    study, b_fn, t_fn, s_fn = sys.argv[1:5]
    B, T, S = json.load(open(b_fn)), json.load(open(t_fn)), json.load(open(s_fn))
    s = next(x for x in S['instances'] if x['instance_id'] == 'rec24-20261115T0518Z')
    man = json.load(open(os.path.join(study, 'raw', 'rec24-20261115T0518Z', 'segments.json')))
    bq, bs, tq, ts = B['quote'], B['state'], T['quote'], T['state']
    rows = '\n'.join('| %s | %d of %d closed | %d | %d of %d (need %d) | %s |' % (
        L, v['closed_cycles_with_both_1k_legs_any_status'], bq['closed_cycles_at_horizon'], v['missing_closed_cycles'], v['generous_max_final_pairs'],
        bq['denominator_cycles_after_T_b'], bq['required_pairs'], '; '.join('%s to %s (%d cycles)' % tuple(x) for x in v['missing_runs_of_6_or_more_cycles (gap over 30 min)']) or 'none')
        for L, v in bq['per_lst'].items())
    final_rows = '\n'.join('| %s | %d of %d | %.1f%% |' % (L, v['closed_cycles_with_both_1k_legs_any_status'], tq['denominator_cycles_after_T_b'],
                                                           100 * v['closed_cycles_with_both_1k_legs_any_status'] / tq['denominator_cycles_after_T_b']) for L, v in tq['per_lst'].items())
    txt = """# Protocol 005b recording: STOP-DATA (recording failure; no outcome computed; mechanism untested)

## Decision
- **STOP-DATA.** The frozen 005b data gate became irrecoverable. This is a recording and data-completeness failure, not an economic result. No discount, flow, target, forecast or alpha quantity was computed.
- **The LST lagged-flow mechanism remains untested.** A healthy latest hour does not make the experiment complete or eligible.
- **Frozen rule (005b §Decision 1).** An LST is complete only with:
  - ≥ 90%% of scheduled post-T_b quote cycles holding a valid $1k pair;
  - no gap over 30 minutes;
  - ≥ 95%% of scheduled post-T_b state samples valid.
  - STOP-DATA applies if fewer than 2 LSTs are complete.
- **Denominators,** over (T_b = 2026-11-15T05:38:08Z, configured end %s), full and never shrunk:
  - %d quote cycles, of which %d are required;
  - %d state slots, of which %d are required.

## Corroboration (metadata only)
- **What was read.** `stop_data_audit_005b.py` reads only seq, stream, label, send/receive times, HTTP status and the schedule fields of `meta` (cycle, LST, direction, size, kind). Response bodies, URLs and amounts are discarded unread.
- **Records.** %d records in %d segments; sequence contiguous = %s.
- **Generous bound at the last live export** (horizon %s). Every remaining cycle and slot is counted as if perfect, and any cycle with both $1k legs present counts, whatever their status or timing:

| LST | cycles with both $1k legs | missing | best possible final pairs | runs of ≥ 6 missing cycles (gap > 30 min) |
|---|---|---|---|---|
%s

- **State:** %d of %d closed slots have a sample. The best possible final is %d of %d, against %d needed.
- **Why closed cycles cannot recover.** The recorder loops compute their next due time with `nextAligned(now)`. A cycle missed during suspension is skipped, never backfilled.
- **The review loop's bound,** at its 16:10:07Z prefix, was 222/221/221 pairs and 1,062 state, with bbSOL missing 55 minutes. This audit corroborates it.
  - The small differences come from counting conventions: prefix horizon, legs that arrived late in their own cycle, and in-flight allowances.
  - During the suspended period, legs arrived up to about 30 minutes after their cycle; for example, the bbSOL 10:35Z sell leg came 904 s after its buy leg. A pair-level rule therefore sees the 55-minute bbSOL gap. The generous leg-level count still finds a 6-cycle run for all three LSTs.

## Stop and archive
- **Stop:** rec24 was stopped gracefully on request at %s, reason `%s`. Its buffers were flushed into segments first. Final state was reached, with the final flush complete.
- **Configuration unchanged:** the configured end (%s) and the recorder configuration are as frozen. There was no restart, extension, backfill or denominator shrink, and no edit to frozen 005/005a/005b/005c code. Raw gaps are preserved.
- **Archive:** %d records in %d segments, exported and verified on the Mac: gzip and raw sha256, sizes, manifest, contiguous sequence. Each segment was acknowledged only after verification.
- **Final observed coverage** at the stop, over the full denominators:

| LST | cycles with both $1k legs | share of %d |
|---|---|---|
%s

- **Final state:** %d of %d slots have a sample.

## Cause and what changes
- **Cause.** The recorder lived in browser memory in a hidden pane and needed a linked Claude session to export. While the Mac slept, from 09:33Z to about 16:10Z, its timers stopped. Nothing failed closed, and the checkpoints at 11:30Z and 14:30Z could not reach the Mac.
- **Change.** Any further collection uses the file-backed recorder v2 (`data/lst-recorder-v2-20261115/`). It writes durably on the Mac as it collects, counts expected against observed samples, detects suspension and gaps, and fails closed. It first has to pass a separate 10-minute data-quality pilot. Pilot dq-001 is NOT RUN: exact DATA GATE, because no native host available from this session keeps a process alive for 10 minutes.
- **Future messages.** Scheduled checkpoints only re-verify this terminal state. The 05:25Z message must not run original 005, and no 005b/005c analysis is run on this recording for decisions.
""" % (T['end_utc'], tq['denominator_cycles_after_T_b'], tq['required_pairs'], ts['denominator_slots_after_T_b'], ts['required_valid'],
       T['records_metadata_only'], T['segments_read'], T['seq_contiguous'], B['horizon_utc'], rows,
       bs['closed_slots_with_state_record_any_status'], bs['closed_slots_at_horizon'], bs['generous_max_final_valid'], bs['denominator_slots_after_T_b'], bs['required_valid'],
       iso(s['stop_ms']), s['stop_reason'], iso(s['end_ms']), s['seq'], len(man), tq['denominator_cycles_after_T_b'], final_rows,
       ts['closed_slots_with_state_record_any_status'], ts['denominator_slots_after_T_b'])
    open(os.path.join(study, 'stop-data-report-005b.md'), 'w').write(txt)
    print('report written', len(txt))


if __name__ == '__main__':
    main()
