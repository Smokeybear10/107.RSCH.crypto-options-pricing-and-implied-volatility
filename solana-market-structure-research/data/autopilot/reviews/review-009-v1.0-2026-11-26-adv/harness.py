"""Review harness for protocol 009 (reviewer-owned; the frozen folder is never touched).

Loads the frozen test_p009.py from a COPY of the frozen folder and reuses its world generator, fake network and capture
runner, so every demonstration goes through the real capture_009.py and p009.py exactly as the fixtures do.
"""
import contextlib
import importlib.util
import io
import json
import os
import shutil

REVIEW = '/home/claude/work/review009'
COPY = os.path.join(REVIEW, 'copy')


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


T = load(os.path.join(COPY, 'test_p009.py'), 'frozen_test_p009')


def world(name, **kw):
    return T.base_world(name, **kw)


def build_capture(w, work, pdir_src=COPY, plan2_override=None):
    root, pdir = T.build_root(w, work, pdir_src)
    code, exc, net, txt = T.run_capture(w, root, pdir, plan2_override=plan2_override)
    return root, pdir, code, exc, net


def analyze(root, pdir, tag):
    pm = load(os.path.join(pdir, 'p009.py'), 'p009_%s' % tag)
    out = os.path.join(root, 'out-%s' % tag)
    with contextlib.redirect_stdout(io.StringIO()):
        res = pm.analyze(root, os.path.join(pdir, 'protocol-009-inputs.json'), out)
    return res


def brief(res):
    us = res.get('us') or {}
    st = (us.get('stats') or {}).get('S1') or {}
    p = (res.get('primary') or {}).get('S1') or {}
    return {'decision': res['decision'][:80],
            'gate_A': res['gates']['A']['pass'], 'gate_A_problems': res['gates']['A']['problems'][:3],
            'gate_B': (res['gates'].get('B') or {}).get('pass'), 'gate_B_problems': ((res['gates'].get('B') or {}).get('problems') or [])[:3],
            'criteria_not_true': [k for k, v in (res.get('criteria') or {}).items() if v is not True],
            'primary_S1_annualized_x': p.get('annualized_mean_x'), 'primary_S1_liquidations': p.get('liquidations'),
            'us_gate': (us.get('gate') or {}).get('pass'), 'us_problems': ((us.get('gate') or {}).get('problems') or [])[:3],
            'us_window': us.get('window'), 'us_coverage': us.get('coverage'), 'us_months': us.get('months'),
            'us_S1_annualized_x': st.get('annualized_mean_x'),
            'us_S1_components': st.get('components_over_capital')}


def fresh(path):
    shutil.rmtree(path, ignore_errors=True)
    os.makedirs(path)
    return path
