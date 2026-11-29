#!/usr/bin/env python3
"""Protocol 005 pilot gates (section 12). Data-quality only: no discount, move or flow value is printed.

usage: python3 -I pilot_check_005.py <study_dir> <pilot_instance> --dup-refused yes|no --export-verified yes|no
"""
import importlib.util, json, os, sys

here = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location('a005', os.path.join(here, 'analysis_005.py'))
A = importlib.util.module_from_spec(spec); spec.loader.exec_module(A)


def arg(name):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else None


def main():
    study, inst = sys.argv[1], sys.argv[2]
    recs, cfg, sizes = A.load(study, inst)
    st, sa = A.states(recs, cfg)
    sched_state = A.scheduled_marks(cfg['start_ms'], cfg['end_ms'], cfg['state_period_ms'], cfg['state_offset_ms'])
    sched_q = A.scheduled_marks(cfg['start_ms'], cfg['end_ms'], cfg['quote_period_ms'], cfg['quote_offset_ms'])
    sa['scheduled'] = len(sched_state)
    checks_fail = sa['owner_mismatch'] + sa['mint_or_program_mismatch'] + sa['reserve_mismatch'] + sa['supply_mismatch'] + sa['decode_error'] + sa['slot_not_increasing']
    P1 = sa['valid'] >= 0.95 * len(sched_state) and checks_fail == 0
    jup = [r for r in recs if r['stream'] == 'jup']
    valid_q = 0
    for r in jup:
        j = A.jparse(r)
        try:
            if j and int(j['outAmount']) > 0 and str(j['inAmount']) == str(r['meta']['amount']) and j.get('contextSlot') is not None: valid_q += 1
        except Exception:
            pass
    sends = sorted(r['send_ms'] for r in jup)
    min_gap = min((b - a for a, b in zip(sends, sends[1:])), default=None)
    n429 = sum(1 for r in recs if r['status'] == 429)
    sched_quotes = 12 * len(sched_q)
    P2 = sched_quotes > 0 and valid_q >= 0.95 * sched_quotes and n429 == 0 and min_gap is not None and min_gap >= 3000
    gt = [r for r in recs if r['stream'] == 'gt']
    gt_ok = sum(1 for r in gt if (A.jparse(r) or {}).get('data') is not None)
    P3 = len(gt) > 0 and gt_ok == len(gt)
    st_by_slot = {s['slot']: s['t'] for s in st}
    offs = []
    for r in recs:
        if r['label'] == 'clock_blocktime':
            j = A.jparse(r)
            if j and j.get('result') and r['meta']['slot'] in st_by_slot:
                offs.append(abs(st_by_slot[r['meta']['slot']] - 1000 * j['result']))
    P4 = len(offs) >= 1 and A.median(offs) <= 30000
    P5 = arg('--dup-refused') == 'yes'
    P6 = arg('--export-verified') == 'yes'
    dur_h = (cfg['end_ms'] - cfg['start_ms']) / A.H_MS
    def avg_bytes(label_pred):
        xs = [r['bytes'] for r in recs if label_pred(r)]
        return (sum(xs) / len(xs)) if xs else 0
    proj = {
        'rpc_requests': 2 * 1440 + 2 * 144 + 48, 'rpc_cap': 4800,
        'jup_requests': 12 * 288, 'jup_cap': 3700, 'cb_requests': 288, 'cb_cap': 320, 'gt_requests': 5 * 13, 'gt_cap': 90,
        'bytes_24h': 1440 * (avg_bytes(lambda r: r['label'] == 'state_gma') + avg_bytes(lambda r: r['label'] == 'state_epoch'))
                     + 3456 * avg_bytes(lambda r: r['stream'] == 'jup') + 288 * avg_bytes(lambda r: r['stream'] == 'cb')
                     + 65 * avg_bytes(lambda r: r['stream'] == 'gt') + 192 * 200,
        'bytes_cap': 150e6,
    }
    fails = sum(1 for r in recs if r['status'] != 200 or r['err'])
    proj['pilot_failed_requests'] = fails
    proj['pilot_records'] = len(recs)
    P7 = proj['bytes_24h'] <= proj['bytes_cap'] and proj['rpc_requests'] <= proj['rpc_cap'] and proj['jup_requests'] <= proj['jup_cap']
    pairs, qa, routes = A.quotes(recs, cfg, sizes, st)
    bad_units = sum(1 for p in pairs.values() if abs(p['bid']) >= 500 or abs(p['ask']) >= 500)
    P8 = len(pairs) > 0 and bad_units == 0
    out = {'instance': inst, 'duration_h': dur_h, 'records': len(recs),
           'P1_state': {'pass': P1, 'audit': sa, 'self_check_failures': checks_fail},
           'P2_quotes': {'pass': P2, 'valid': valid_q, 'scheduled': sched_quotes, 'http429_all_streams': n429, 'min_jup_gap_ms': min_gap},
           'P3_dex': {'pass': P3, 'polls': len(gt), 'parsed': gt_ok},
           'P4_clock': {'pass': P4, 'n': len(offs), 'median_abs_offset_ms': A.median(offs) if offs else None},
           'P5_duplicate_refused': {'pass': P5}, 'P6_export_verified': {'pass': P6},
           'P7_projection': {'pass': P7, 'projection': proj},
           'P8_unit_sanity': {'pass': P8, 'pairs_checked': len(pairs), 'pairs_out_of_bounds': bad_units},
           'core_pass': all([P1, P2, P4, P5, P6, P7, P8]), 'dex_stream_kept': P3}
    print(json.dumps(out, indent=1, sort_keys=True))


if __name__ == '__main__':
    main()
