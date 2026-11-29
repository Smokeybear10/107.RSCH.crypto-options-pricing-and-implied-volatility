"""v1.5 F1 as kept in v1.6: does the stated reason for not running the readings on a FAILED sign/unit check hold?
section 12: "a failed check can mean the published rate is smaller than the true one, which the readings (all at most x1 in size)
would not cover". That applies to a failure on the low side (level ratio or slope below 0.5). It does not apply to a failure
on the high side (ratio above 2) or of the sign (negative ratio): there every alternative the check points to (a smaller or
sign-flipped rate) lies inside the five readings.
This script runs, for small-premium worlds with a constant snapshot bias (the frozen fixture's 'noisy' mark mode with the noise
set to 0 plus the bias; v1.6's own world us_low_biased is the +5.8e-7 case), (a) the frozen v1.6 p009.py, and (b) a reviewer
variant (a copy in this folder, never the frozen file) in which a failed check is not a gate problem and C8/C9 are evaluated
under the five readings plus, when the level ratio is positive, the factor 1/ratio (the reading the section-12 reason worries
about). It reports C8 under each reading. Real capture_009.py on the frozen fake network. Synthetic only.
usage: python3 -B -I failed_check_readings.py WORK OUT.json"""
import contextlib, io, json, os, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness as H
T = H.T
work, outp = sys.argv[1], sys.argv[2]
os.makedirs(work)
src = open(os.path.join(H.COPY, 'p009.py')).read()
edits = [
    ("        up += pprob\n", "        up += [p_ for p_ in pprob if 'sign or unit check failed' not in p_]\n"),
    ("            if pchk['verdict'] == 'unverifiable':\n                us_read = {}\n                for fac, rtag in US_READINGS[1:]:",
     "            if pchk['verdict'] in ('unverifiable', 'failed'):\n                us_read = {}\n                extra = ((1.0 / pchk['level_ratio'], 'x1/ratio'),) if pchk['verdict'] == 'failed' and (pchk['level_ratio'] or 0) > 0 else ()\n"
     "                for fac, rtag in US_READINGS[1:] + extra:"),
]
alt = src
for a, b in edits:
    assert alt.count(a) == 1, a
    alt = alt.replace(a, b)
altdir = os.path.join(work, 'alt_proto')
os.makedirs(altdir)
for fn in ('capture_009.py', 'capture-plan-009.json'):
    shutil.copyfile(os.path.join(H.COPY, fn), os.path.join(altdir, fn))
open(os.path.join(altdir, 'p009.py'), 'w').write(alt)
N0, SN0 = T.NOISE, T.snap_noise
out = {}
for L, b in ((5e-7, 5.8e-7), (5e-7, 1.6e-6), (5e-7, -4e-7), (5e-7, -8e-7), (1.5e-6, 1.6e-6), (1.5e-6, -8e-7), (4e-6, 4e-6), (4e-6, 8e-6)):
    row = {'mean_premium_bp': round(L * 24e4, 3), 'bias_bp': round(b * 24e4, 3)}
    for label, proto in (('frozen', H.COPY), ('reviewer_variant', altdir)):
        T.NOISE, T.snap_noise = 0.0, (lambda bb: (lambda t: SN0(t) * 0 + bb))(b)
        try:
            w = T.base_world('fcr_%s_%g_%g' % (label, L, b), cde_rate=T.var_rate(L), cde_mode='noisy')
            root, pdir = T.build_root(w, work, proto)
            with contextlib.redirect_stdout(io.StringIO()):
                T.run_capture(w, root, pdir)
                res, _, _ = T.run_analyze(root, pdir, w)
        finally:
            T.NOISE, T.snap_noise = N0, SN0
        pc = res['us'].get('premium_checks') or {}
        rd = (res['us'].get('readings') or {}).get('criteria') or {}
        row[label] = {'verdict': pc.get('verdict'), 'level_ratio': pc.get('level_ratio'), 'us_gate': res['us']['gate']['pass'],
                      'C8_published': (res['us'].get('stats') or {}).get('S1', {}).get('annualized_mean_x'),
                      'C8_by_reading': {k: v['C8_us_venue_hurdle_and_funding'] for k, v in rd.items() if '_fill_' not in k},
                      'decision': res['decision'][:110]}
        shutil.rmtree(root, ignore_errors=True)
    out['L%.1e_b%+.1e' % (L, b)] = row
    print(json.dumps({k: (v if not isinstance(v, dict) else {kk: vv for kk, vv in v.items()}) for k, v in row.items()}), flush=True)
H.dump(out, outp)
shutil.rmtree(work, ignore_errors=True)
