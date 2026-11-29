"""Reviewer harness: reuses the frozen fixture generator, fake network and capture runner (test_p009.py from a byte-identical
copy of the frozen folder), so every demo runs the real capture_009.py and p009.py analyze on synthetic data only."""
import importlib.util, json, os, sys
COPY = '/home/claude/work/review009v11/copy'
spec = importlib.util.spec_from_file_location('test_p009_frozen', os.path.join(COPY, 'test_p009.py'))
T = importlib.util.module_from_spec(spec); spec.loader.exec_module(T)
kt, HOUR, DAY = T.kt, T.HOUR, T.DAY


def world(name, work, net_wrap=None, **kw):
    """Build, capture (real capture_009.py on the fake network) and analyze (real p009.py) one synthetic world."""
    w = T.base_world(name, **kw)
    root, pdir = T.build_root(w, work, COPY)
    clock = [1000.0]
    net = T.FakeNet(w, clock)
    if net_wrap:
        net = net_wrap(net, clock)
    # run_capture builds its own clock; pass our net and keep the clock in sync through the closure
    cap = T.load(os.path.join(pdir, 'capture_009.py'), 'cap_%s' % name)
    cap.HTTP, cap.CLOCK, cap.PREFLIGHT = net, (lambda: clock[0]), (lambda h: None)
    cap.SLEEP = lambda s: clock.__setitem__(0, clock[0] + s)
    import contextlib, io
    buf, exc = io.StringIO(), None
    with contextlib.redirect_stdout(buf):
        try:
            code = cap.main(['capture_009.py', '--data-root', root])
        except BaseException as e:
            code, exc = None, type(e).__name__
    res, out, pm = T.run_analyze(root, pdir, w)
    st = {}
    for ph in ('phase1-run-001', 'phase2-run-001'):
        p = os.path.join(root, T.STUDY, T.CAPTURE_NAME, ph, 'STOPPED.json')
        if os.path.isfile(p):
            st[ph] = json.load(open(p))
    us = res.get('us', {})
    summ = {'world': name, 'capture_exit': code, 'capture_exception': exc, 'stopped': st,
            'gate_A': res['gates']['A']['pass'], 'gate_B': res['gates'].get('B', {}).get('pass'),
            'cash_source': res['gates'].get('B', {}).get('cash_source'),
            'us_gate': us.get('gate', {}).get('pass'), 'us_problems': us.get('gate', {}).get('problems'),
            'us_coverage': us.get('coverage'), 'us_slope': (us.get('premium_checks') or {}).get('slope'),
            'us_S1_annualized_excess': (us.get('stats') or {}).get('S1', {}).get('annualized_mean_x'),
            'us_S1_funding_component': (us.get('stats') or {}).get('S1', {}).get('components_over_capital', {}).get('funding'),
            'primary_S1_annualized_excess': res.get('primary', {}).get('S1', {}).get('annualized_mean_x'),
            'criteria': res.get('criteria'), 'decision': res['decision']}
    return summ, root
