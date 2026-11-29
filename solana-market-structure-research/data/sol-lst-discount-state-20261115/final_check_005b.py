#!/usr/bin/env python3
"""Entry point for the final protocol 005b run (stdlib only).

usage:
  python3 -I final_check_005b.py <study_dir>                 verify freezes, print the exact final commands (read-only)
  python3 -I final_check_005b.py <study_dir> --run           after the recorder's end: run both implementations and compare
  python3 -I final_check_005b.py --compare <analysis.json> <replay.json>   compare two outputs (used for fixture tests)
T_b always comes from protocol-005b.frozen; analysis_005b.py itself does not enforce it, so never call it with another value.
"""
import datetime, gzip, hashlib, json, math, os, subprocess, sys

INST = 'rec24-20261115T0518Z'
FREEZES = ['protocol-005-analysis.frozen', 'protocol-005b.frozen', 'protocol-005b-analysis.frozen', 'protocol-005c.frozen']


def sha(p):
    with open(p, 'rb') as f: return hashlib.sha256(f.read()).hexdigest()


def verify(study):
    checked = {}; tb = None
    for fz in FREEZES:
        path = os.path.join(study, fz)
        if not os.path.exists(path): raise SystemExit('missing freeze file ' + fz)
        for line in open(path):
            p = line.split()
            if len(p) == 2 and len(p[0]) == 64: name, want = p[1], p[0]
            elif len(p) == 3 and p[1] == 'sha256': name, want = p[0], p[2]
            else:
                if p and p[0] == 'T_b' and fz == 'protocol-005b.frozen': tb = p[1]
                continue
            got = sha(os.path.join(study, name)); checked[fz + ':' + name] = got == want
            if got != want: raise SystemExit('HASH MISMATCH %s (%s)' % (name, fz))
    if not tb: raise SystemExit('T_b not found in protocol-005b.frozen')
    return tb, checked


def end_ms(study):
    with gzip.open(os.path.join(study, 'raw', INST, 'seg-0000.ndjson.gz'), 'rt') as f:
        for line in f:
            r = json.loads(line)
            if r['stream'] == 'cfg' and r['label'] == 'config': return json.loads(r['text'])['cfg']['end_ms']
    raise SystemExit('config record not found')


def close(x, y, tol=1e-8):
    if x is None or y is None: return x is y
    if isinstance(x, bool) or isinstance(y, bool): return x == y
    if isinstance(x, (int, float)) and isinstance(y, (int, float)): return math.isclose(x, y, rel_tol=tol, abs_tol=tol)
    return x == y


