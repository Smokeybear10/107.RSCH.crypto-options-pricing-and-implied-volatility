"""Full-pipeline demos (real capture_009.py on the frozen fake network + real p009.py analyze; synthetic data only).
usage: python3 -B -I worlds_demo.py WORK_DIR OUT.json [demo,demo]"""
import json, math, os, shutil, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness as H
T, kt, HOUR, DAY = H.T, H.kt, H.HOUR, H.DAY
work, outp = sys.argv[1], sys.argv[2]
only = set(sys.argv[3].split(',')) if len(sys.argv) > 3 else None
os.makedirs(work)
results = {}


def keep(tag, summ, root):
    results.setdefault(tag, []).append(summ)
    print(json.dumps({k: summ[k] for k in ('world', 'capture_exit', 'capture_exception', 'us_gate', 'us_coverage', 'us_slope',
                                           'us_S1_annualized_excess', 'us_S1_funding_component', 'cash_source', 'decision')}), flush=True)
    shutil.rmtree(root, ignore_errors=True)


wiggle = lambda t: 0.000002 * (((t // HOUR) % 5) - 2) / 2.0

# ---- A: the FRED fallback lets a capture failure decide C8 (NOT SUPPORTED) ----
if not only or 'fred' in only:
    us6 = lambda t: 0.000006 + wiggle(t)
    fred403 = lambda m, u, b, n: (403, b'blocked') if 'fred.stlouisfed.org' in u else None
    keep('A_fred_fallback_decides', *H.world('A1_fred_ok', work, cde_rate=us6))
    keep('A_fred_fallback_decides', *H.world('A2_fred_403', work, cde_rate=us6, faults=fred403))

# ---- B: a truncated Phase 2 passes the US gate with the tail of the window zero-filled ----
if not only or 'tail' in only:
    TAIL = kt(2026, 10, 3)
    tail_rate = lambda t: (0.000006 + wiggle(t)) if t < TAIL else -0.00004 + wiggle(t)

    def slow(net, clock):          # a slow US gateway: 3.6 s per funding GET (well inside the 30 s timeout)
        def call(method, url, body, timeout, max_bytes):
            if '/rest/funding-rate' in url:
                clock[0] += 3.6
            return net(method, url, body, timeout, max_bytes)
        return call

    def ctrl_c_at(k):              # the operator presses Ctrl-C during Phase 2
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
    keep('B_truncated_phase2', *H.world('B1_complete', work, cde_rate=tail_rate))
    keep('B_truncated_phase2', *H.world('B2_slow_gateway_time_cap', work, cde_rate=tail_rate, net_wrap=slow))
    keep('B_truncated_phase2', *H.world('B3_ctrl_c_at_412', work, cde_rate=tail_rate, net_wrap=ctrl_c_at(412)))

# ---- C: wrong-unit US funding passes the sign/unit check when the captured marks are noisy snapshots ----
if not only or 'units' in only:
    orig = T.session_events

    def mul32(seed):
        return T.mul32(seed)

    def noisy_events(w, date):
        """Same events as the frozen generator, but the marks are a noisy snapshot of the premium behind the true rate
        (noise sd 2.8e-6 in premium/24 units, about 0.7 bps of premium), and the reported rate is cde_mult x the true rate."""
        out = orig(w, date)
        for e in out:
            t = T.parse_iso(e['event_time']) if hasattr(T, 'parse_iso') else None
        d0 = kt(*(int(x) for x in date.split('-')))
        res = []
        for t, e in zip(range(d0 - 2 * HOUR, d0 + 22 * HOUR, HOUR), out):
            r = float('%.10f' % w['cde_rate'](t))
            rnd = mul32(t // HOUR)
            u1, u2 = max(rnd(), 1e-12), rnd()
            g = math.sqrt(-2 * math.log(u1)) * math.cos(2 * math.pi * u2)
            s = w['close'].get(t - HOUR, 50.0)
            e = dict(e, funding_rate='%.12f' % (r * w['cde_mult']), future_mark_price='%.8f' % (s * (1.0 + 24.0 * r + 24.0 * 2.8e-6 * g)),
                     spot_mark_price='%.8f' % s)
            res.append(e)
        return res
    T.session_events = noisy_events
    true_low = lambda t: 0.000001 + wiggle(t)          # true US funding about 0.9 %/yr: C8 should be false
    for mult in (1, 12):
        summ, root = H.world('C_noisy_marks_x%d' % mult, work, cde_rate=true_low) if False else (None, None)
    # base_world has no cde_mult; set it through a wrapper of base_world
    ob = T.base_world

    def bw(name, **kw):
        m = kw.pop('cde_mult', 1)
        w = ob(name, **kw)
        w['cde_mult'] = m
        return w
    T.base_world = bw
    for mult in (1, 12):
        keep('C_wrong_units', *H.world('C_noisy_marks_reported_x%d' % mult, work, cde_rate=true_low, cde_mult=mult))
    T.base_world, T.session_events = ob, orig

# ---- D: recovered timeouts exhaust the Phase-1 time cap long before the retry budget ----
if not only or 'timecap' in only:
    def timeouts(windows):
        seen = set()
        def wrap(net, clock):
            def call(method, url, body, timeout, max_bytes):
                if 'jitosol_sol_ratio' in url:
                    st = json.loads(body)['range_filter']['start']
                    k = (kt(*(int(x) for x in st[:10].split('-'))) - kt(2022, 10, 17)) // (15 * DAY)
                    if k in windows and k not in seen:
                        seen.add(k)
                        clock[0] += 60.0           # the first attempt times out after the plan's 60 s
                        return None, {}, b'', 'TimeoutError: timed out'
                return net(method, url, body, timeout, max_bytes)
            return call
        return wrap
    keep('D_phase1_time_cap', *H.world('D1_7_recovered_timeouts', work, net_wrap=timeouts(set(range(10, 80, 10)))))
    keep('D_phase1_time_cap', *H.world('D2_8_recovered_timeouts', work, net_wrap=timeouts(set(range(10, 90, 10)))))

json.dump(results, open(outp, 'x'), indent=1, sort_keys=True, default=str)
shutil.rmtree(work, ignore_errors=True)
