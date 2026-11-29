"""Reviewer harness for 009 v1.5 (adapted from the v1.4 reviewer's): reuses the frozen fixture generator, fake network and
capture runner (test_p009.py from a byte-identical copy of the frozen v1.5 folder), so every demo runs the real capture_009.py
and p009.py analyze on synthetic data only. Nothing here touches a network or real data."""
import contextlib, importlib.util, io, json, os, sys
COPY = '/home/claude/work/review009v15/copy'
spec = importlib.util.spec_from_file_location('test_p009_frozen_v15', os.path.join(COPY, 'test_p009.py'))
T = importlib.util.module_from_spec(spec); spec.loader.exec_module(T)
kt, HOUR, DAY = T.kt, T.HOUR, T.DAY


def capture(w, root, pdir, net_wrap=None):
    clock = [1000.0]
    net = T.FakeNet(w, clock)
    if net_wrap:
        net = net_wrap(net, clock)
    cap = T.load(os.path.join(pdir, 'capture_009.py'), 'cap_%s' % w['name'])
    cap.HTTP, cap.CLOCK, cap.PREFLIGHT = net, (lambda: clock[0]), (lambda h: None)
    cap.SLEEP = lambda s: clock.__setitem__(0, clock[0] + s)
    buf, exc = io.StringIO(), None
    with contextlib.redirect_stdout(buf):
        try:
            code = cap.main(['capture_009.py', '--data-root', root])
        except BaseException as e:
            code, exc = None, type(e).__name__
    return code, exc, net


def summary(name, code, exc, res):
    us = res.get('us', {})
    pc = us.get('premium_checks') or {}
    st = us.get('stats') or {}
    return {'world': name, 'capture_exit': code, 'capture_exception': exc,
            'gate_A': res['gates']['A']['pass'], 'gate_A_problems': res['gates']['A']['problems'][:5],
            'gate_B': res['gates'].get('B', {}).get('pass'), 'cash_source': res['gates'].get('B', {}).get('cash_source'),
            'us_gate': us.get('gate', {}).get('pass'), 'us_problems': (us.get('gate', {}).get('problems') or [])[:6],
            'us_coverage': us.get('coverage'), 'us_hours_with_funding': us.get('hours_with_funding'), 'us_hours': us.get('hours'),
            'us_phase2_stopped': us.get('phase2_stopped'), 'dates_without_events': us.get('dates_without_events'),
            'bad_entries': us.get('bad_entries'), 'days_below_min_hours': (us.get('days_below_min_hours') or [])[:5],
            'verdict': pc.get('verdict'), 'us_beta': pc.get('beta'), 'us_corr': pc.get('corr'), 'us_level_t': pc.get('level_t'),
            'us_level_ratio': pc.get('level_ratio'), 'days_used': pc.get('days_used'),
            'us_S1_annualized_excess': st.get('S1', {}).get('annualized_mean_x'),
            'us_S1_funding_component': st.get('S1', {}).get('components_over_capital', {}).get('funding'),
            'us_10k_annualized_excess': st.get('integer_contracts_usd_10000', {}).get('annualized_mean_x'),
            'primary_S1_annualized_excess': res.get('primary', {}).get('S1', {}).get('annualized_mean_x'),
            'fill_hours': (us.get('missing_hours_bounds') or {}).get('hours'),
            'fill_A': (us.get('missing_hours_bounds') or {}).get('rate_bound'),
            'readings_C8': {k: v['C8_us_venue_hurdle_and_funding'] for k, v in ((us.get('readings') or {}).get('criteria') or {}).items()},
            'criteria': res.get('criteria'), 'unresolved_by': res.get('unresolved_by'), 'decision': res['decision']}


def world(name, work, net_wrap=None, w_mod=None, **kw):
    """Build, capture (real capture_009.py on the fake network) and analyze (real p009.py) one synthetic world."""
    w = T.base_world(name, **kw)
    if w_mod:
        w_mod(w)
    root, pdir = T.build_root(w, work, COPY)
    code, exc, net = capture(w, root, pdir, net_wrap)
    res, out, pm = T.run_analyze(root, pdir, w)
    return summary(name, code, exc, res), root, res


def dump(obj, path):
    with open(path, 'x') as f:
        json.dump(obj, f, indent=1, sort_keys=True, default=str)
