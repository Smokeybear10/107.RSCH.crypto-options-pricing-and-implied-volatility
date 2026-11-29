#!/usr/bin/env python3
"""Recount every event count and exclusion that 008-O v1.1 reports (results.json gates.B.event_counts) from the 008-M accession
table, for the null world and the planted 0.020 world (seed 801), and check the reported 008-M denominators and counts against
the stored metadata. The frozen suite checks only the primary exclusions; this also covers the comparator exclusions and the
issuer count of the primary candidates.
usage: python3 -B -I adv_008o_counts.py O_DIR M_DIR P8_DIR WORK_DIR OUT.json
"""
import importlib.util
import json
import os
import sys

odir, mdir, p8dir, work, outp = sys.argv[1:6]
os.makedirs(work)
spec = importlib.util.spec_from_file_location('to11', os.path.join(odir, 'test_p008o.py'))
to = importlib.util.module_from_spec(spec)
spec.loader.exec_module(to)
fx = to.Fx(odir, mdir, p8dir, work)
REG, ELIG = to.REG, 'ELIGIBLE_ASOF'
out = {}
for name, kw in (('null-s801', {}), ('planted_k0.020-s801', {'kappa': 0.020})):
    w = fx.clustered(name, 801)
    sim = fx.t8.simulate(801, fx.filings(w), **kw)
    root, cpath, stored, table = fx.case(name, w, sim)
    res = fx.run(root, cpath, os.path.join(work, name, 'out'))
    ec = res['gates']['B']['event_counts']
    key = to.components(table)
    want = {'primary_candidates': sum(1 for r in table if r['role'] == 'PRIMARY_PROXY_3_02' and r['availability'] == REG),
            'comparator_candidates': sum(1 for r in table if r['role'] == 'COMPARATOR_SAME_ISSUER_CANDIDATE' and r['asof_comparator'] == ELIG),
            'primary_issuers': len({key[r['ciks'].split(';')[0]] for r in table if r['role'] == 'PRIMARY_PROXY_3_02' and r['availability'] == REG})}
    ex_p, ex_c, ex_o = {}, {}, 0
    for r in table:
        if r['role'] == 'PRIMARY_PROXY_3_02' and r['availability'] != REG:
            ex_p[r['availability']] = ex_p.get(r['availability'], 0) + 1
        elif r['role'] == 'COMPARATOR_SAME_ISSUER_CANDIDATE' and r['asof_comparator'] != ELIG:
            ex_c[r['asof_comparator']] = ex_c.get(r['asof_comparator'], 0) + 1
        elif r['role'] == 'COMPARATOR_NO_EARLIER_PRIMARY_UNTIMED':
            ex_o += 1
    want['excluded'] = {'primary_not_traded_by_availability': ex_p, 'comparator_same_issuer_not_eligible': ex_c, 'comparator_other_issuer_untimed': ex_o}
    got = {k: ec[k] for k in want}
    out[name] = {'match': got == want, 'reported': got, 'recounted': want,
                 'denominators_match_stored': ec['metadata_denominators'] == stored['denominators'],
                 'counts_match_stored': ec['metadata_counts'] == stored['counts'], 'decision': res['decision']}
open(outp, 'w').write(json.dumps(out, indent=1, sort_keys=True) + '\n')
print(json.dumps({k: (v['match'], v['denominators_match_stored'], v['counts_match_stored'], v['recounted']['excluded']) for k, v in out.items()}, indent=1))
