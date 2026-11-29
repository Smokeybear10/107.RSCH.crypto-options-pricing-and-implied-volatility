"""The v1.1 reviewer's full-pipeline demonstrations (review009v11/demos/worlds_demo.py: F1 tail, F2 units, F3 FRED, F4 time cap)
re-run against the frozen v1.2 capture_009.py and p009.py (synthetic data only), plus the v1.2 caps at the edge of their budgets.
usage: python3 -B -I rerun_v11_worlds.py WORK OUT.json [demo,demo]"""
import json, math, os, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness as H
T, kt, HOUR, DAY = H.T, H.kt, H.HOUR, H.DAY
work, outp = sys.argv[1], sys.argv[2]
only = set(sys.argv[3].split(',')) if len(sys.argv) > 3 else None
os.makedirs(work)
results = {}
KEYS = ('world', 'capture_exit', 'capture_exception', 'gate_A', 'gate_B', 'us_gate', 'us_coverage', 'us_phase2_stopped', 'us_beta',
        'us_level_ratio', 'us_S1_annualized_excess', 'primary_S1_annualized_excess', 'cash_source', 'decision')


def keep(tag, summ, root):
    s = {k: summ[k] for k in KEYS}
    s['us_problems'] = (summ['us_problems'] or [])[:3]
    results.setdefault(tag, []).append(s)
    print(json.dumps(s), flush=True)
    shutil.rmtree(root, ignore_errors=True)


wiggle = lambda t: 0.000002 * (((t // HOUR) % 5) - 2) / 2.0

if not only or 'fred' in only:          # v1.1 F3
    us6 = lambda t: 0.000006 + wiggle(t)
    fred403 = lambda m, u, b, n: (403, b'blocked') if 'fred.stlouisfed.org' in u else None
    keep('F3_fred_fallback', *H.world('A1_fred_ok', work, cde_rate=us6))
    keep('F3_fred_fallback', *H.world('A2_fred_403', work, cde_rate=us6, faults=fred403))

if not only or 'tail' in only:          # v1.1 F1
    TAIL = kt(2026, 10, 3)
    tail_rate = lambda t: (0.000006 + wiggle(t)) if t < TAIL else -0.00004 + wiggle(t)

    def slow(sec):
        def wrap(net, clock):
            def call(method, url, body, timeout, max_bytes):
                if '/rest/funding-rate' in url:
                    clock[0] += sec
                return net(method, url, body, timeout, max_bytes)
            return call
        return wrap

    def ctrl_c_at(k):
        n = [0]
        def wrap(net, clock):
            def call(method, url, body, timeout, max_bytes):
                if '/rest/funding-rate' in url:
                    n[0] += 1
                    if n[0] == k:
                        raise KeyboardInterrupt()
                return net(method, url, body, timeout, max_bytes)
            return call
        return wrap
    keep('F1_truncated_phase2', *H.world('B1_complete', work, cde_rate=tail_rate))
    keep('F1_truncated_phase2', *H.world('B2_slow_gateway_3.6s', work, cde_rate=tail_rate, net_wrap=slow(3.6)))
    keep('F1_truncated_phase2', *H.world('B2b_slow_gateway_8.5s_time_cap', work, cde_rate=tail_rate, net_wrap=slow(8.5)))
    keep('F1_truncated_phase2', *H.world('B3_ctrl_c_at_412', work, cde_rate=tail_rate, net_wrap=ctrl_c_at(412)))

if not only or 'units' in only:         # v1.1 F2
    orig, ob = T.session_events, T.base_world

    def noisy_events(w, date):
        """The v1.1 demo's events: marks are a noisy snapshot of the premium behind the true rate (noise sd 2.8e-6 in
        premium/24 units), and the reported rate is cde_mult x the true rate."""
        out = orig(w, date)
        d0 = kt(*(int(x) for x in date.split('-')))
        res = []
        for t, e in zip(range(d0 - 2 * HOUR, d0 + 22 * HOUR, HOUR), out):
            r = float('%.10f' % w['cde_rate'](t))
            rnd = T.mul32(t // HOUR)
            u1, u2 = max(rnd(), 1e-12), rnd()
            gg = math.sqrt(-2 * math.log(u1)) * math.cos(2 * math.pi * u2)
            s = w['close'].get(t - HOUR, 50.0)
            res.append(dict(e, funding_rate='%.12f' % (r * w['cde_mult']), future_mark_price='%.8f' % (s * (1.0 + 24.0 * r + 24.0 * 2.8e-6 * gg)),
                            spot_mark_price='%.8f' % s))
        return res

    def bw(name, **kw):
        m = kw.pop('cde_mult', 1)
        w = ob(name, **kw)
        w['cde_mult'] = m
        return w
    T.session_events, T.base_world = noisy_events, bw
    true_low = lambda t: 0.000001 + wiggle(t)          # true US funding about 0.9 %/yr: C8 should be false
    for mult in (1, 12):
        keep('F2_wrong_units', *H.world('C_noisy_marks_reported_x%d' % mult, work, cde_rate=true_low, cde_mult=mult))
    T.base_world, T.session_events = ob, orig

if not only or 'timecap' in only:       # v1.1 F4, and the v1.2 Phase-1 cap at the edge of its retry budget
    def timeouts(windows, twice=False):
        seen = {}
        def wrap(net, clock):
            def call(method, url, body, timeout, max_bytes):
                if 'jitosol_sol_ratio' in url:
                    st = json.loads(body)['range_filter']['start']
                    k = (kt(*(int(x) for x in st[:10].split('-'))) - kt(2022, 10, 17)) // (15 * DAY)
                    if k in windows and seen.get(k, 0) < (2 if twice else 1):
                        seen[k] = seen.get(k, 0) + 1
                        clock[0] += 60.0
                        return None, {}, b'', 'TimeoutError: timed out'
                return net(method, url, body, timeout, max_bytes)
            return call
        return wrap
    keep('F4_phase1_time_cap', *H.world('D2_8_recovered_timeouts', work, net_wrap=timeouts(set(range(10, 90, 10)))))
    keep('F4_phase1_time_cap', *H.world('D3_30_recovered_timeouts', work, net_wrap=timeouts(set(range(3, 93, 3)))))

json.dump(results, open(outp, 'x'), indent=1, sort_keys=True, default=str)
shutil.rmtree(work, ignore_errors=True)