def compare(a, r):
    rows = []
    for s, ca in a['completeness'].items():
        cr = r['completeness'][s]
        rows += [('quote_frac ' + s, ca['quote_frac'], cr['quote_cycles'] / cr['scheduled'] if cr['scheduled'] else 0), ('max_gap ' + s, ca['max_gap_min'], cr['max_gap_min']),
                 ('state_frac ' + s, ca['state_frac'], cr['state_valid'] / cr['state_scheduled'] if cr['state_scheduled'] else 0), ('complete ' + s, ca['complete'], cr['complete'])]
    rows.append(('complete_lsts', a['complete_lsts'], r['complete_lsts']))
    for s, e in a['economic_relevance'].items():
        for z in ('1k', '10k'):
            rows += [('p90 %s %s' % (s, z), e[z]['p90_abs_move_bps'], r['economic_relevance'][s][z]['p90_abs_move_bps']),
                     ('median_rt %s %s' % (s, z), e[z]['median_rt_bps'], r['economic_relevance'][s][z]['median_rt_bps'])]
    rows += [('stop_econ', a['stop_econ'], r['stop_econ']), ('episodes', a['episodes']['independent'], r['episodes']['independent']),
             ('episodes_per_lst', a['episodes']['per_lst'], r['episodes']['per_lst'])]
    ea, er = a['evaluation']['disc_1k_60m'], r['evaluation_disc_1k_60m'] or {}
    h_a, h_r = ea.get('IR_halves') or [None, None], er.get('IR_halves') or [None, None]
    c_a, c_r = ea.get('ci95_mean_d') or [None, None], er.get('ci95_mean_d_descriptive') or [None, None]
    rows += [('n_eval', ea.get('n_eval'), er.get('n_eval')), ('IR', ea.get('IR'), er.get('IR')), ('IR_half1', h_a[0], h_r[0]), ('IR_half2', h_a[1], h_r[1]),
             ('CI_lo', c_a[0], c_r[0]), ('CI_hi', c_a[1], c_r[1]), ('complete_blocks', ea.get('complete_blocks'), er.get('complete_blocks'))]
    for s, v in (ea.get('IR_per_lst') or {}).items(): rows.append(('IR_' + s, v, (er.get('IR_per_lst') or {}).get(s)))
    fa, fr = a['evaluation']['flow_60m'], r['evaluation_flow_60m'] or {}
    rows += [('flow_n', fa.get('n_eval'), fr.get('n_eval')), ('flow_IR', fa.get('IR'), fr.get('IR')),
             ('top_decile_econ', a['econ_top_decile_pred_minus_cost_bps'], r['econ_top_decile_pred_minus_cost_bps']), ('decision', a['decision'], r['decision_005b'])]
    bad = [(k, x, y) for k, x, y in rows if not close(x, y)]
    return {'fields': len(rows), 'mismatches': bad, 'decision_005b': a['decision'], 'qualifier_005c': r.get('qualifier_005c'),
            'sensitivity_005c': (r.get('evaluation_disc_1k_60m') or {}).get('sensitivity_005c')}


def main():
    a = sys.argv
    if a[1] == '--compare':
        print(json.dumps(compare(json.load(open(a[2])), json.load(open(a[3]))), indent=1, default=str)); return
    study = a[1]
    tb, checked = verify(study)
    end = end_ms(study)
    cmds = [[sys.executable, '-I', 'analysis_005b.py', '.', INST, '--tb', tb, '--out', 'analysis-005b-output.json'],
            [sys.executable, '-I', 'replay_005b.py', '.', INST, '--out', 'replay-005b-output.json']]
    info = {'hashes_verified': len(checked), 'all_ok': all(checked.values()), 'T_b': tb,
            'recorder_scheduled_end_utc': datetime.datetime.fromtimestamp(end / 1000, datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
            'final_commands_run_in_study_dir': [' '.join(['python3'] + c[1:]) for c in cmds]}
    if '--run' not in a:
        print(json.dumps(info, indent=1)); return
    now = datetime.datetime.now(datetime.timezone.utc).timestamp() * 1000
    if now < end + 10 * 60000: raise SystemExit('refused: recorder window not over (end + 10 min)')
    man = json.load(open(os.path.join(study, 'raw', INST, 'segments.json')))
    last = max(v['t_to'] for v in man.values())
    info['ingested_through_utc'] = datetime.datetime.fromtimestamp(last / 1000, datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    if last < end - 5 * 60000:
        info['warning'] = 'ingested data end more than 5 min before the scheduled end; recorder gaps or a missing final export must be reported'
    for c in cmds:
        res = subprocess.run(c, cwd=study, capture_output=True, text=True)
        if res.returncode != 0: raise SystemExit('command failed: %s\n%s' % (' '.join(c), res.stderr[-2000:]))
    cmp_ = compare(json.load(open(os.path.join(study, 'analysis-005b-output.json'))), json.load(open(os.path.join(study, 'replay-005b-output.json'))))
    info['comparison'] = cmp_
    with open(os.path.join(study, 'final-compare-005b.json'), 'w') as f: json.dump(info, f, indent=1, default=str); f.write('\n')
    print(json.dumps(info, indent=1, default=str))


if __name__ == '__main__':
    main()
