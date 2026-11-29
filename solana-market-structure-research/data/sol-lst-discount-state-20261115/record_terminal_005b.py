#!/usr/bin/env python3
"""Record the terminal STOP-DATA state of rec24 in recorder-status.json (stdlib only; status fields only).
Frozen 005/005a/005b/005c files, raw segments and the recorder configuration are not touched.

usage: python3 -I record_terminal_005b.py <study_dir> <final_status.json> <audit_terminal.json> <stop_report_name>
"""
import datetime, hashlib, json, os, sys


def iso(ms): return datetime.datetime.fromtimestamp(ms / 1000, datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def main():
    study, snap_fn, audit_fn, report = sys.argv[1:5]
    fn = os.path.join(study, 'recorder-status.json')
    d = json.load(open(fn)); snap = json.load(open(snap_fn)); aud = json.load(open(audit_fn))
    s = next(x for x in snap['instances'] if x['instance_id'] == 'rec24-20261115T0518Z')
    assert s['final'] and s['stopping'] and s['stop_reason'] == 'DATA_GATE_IRRECOVERABLE_005B_COVERAGE', 'recorder not in the expected terminal state'
    man = json.load(open(os.path.join(study, 'raw', 'rec24-20261115T0518Z', 'segments.json')))
    q = aud['quote']; st = aud['state']
    d['terminal_status'] = {
        'instance': 'rec24-20261115T0518Z', 'state': 'STOPPED_TERMINAL (final flush done)', 'stop_reason': s['stop_reason'], 'stop_utc': iso(s['stop_ms']),
        'configured_end_utc_unchanged': iso(s['end_ms']), 'records': s['seq'], 'segments_in_browser': s['n_segs'], 'segments_ingested_and_verified': len(man),
        'decision': 'STOP-DATA: the frozen 005b data gate became irrecoverable (recording/data-completeness failure). No outcome was computed; the LST mechanism remains untested.',
        'final_counts_full_denominators': {'quote_cycles_after_T_b': q['denominator_cycles_after_T_b'], 'required_pairs': q['required_pairs'],
                                           'pairs_observed': {L: v['closed_cycles_with_both_1k_legs_any_status'] for L, v in q['per_lst'].items()},
                                           'state_slots_after_T_b': st['denominator_slots_after_T_b'], 'required_state': st['required_valid'],
                                           'state_slots_observed': st['closed_slots_with_state_record_any_status']},
        'report': report, 'audit_sha256': hashlib.sha256(open(audit_fn, 'rb').read()).hexdigest(),
        'not_done': 'no restart, extension, backfill, denominator shrink or edit of frozen 005/005b/005c code; raw gaps preserved'}
    d['next_action'] = ('TERMINAL. rec24 is stopped (STOP-DATA). A scheduled checkpoint may only re-verify the terminal state and the archived segment hashes. '
                        'The 2026-11-16T05:25Z message must not run original 005 commands, and no 005b/005c analysis is run on this recording for decisions. '
                        'Next collection work uses the file-backed recorder v2 (data/lst-recorder-v2-20261115/).')
    d['final_message_note'] = ('TERMINAL STOP-DATA since ' + iso(s['stop_ms']) + '. The scheduled final-analysis message (2026-11-16T05:25Z) still contains the old protocol-005 '
                               'commands; its update was not approved and it is unchanged. Do not run them, and do not run final_check_005b.py --run or any analysis for decisions.')
    d['result_available'] = 'STOP-DATA (recording failure); no outcome computed; mechanism untested'
    with open(fn, 'w') as f:
        json.dump(d, f, indent=1, sort_keys=True); f.write('\n')
    print('terminal recorded', d['terminal_status']['stop_utc'], len(man), 'segments')


if __name__ == '__main__':
    main()
