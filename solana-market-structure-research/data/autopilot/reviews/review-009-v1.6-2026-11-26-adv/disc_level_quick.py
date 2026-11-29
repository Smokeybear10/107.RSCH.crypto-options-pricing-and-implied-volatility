"""Quick look at the level_one_sided discriminating world on the frozen code and the mutant (also run inside
reviewer_mutants_v16.py). usage: python3 -B -I disc_level_quick.py WORK OUT.json"""
import contextlib, io, json, os, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness as H
T = H.T
work, outp = sys.argv[1], sys.argv[2]
os.makedirs(work)
old = "            if se == 0 or abs(mx / se) >= PREM_LEVEL_T_MIN:"
new = "            if se == 0 or mx / se >= PREM_LEVEL_T_MIN:"
out = {}
for L in (-6e-6, -3e-6):
    for label, mut in (('frozen', False), ('mutant', True)):
        proto = os.path.join(work, 'proto-%s' % label)
        if not os.path.isdir(proto):
            os.makedirs(proto)
            for fn in ('p009.py', 'capture_009.py', 'capture-plan-009.json'):
                shutil.copyfile(os.path.join(H.COPY, fn), os.path.join(proto, fn))
            if mut:
                src = open(os.path.join(H.COPY, 'p009.py')).read()
                assert src.count(old) == 1
                open(os.path.join(proto, 'p009.py'), 'w').write(src.replace(old, new))
        w = T.base_world('dl-%s-%g' % (label, L), cde_rate=T.var_rate(L), cde_mode='noisy')
        root, pdir = T.build_root(w, work, proto)
        with contextlib.redirect_stdout(io.StringIO()):
            T.run_capture(w, root, pdir)
            res, _, _ = T.run_analyze(root, pdir, w)
        pc = res['us']['premium_checks']
        rd = (res['us'].get('readings') or {}).get('criteria') or {}
        row = {'verdict': pc['verdict'], 'corr': pc['corr'], 'level_t': pc['level_t'], 'level_ratio': pc['level_ratio'],
               'C8': res['criteria']['C8_us_venue_hurdle_and_funding'], 'decision': res['decision'][:150],
               'readings_C8_true': sorted(k for k, v in rd.items() if v['C8_us_venue_hurdle_and_funding'] is True)}
        out['%s_L%g' % (label, L)] = row
        print(label, L, json.dumps(row), flush=True)
        shutil.rmtree(root, ignore_errors=True)
H.dump(out, outp)
shutil.rmtree(work, ignore_errors=True)
