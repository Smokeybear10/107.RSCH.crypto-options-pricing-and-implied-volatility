"""Reviewer mutants for 009 v1.5. Both change only how the readings of an unverifiable rate enter merge_bounds(), so they are
inert in every world without readings (readings exist only when the sign/unit verdict is 'unverifiable'). They are therefore
scored with the frozen mutate_p009.score() (unit tests, then fixture worlds until a check fails) restricted to the frozen worlds
that have readings (us_no_marks, fred_blocked_no_marks, us_low_noisy, no_funding_drift), which is equivalent to the full run.
Then each mutant is run on one discriminating world the frozen suite lacks: US funding published negative with no marks
(var_rate(-1.25e-5), cde_mode no_marks): C8 is false as published and true sign-flipped, so the frozen code gives INCOMPLETE
(the reading decides C8) and a correct mutant-killing world would see NOT SUPPORTED.
  reading_false_kept            a criterion false under the published reading stays false, whatever the other readings give
  reading_lower_cash_not_merged under the cash fallback the readings at 0% cash are computed and reported but not merged
                                (its discriminating world adds the FRED fallback)
usage: python3 -B -I reviewer_mutants_v15.py WORK OUT.json"""
import contextlib, importlib.util, io, json, os, shutil, sys
COPY = '/home/claude/work/review009v15/copy'
spec = importlib.util.spec_from_file_location('mutate_frozen_v15', os.path.join(COPY, 'mutate_p009.py'))
M = importlib.util.module_from_spec(spec); spec.loader.exec_module(M)
work, outp = sys.argv[1], sys.argv[2]
os.makedirs(work)
T = M.tests(COPY)
READING_WORLDS = ['us_no_marks', 'fred_blocked_no_marks', 'us_low_noisy', 'no_funding_drift']
_all = T.worlds
T.worlds = lambda: [w for w in _all() if w['name'] in READING_WORLDS]
M.GROUPS = [[n] for n in READING_WORLDS]
MUTANTS = [
    ('reading_false_kept', "                if V[k] != C[k]:\n                    out[k] = None",
     "                if V[k] != C[k] and not (src == 'reading' and C[k] is False):\n                    out[k] = None"),
    ('reading_lower_cash_not_merged', "        variants['reading'] = [rc[tag] for tag in sorted(rc)]",
     "        variants['reading'] = [rc[tag] for tag in sorted(rc) if not tag.endswith('_at_lower_cash')]"),
]
fred403 = lambda m, u, b, n: (403, b'blocked') if 'fred.stlouisfed.org' in u else None
out = []
for name, old, new in MUTANTS:
    e = M.score((COPY, os.path.join(work, 'score'), 'p009', name, old, new, 'p009.py'))
    # the discriminating world, on the frozen code and on the mutant
    disc = {}
    for label, src_new in (('frozen', None), ('mutant', new)):
        proto = os.path.join(work, 'proto-%s-%s' % (name, label))
        os.makedirs(proto)
        for fn in ('p009.py', 'capture_009.py', 'capture-plan-009.json'):
            shutil.copyfile(os.path.join(COPY, fn), os.path.join(proto, fn))
        if src_new:
            src = open(os.path.join(COPY, 'p009.py')).read()
            assert src.count(old) == 1
            open(os.path.join(proto, 'p009.py'), 'w').write(src.replace(old, new))
        kw = dict(cde_rate=T.var_rate(-1.25e-5), cde_mode='no_marks')
        if name == 'reading_lower_cash_not_merged':
            # C8 false at x1 at both cash levels, false at x-1 at 6%, true at x-1 only at 0% cash: a small negative level
            kw = dict(cde_rate=T.var_rate(-4.5e-6), cde_mode='no_marks', faults=fred403, cash_fallback=True, capture_code=3)
        w = T.base_world('disc-%s-%s' % (name, label), **kw)
        root, pdir = T.build_root(w, os.path.join(work, 'disc'), proto)
        with contextlib.redirect_stdout(io.StringIO()):
            T.run_capture(w, root, pdir)
            res, _, _ = T.run_analyze(root, pdir, w)
        rd = (res['us'].get('readings') or {}).get('criteria') or {}
        disc[label] = {'decision': res['decision'][:150], 'C8': res['criteria']['C8_us_venue_hurdle_and_funding'],
                       'C9': res['criteria']['C9_us_10k_contracts'], 'unresolved_by': res.get('unresolved_by'),
                       'readings_C8_true': sorted(k for k, v in rd.items() if v['C8_us_venue_hurdle_and_funding'] is True)}
        shutil.rmtree(root, ignore_errors=True)
    e['discriminating_world'] = disc
    print(json.dumps(e), flush=True)
    out.append(e)
json.dump(out, open(outp, 'x'), indent=1)
shutil.rmtree(work, ignore_errors=True)
