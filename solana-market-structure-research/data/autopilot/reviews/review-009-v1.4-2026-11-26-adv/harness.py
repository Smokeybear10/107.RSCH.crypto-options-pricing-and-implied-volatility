"""Reviewer harness for 009 v1.4 (adapted from the v1.3 reviewer's harness): reuses the frozen fixture generator, fake network
and capture runner (test_p009.py from a byte-identical copy of the frozen v1.4 folder), so every demo runs the real
capture_009.py and p009.py analyze on synthetic data only."""
import contextlib, importlib.util, io, json, os, sys
COPY = '/home/claude/work/review009v14/copy'
spec = importlib.util.spec_from_file_location('test_p009_frozen_v14', os.path.join(COPY, 'test_p009.py'))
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
    return code, exc


def summary(name, code, exc, res):
    us = res.get('us', {})
    pc = us.get('premium_checks') or {}
    return {'world': name, 'capture_exit': code, 'capture_exception': exc,
            'gate_A': res['gates']['A']['pass'], 'gate_A_problems': res['gates']['A']['problems'][:5],
            'gate_B': res['gates'].get('B', {}).get('pass'), 'cash_source': res['gates'].get('B', {}).get('cash_source'),
            'us_gate': us.get('gate', {}).get('pass'), 'us_problems': (us.get('gate', {}).get('problems') or [])[:6],
            'us_coverage': us.get('coverage'), 'us_phase2_stopped': us.get('phase2_stopped'),
            'no_session_dates': us.get('no_session_dates'), 'failed_session_dates': len(us.get('failed_session_dates') or []),
            'bad_entries': us.get('bad_entries'), 'days_below_min_hours': (us.get('days_below_min_hours') or [])[:5],
            'us_beta': pc.get('beta'), 'us_corr': pc.get('corr'), 'us_level_ratio': pc.get('level_ratio'),
            'us_S1_annualized_excess': (us.get('stats') or {}).get('S1', {}).get('annualized_mean_x'),
            'us_S1_funding_component': (us.get('stats') or {}).get('S1', {}).get('components_over_capital', {}).get('funding'),
            'primary_S1_annualized_excess': res.get('primary', {}).get('S1', {}).get('annualized_mean_x'),
            'criteria': res.get('criteria'), 'unresolved_by': res.get('unresolved_by'), 'decision': res['decision']}


def world(name, work, net_wrap=None, **kw):
    """Build, capture (real capture_009.py on the fake network) and analyze (real p009.py) one synthetic world."""
    w = T.base_world(name, **kw)
    root, pdir = T.build_root(w, work, COPY)
    code, exc = capture(w, root, pdir, net_wrap)
    res, out, pm = T.run_analyze(root, pdir, w)
    return summary(name, code, exc, res), root
