"""New F3: under the cash fallback the missing-hour fills are evaluated only at the 6.00% cash, and the 0% cash bound only with
missing hours paid zero. The most favourable corner (0% cash, missing hours at +A) is never evaluated, so a C8/C9 that is
false at every evaluated corner but true at (0%, +A) is reported FALSE (NOT SUPPORTED), although by the protocol's own two
rules ("a missing input must not decide it"; "missing hours must not decide it") it should be unresolved (INCOMPLETE).

World: the frozen 'pass' world, with FRED blocked (403: fallback), JitoSOL staking switched off from 2025-08-01 (flat ratio,
so the US-window return is funding only), US funding var_rate(L) and 1 hour in 12 without a published rate (coverage 91.7%,
12 h missing per day at most... here 2 per day). For each L the script reports C8 at the four corners p009 evaluates and at
the missing corner, recomputed from the frozen p009.simulate/month_rows/summarize on the same inputs. Real capture_009.py on
the frozen fake network and real p009.py analyze; synthetic data only.  usage: python3 -B -I cash_fill_corner.py WORK OUT.json"""
import json, os, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness as H
T, kt, HOUR, DAY = H.T, H.kt, H.HOUR, H.DAY
work, outp = sys.argv[1], sys.argv[2]
os.makedirs(work)
fred403 = lambda m, u, b, n: (403, b'blocked') if 'fred.stlouisfed.org' in u else None
omit = lambda t: (t // HOUR) % 12 == 5
out = {}
for L in [float(a) for a in sys.argv[3:]] or [3.0e-6, 3.5e-6, 4.0e-6, 4.5e-6]:
    tag = 'L_%.2e' % L
    w = T.base_world(tag, faults=fred403, cash_fallback=True, capture_code=3, cde_rate=T.var_rate(L), cde_omit=omit)
    cut = kt(2025, 8, 1)
    last = None
    ratio = []
    for t, v in w['ratio']:
        if t >= cut:
            last = last if last is not None else v
            v = last
        ratio.append((t, v))
    w['ratio'] = ratio
    root, pdir = T.build_root(w, work, H.COPY)
    code, exc = H.capture(w, root, pdir)
    res, o, pm = T.run_analyze(root, pdir, w)
    us = res.get('us', {})
    row = {'capture_exit': code, 'gate_B': res['gates'].get('B', {}).get('pass'), 'us_gate': us.get('gate', {}).get('pass'),
           'us_problems': us.get('gate', {}).get('problems'), 'decision': res['decision'], 'criteria': res.get('criteria')}
    if us.get('gate', {}).get('pass'):
        # rebuild the engine inputs exactly as analyze does, then evaluate C8 at the missing corner (0% cash, +A)
        sel = us['selected']
        u0 = pm.first_month_start_at_or_after(max(pm.day_key(sel['first']), pm.day_key(pm.US_FLOOR)) + 2 * DAY)
        mb = us['missing_hours_bounds']
        A = mb['rate_bound']
        cfg = json.load(open(os.path.join(pdir, T.INPUTS_NAME)))
        pb = []
        sol = pm.parse_sol(os.path.join(root, cfg['sol']['path']), pb)
        capd = os.path.join(root, cfg['capture']['dir'])
        rec1 = [json.loads(ln) for ln in open(os.path.join(capd, 'phase1-run-001', 'receipts.ndjson')) if ln.strip()]
        by = {r['id']: r for r in rec1}
        body = lambda i: open(os.path.join(capd, 'phase1-run-001', 'raw', by[i]['file']), 'rb').read()
        fills = {}
        for m in ('2023-03', '2025-10', '2026-05'):
            fills.update(pm.parse_klines(body('binance-klines-%s' % m), body('binance-klines-%s-checksum' % m), m, pb))
        obs = pm.parse_kobe([(i, body(i)) for i in by if i.startswith('kobe-')], pb)
        Tp, _, _ = pm.price_path(sol, fills, pm.T0, pm.T1, pb)
        R = pm.ratio_path(obs, Tp, pb, 'ratio')
        rec2 = [json.loads(ln) for ln in open(os.path.join(capd, 'phase2-run-001', 'receipts.ndjson')) if ln.strip()]
        bodies = [(r['id'], open(os.path.join(capd, 'phase2-run-001', 'raw', r['file']), 'rb').read()) for r in rec2 if r['status'] == 200]
        fund_c, _, _ = pm.parse_cde(bodies, sel['symbol'], u0, pm.T1, pb)
        k0 = (u0 - pm.T0) // HOUR
        TU, RU = Tp[k0:], R[k0:]
        missing = [t for t in range(u0 + HOUR, pm.T1, HOUR) if t not in fund_c]
        cash0 = {d: 0.0 for d in range(pm.T0, pm.T1, DAY)}
        cash6 = {d: 6.0 / 100.0 / 365.0 for d in range(pm.T0, pm.T1, DAY)}

        def c8(fill, cash):
            ff = dict(fund_c)
            if fill:
                ff.update({t: fill * A for t in missing})
            s = pm.simulate(TU, RU, ff, pm.COSTS['S1'])
            S = pm.summarize(s, pm.month_rows(s, cash, u0, pm.T1), u0, pm.T1)
            return {'C8': S['annualized_mean_x'] >= pm.HURDLE_ANNUAL and S['components_over_capital']['funding'] >= 0,
                    'annualized_excess': S['annualized_mean_x'], 'funding': S['components_over_capital']['funding']}
        row['missing_hours'] = len(missing)
        row['A'] = A
        row['C8_corners'] = {'6%_zero (main, evaluated)': c8(0, cash6), '0%_zero (cash bound, evaluated)': c8(0, cash0),
                             '6%_-A (evaluated)': c8(-1, cash6), '6%_+A (evaluated)': c8(1, cash6),
                             '0%_-A (not evaluated; implied)': c8(-1, cash0), '0%_+A (NOT evaluated)': c8(1, cash0)}
        row['p009_reported'] = {'C8_at_fallback': res['cash_lower_bound']['criteria_at_fallback']['C8_us_venue_hurdle_and_funding'],
                                'C8_at_0pct': res['cash_lower_bound']['criteria_at_lower_bound']['C8_us_venue_hurdle_and_funding'],
                                'C8_fill_low': mb['criteria_low']['C8_us_venue_hurdle_and_funding'],
                                'C8_fill_high': mb['criteria_high']['C8_us_venue_hurdle_and_funding'],
                                'S1_annualized_main': us['stats']['S1']['annualized_mean_x'],
                                'S1_annualized_fill_low': mb['low']['S1']['annualized_mean_x'],
                                'S1_annualized_fill_high': mb['high']['S1']['annualized_mean_x'],
                                'S1_annualized_at_0pct': res['cash_lower_bound']['us']['S1']['annualized_mean_x']}
        row['reconstruction_matches_p009'] = all(abs(a - b) < 1e-12 for a, b in (
            (row['C8_corners']['6%_zero (main, evaluated)']['annualized_excess'], us['stats']['S1']['annualized_mean_x']),
            (row['C8_corners']['6%_-A (evaluated)']['annualized_excess'], mb['low']['S1']['annualized_mean_x']),
            (row['C8_corners']['6%_+A (evaluated)']['annualized_excess'], mb['high']['S1']['annualized_mean_x']),
            (row['C8_corners']['0%_zero (cash bound, evaluated)']['annualized_excess'], res['cash_lower_bound']['us']['S1']['annualized_mean_x'])))
    out[tag] = row
    print(tag, json.dumps(row), flush=True)
    shutil.rmtree(root, ignore_errors=True)
json.dump(out, open(outp, 'x'), indent=1, sort_keys=True)
shutil.rmtree(work, ignore_errors=True)
