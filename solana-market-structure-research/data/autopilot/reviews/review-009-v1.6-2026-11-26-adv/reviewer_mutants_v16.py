"""Reviewer mutants for 009 v1.6, scored with the frozen mutate_p009.score() (unit tests, then every fixture world in groups until
a check fails), on the byte-identical copy of the frozen folder. Synthetic only.
  reading_false_kept, reading_lower_cash_not_merged   the v1.5 reviewer's two mutants (now in the frozen mutant list): re-scored
  level_one_sided    the level check is informative only for a positive mean premium (abs() dropped). With a negative US premium
                     under snapshot noise too heavy for the daily regression, the frozen code verifies the rate (level ratio ~1)
                     and decides C8 false (NOT SUPPORTED); the mutant calls the check unverifiable, the x-1 reading makes C8 true,
                     and the result is INCOMPLETE. No frozen world or unit test has a negative mean premium with only the level
                     check informative (every level-only unit series is positive; us_negative has exact marks).
Then the discriminating world for level_one_sided: US funding var_rate(-6e-6) (a negative premium of -1.4 bp), the fixture's noisy
marks (+-6 bp per snapshot), run on the frozen p009.py and on the mutant.
usage: python3 -B -I reviewer_mutants_v16.py WORK OUT.json [mutant ...]"""
import contextlib, importlib.util, io, json, os, shutil, sys, time
COPY = '/home/claude/work/review009v16/copy'
spec = importlib.util.spec_from_file_location('mutate_frozen_v16', os.path.join(COPY, 'mutate_p009.py'))
M = importlib.util.module_from_spec(spec); spec.loader.exec_module(M)
work, outp = sys.argv[1], sys.argv[2]
only = set(sys.argv[3:])
os.makedirs(work)
T = M.tests(COPY)
frozen = {n: (o, nw) for n, o, nw in M.P_MUTANTS}
MUTANTS = [
    ('reading_false_kept',) + frozen['reading_false_kept'],
    ('reading_lower_cash_not_merged',) + frozen['reading_lower_cash_not_merged'],
    ('level_one_sided', "            if se == 0 or abs(mx / se) >= PREM_LEVEL_T_MIN:", "            if se == 0 or mx / se >= PREM_LEVEL_T_MIN:"),
]
out = []
for name, old, new in MUTANTS:
    if only and name not in only:
        continue
    t0 = time.time()
    e = M.score((COPY, os.path.join(work, 'score'), 'p009', name, old, new, 'p009.py'))
    e['seconds'] = round(time.time() - t0, 1)
    if name == 'level_one_sided':
        disc = {}
        for label, src_new in (('frozen', None), ('mutant', new)):
            proto = os.path.join(work, 'proto-%s' % label)
            os.makedirs(proto)
            for fn in ('p009.py', 'capture_009.py', 'capture-plan-009.json'):
                shutil.copyfile(os.path.join(COPY, fn), os.path.join(proto, fn))
            if src_new:
                src = open(os.path.join(COPY, 'p009.py')).read()
                assert src.count(old) == 1
                open(os.path.join(proto, 'p009.py'), 'w').write(src.replace(old, new))
            w = T.base_world('disc-level-%s' % label, cde_rate=T.var_rate(-6e-6), cde_mode='noisy')
            root, pdir = T.build_root(w, os.path.join(work, 'disc'), proto)
            with contextlib.redirect_stdout(io.StringIO()):
                T.run_capture(w, root, pdir)
                res, _, _ = T.run_analyze(root, pdir, w)
            pc = res['us']['premium_checks']
            rd = (res['us'].get('readings') or {}).get('criteria') or {}
            disc[label] = {'verdict': pc['verdict'], 'corr': pc['corr'], 'level_t': pc['level_t'], 'level_ratio': pc['level_ratio'],
                           'C8': res['criteria']['C8_us_venue_hurdle_and_funding'], 'decision': res['decision'][:160],
                           'readings_C8_true': sorted(k for k, v in rd.items() if v['C8_us_venue_hurdle_and_funding'] is True)}
            shutil.rmtree(root, ignore_errors=True)
        e['discriminating_world'] = disc
    print(json.dumps(e), flush=True)
    out.append(e)
json.dump(out, open(outp, 'x'), indent=1)
shutil.rmtree(work, ignore_errors=True)
