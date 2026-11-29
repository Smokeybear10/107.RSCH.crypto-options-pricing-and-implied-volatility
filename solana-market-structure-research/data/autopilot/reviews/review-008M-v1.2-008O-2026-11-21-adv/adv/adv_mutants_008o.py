#!/usr/bin/env python3
"""Extra mutants of p008o.py run against the frozen test_p008o.py (same harness rule as mutate_p008o.py: killed when a check fails
or the suite errors). Probes for test gaps in criteria the suite does not replay.
usage: python3 -B -I adv_mutants_008o.py O_DIR M_DIR P8_DIR WORK_DIR OUT.json JOBS
"""
import concurrent.futures
import hashlib
import json
import os
import shutil
import subprocess
import sys

odir, mdir, p8dir, work, outp, jobs = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5], int(sys.argv[6])
os.makedirs(work)
MUT = [
    ('c9_always_passes', "C9 'not one issuer' always true",
     [("""         'C9_not_one_issuer': tri(ok['benchmark'], lambda: S['mean_e_without_top_issuer'] is not None and S['mean_e_without_top_issuer'] > 0
                                  and S['ci_e_without_top_issuer']['lo95'] is not None and S['ci_e_without_top_issuer']['lo95'] > 0)}""",
       """         'C9_not_one_issuer': tri(ok['benchmark'], lambda: True)}""")]),
    ('c5_bootstrap_comparator_side_not_resampled', 'C5 interval: comparator mean held at its sample value in every replicate',
     [("""            reps.append(a / na - b / nb)""", """            reps.append(a / na - math.fsum(sq) / max(1, sum(cq)))""")]),
    ('comparator_minimum_5', 'C5 needs 5 resolved comparator trades instead of 10', [("COMPARATOR_MIN = 10", "COMPARATOR_MIN = 5")]),
    ('c3_interval_on_gross_returns', "C3's bootstrap interval computed on gross r instead of net S1",
     [("""'ci_net_S1': boot_ci(pm, n1, months, draws)""", """'ci_net_S1': boot_ci(pm, r, months, draws)""")]),
    ('comparator_cash_legs_one_day_long', 'comparator cash replay holds 15 days instead of 14',
     [("""            'comparator': ([(i, i + HOLD) for i in Q], not un_q),""", """            'comparator': ([(i, i + HOLD + 1) for i in Q], not un_q),""")]),
    ('c9_interval_on_all_trades', "C9's interval computed on all trades, not those without the top issuer",
     [("""'ci_e_without_top_issuer': boot_ci([mo for mo, _ in keep], [v for _, v in keep], months, draws)""",
       """'ci_e_without_top_issuer': boot_ci(pm, e, months, draws)""")]),
]


def sha(p):
    return hashlib.sha256(open(p, 'rb').read()).hexdigest()


def one(m):
    name, what, edits = m
    pd = os.path.join(work, name, 'protocol')
    os.makedirs(pd)
    src = open(os.path.join(odir, 'p008o.py')).read()
    for old, new in edits:
        if src.count(old) != 1:
            return {'name': name, 'applied': False}
        src = src.replace(old, new)
    open(os.path.join(pd, 'p008o.py'), 'w').write(src)
    for f in ('protocol-008O-inputs.json', 'test_p008o.py'):
        shutil.copyfile(os.path.join(odir, f), os.path.join(pd, f))
    res = os.path.join(work, name, 'tests.json')
    p = subprocess.run([sys.executable, '-B', '-I', os.path.join(pd, 'test_p008o.py'), '--protocol-dir', pd, '--m-dir', mdir, '--p008-dir', p8dir,
                        '--work', os.path.join(work, name, 'work'), '--out', res], capture_output=True, text=True, timeout=1800)
    if p.returncode != 0 or not os.path.exists(res):
        return {'name': name, 'what': what, 'applied': True, 'killed': True, 'how': 'suite error', 'tail': p.stderr[-300:]}
    r = json.load(open(res))
    return {'name': name, 'what': what, 'applied': True, 'killed': not r['all_pass'], 'mutant_sha256': sha(os.path.join(pd, 'p008o.py')),
            'failed_checks': sorted(k for k, v in r['checks'].items() if v.get('pass') is False),
            'tally': {k: (v['supported'], v['incomplete'], v['not_supported']) for k, v in r['power_size_tally'].items()}}


with concurrent.futures.ThreadPoolExecutor(max_workers=jobs) as ex:
    out = list(ex.map(one, MUT))
open(outp, 'w').write(json.dumps(out, indent=1, sort_keys=True) + '\n')
for m in out:
    print(m['name'], 'killed=%s' % m.get('killed'), m.get('failed_checks'), m.get('tally'))
