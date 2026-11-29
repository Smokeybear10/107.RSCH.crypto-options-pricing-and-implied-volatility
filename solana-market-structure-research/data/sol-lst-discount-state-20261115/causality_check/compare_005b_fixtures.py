import json, sys, math
def close(x, y, tol=1e-8):
    if x is None or y is None: return x is y
    if isinstance(x, bool) or isinstance(y, bool): return x == y
    if isinstance(x, (int, float)) and isinstance(y, (int, float)): return math.isclose(x, y, rel_tol=tol, abs_tol=tol)
    return x == y
def cmp(a, r):
    out = []
    for s in a['completeness']:
        ca, cr = a['completeness'][s], r['completeness'][s]
        out += [('quote_frac ' + s, ca['quote_frac'], cr['quote_cycles'] / cr['scheduled'] if cr['scheduled'] else 0),
                ('max_gap ' + s, ca['max_gap_min'], cr['max_gap_min']), ('state_frac ' + s, ca['state_frac'], cr['state_valid'] / cr['state_scheduled']),
                ('complete ' + s, ca['complete'], cr['complete'])]
    out.append(('complete_lsts', a['complete_lsts'], r['complete_lsts']))
    for s, e in a['economic_relevance'].items():
        for sz in ('1k', '10k'):
            out += [('p90 %s %s' % (s, sz), e[sz]['p90_abs_move_bps'], r['economic_relevance'][s][sz]['p90_abs_move_bps']),
                    ('median_rt %s %s' % (s, sz), e[sz]['median_rt_bps'], r['economic_relevance'][s][sz]['median_rt_bps'])]
    out += [('stop_econ', a['stop_econ'], r['stop_econ']), ('episodes', a['episodes']['independent'], r['episodes']['independent']),
            ('episodes_per_lst', a['episodes']['per_lst'], r['episodes']['per_lst'])]
    ea, er = a['evaluation']['disc_1k_60m'], r['evaluation_disc_1k_60m'] or {}
    out += [('n_eval', ea.get('n_eval'), er.get('n_eval')), ('IR', ea.get('IR'), er.get('IR')),
            ('IR_half1', (ea.get('IR_halves') or [None, None])[0], (er.get('IR_halves') or [None, None])[0]),
            ('IR_half2', (ea.get('IR_halves') or [None, None])[1], (er.get('IR_halves') or [None, None])[1]),
            ('CI_lo', (ea.get('ci95_mean_d') or [None])[0], (er.get('ci95_mean_d_descriptive') or [None])[0]),
            ('CI_hi', (ea.get('ci95_mean_d') or [None, None])[1], (er.get('ci95_mean_d_descriptive') or [None, None])[1]),
            ('complete_blocks', ea.get('complete_blocks'), er.get('complete_blocks'))]
    for s, v in (ea.get('IR_per_lst') or {}).items(): out.append(('IR_' + s, v, (er.get('IR_per_lst') or {}).get(s)))
    fa, fr = a['evaluation']['flow_60m'], r['evaluation_flow_60m'] or {}
    out += [('flow_n', fa.get('n_eval'), fr.get('n_eval')), ('flow_IR', fa.get('IR'), fr.get('IR')),
            ('top_decile_econ', a['econ_top_decile_pred_minus_cost_bps'], r['econ_top_decile_pred_minus_cost_bps']), ('decision', a['decision'], r['decision_005b'])]
    bad = [(k, x, y) for k, x, y in out if not close(x, y)]
    return len(out), bad
for inst in sys.argv[1:]:
    a = json.load(open('trap/cmp-%s-a.json' % inst)); r = json.load(open('trap/cmp-%s-r.json' % inst))
    n, bad = cmp(a, r)
    ev = r['evaluation_disc_1k_60m'] or {}
    print(inst.ljust(18), 'fields', n, 'mismatches', len(bad), '| decision', a['decision'], '| IR', None if ev.get('IR') is None else round(ev['IR'], 3),
          '| 005c', {k: (round(v, 3) if isinstance(v, float) else v) for k, v in (ev.get('sensitivity_005c') or {}).items() if k in ('hours', 'IR_thin', 'dependence_robust')},
          '| complete', r['complete_lsts'], '| adm', r['availability']['admissible_inputs'])
    for b in bad[:8]: print('   MISMATCH', b)
