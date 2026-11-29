#!/usr/bin/env python3
"""Randomised prefix-invariance search for 008-M v1.2 (F1, file-date order). Random worlds over 6 CIKs with co-registrants in
random order, same-day filings, conflicts between co-registrant bodies, rows missing from or older than a body, late, morning,
adjusted and missing acceptances. For each world and cutoff, every accession-table column of every row filed before the cutoff
must be identical with and without the filings dated on or after the cutoff.
  mode 'efts_only': submissions bodies always hold every filing of the CIK (as a real capture would); only EFTS is cut.
  mode 'both':      EFTS and bodies are both cut (as the shipped prefix test does).
usage: python3 -B -I adv_f1_prefix_random.py CODE_DIR WORK_DIR OUT.json N_WORLDS SEED
"""
import copy
import datetime
import importlib.util
import json
import os
import sys

code_dir, work, outp, nworld, seed = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5])
os.makedirs(work)
spec = importlib.util.spec_from_file_location('tp12', os.path.join(code_dir, 'test_p008m.py'))
tp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tp)
code = os.path.join(code_dir, 'p008m.py')
frozen_cfg = json.load(open(os.path.join(code_dir, tp.INPUTS)))
plan_bytes = open(os.path.join(code_dir, tp.PLAN), 'rb').read()
CIKS = [tp.cik(80 + k) for k in range(6)]
BD = []
d = datetime.date(2025, 2, 3)
while d <= datetime.date(2026, 9, 30):
    if tp.biz(d):
        BD.append(d)
    d += datetime.timedelta(days=1)


def mulberry(s):
    st = [s & 0xFFFFFFFF]

    def r():
        st[0] = (st[0] + 0x6D2B79F5) & 0xFFFFFFFF
        a = st[0]
        t = ((a ^ (a >> 15)) * (1 | a)) & 0xFFFFFFFF
        t = ((t + (((t ^ (t >> 7)) * (61 | t)) & 0xFFFFFFFF)) & 0xFFFFFFFF) ^ t
        return ((t ^ (t >> 14)) & 0xFFFFFFFF) / 4294967296.0
    return r


def random_world(k, rnd):
    dates = sorted(set(BD[int(rnd() * len(BD))] for _ in range(14)))     # few dates -> many same-day filings
    specs = []
    for n in range(22):
        fd = dates[int(rnd() * len(dates))]
        m = 1 + int(rnd() * 2.2)                                            # 1-3 filer CIKs, random order
        ciks = []
        while len(ciks) < m:
            c = CIKS[int(rnd() * len(CIKS))]
            if c not in ciks:
                ciks.append(c)
        prim = rnd() < 0.45
        kind = ['robust', 'robust', 'robust', 'morning', 'late', 'adj_back', 'adj_fwd', 'missing'][int(rnd() * 8)]
        if kind == 'robust':
            acc = fd.isoformat() + ' 12:00:00'
        elif kind == 'morning':
            acc = fd.isoformat() + ' 08:30:00'
        elif kind == 'late':
            acc = fd.isoformat() + ' 18:00:00'
        elif kind == 'adj_back':
            acc = tp.next_biz(fd).isoformat() + ' 12:00:00'
        elif kind == 'adj_fwd':
            p = fd - datetime.timedelta(days=1)
            while not tp.biz(p):
                p -= datetime.timedelta(days=1)
            acc = p.isoformat() + ' 18:30:00'
        else:
            acc = ''
        sub = {}
        x = rnd()
        if x < 0.10:
            sub['where_by_cik'] = {ciks[int(rnd() * len(ciks))]: 'none'}
        elif x < 0.20:
            sub['where_by_cik'] = {ciks[int(rnd() * len(ciks))]: 'files'}
        elif x < 0.30 and len(ciks) > 1 and acc:
            sub['conflict_cik'] = ciks[int(rnd() * len(ciks))]
            sub['conflict_acc'] = acc[:-2] + '05'
        specs.append(tp.spec('R%02d' % n, ciks, fd.isoformat(), tp.P_ITEMS if prim else tp.C_ITEMS, acc, docs=1 + int(rnd() * 2), sub=sub))
    calib_start = {c: BD[int(rnd() * 120)] for c in CIKS if rnd() < 0.5}    # some CIKs' recent response starts in 2025
    w = {'name': 'rw%d' % k, 'encoding': 'ET', 'specs': specs, 'extra': [], 'calib_per': 12, 'times': tp.TIMES}
    seqd = {}
    for s in specs:
        c = s['ciks'][0]
        seqd[c] = seqd.get(c, 0) + 1
        s['adsh'] = '%s-%02d-%06d' % (c, int(s['fd'][2:4]), seqd[c])
    return w, calib_start


def calib_fixed(calib_start, per):
    """Ordinary filings per CIK, independent of the fetch order (unlike the shipped fixture's calibration)."""
    out = {}
    for c in CIKS:
        d0 = calib_start.get(c, datetime.date(2024, 2, 5))
        rows, dd = [], d0
        for k in range(per):
            while not tp.biz(dd):
                dd += datetime.timedelta(days=1)
            rows.append({'an': '00099%05d-%02d-%06d' % (int(c) % 100000, dd.year % 100, k + 1), 'fd': dd.isoformat(),
                         'acc': dd.isoformat() + ' 11:30:00', 'form': '10-Q' if k % 2 else '4', 'items': ''})
            dd += datetime.timedelta(days=37)
        out[c] = rows
    return out


def run_world(name, w_efts, w_body, calib):
    root, cfg, cpath = tp.setup(work, name, w_efts, frozen_cfg, plan_bytes, {})
    o1 = os.path.join(work, name, 'plan2-out')
    r1 = tp.run(code, 'plan2', root, cpath, o1)
    if r1['status'] == 'PHASE2_PLAN_READY':
        plan = json.load(open(os.path.join(o1, 'phase2-request-plan-008M.json')))
        reqs = list(plan['requests'])
        wb = dict(w_body, fetch=[r['url'].split('CIK')[1][:10] for r in reqs], calib=calib)
        bodies = [tp.subm_body(wb, c, {}) for c in wb['fetch']]
        p1 = [json.loads(x) for x in open(os.path.join(root, cfg['phase1_run_dir'], 'receipts.ndjson'))]
        send0 = datetime.datetime.fromisoformat(p1[-1]['send_utc']).timestamp() + 400.5
        recs = tp.receipts(bodies, reqs, send0, 1.12, 900000.0)
        tp.write_run(os.path.join(root, cfg['phase2_run_dir']), bodies, recs, 1.12 * len(reqs) + 0.5)
    o2 = os.path.join(work, name, 'metadata-out')
    meta = tp.run(code, 'metadata', root, cpath, o2)
    csvp = os.path.join(o2, 'accessions-008M.csv')
    table = tp.read_csv(csvp) if os.path.exists(csvp) else None
    return meta['status'], table


rnd = mulberry(seed)
viol, compared, skipped, worlds_run, statuses = [], 0, 0, 0, {}
for k in range(nworld):
    w, cs = random_world(k, rnd)
    calib = calib_fixed(cs, 12)
    full_status, full = run_world('rw%d-full' % k, w, w, calib)
    statuses[full_status] = statuses.get(full_status, 0) + 1
    if full is None:
        skipped += 1
        continue
    worlds_run += 1
    fds = sorted(set(s['fd'] for s in w['specs']))
    for cut in (fds[len(fds) // 3], fds[len(fds) // 2], fds[(2 * len(fds)) // 3]):
        wt = copy.deepcopy(w)
        wt['specs'] = [s for s in wt['specs'] if s['fd'] < cut]
        for mode in ('efts_only', 'both'):
            st, part = run_world('rw%d-%s-%s' % (k, cut, mode), wt, w if mode == 'efts_only' else wt, calib)
            if part is None:
                skipped += 1
                continue
            a = {r['adsh']: r for r in full if r['file_date'] < cut}
            b = {r['adsh']: r for r in part if r['file_date'] < cut}
            compared += len(a)
            if a != b:
                diffs = [(x, [c for c in a[x] if a[x][c] != b.get(x, {}).get(c)]) for x in a if a[x] != b.get(x)]
                viol.append({'world': k, 'cutoff': cut, 'mode': mode, 'rows': diffs[:5]})
res = {'worlds': nworld, 'worlds_with_table': worlds_run, 'metadata_statuses_full': statuses, 'row_comparisons': compared,
       'skipped_runs': skipped, 'violations': viol}
open(outp, 'w').write(json.dumps(res, indent=1, sort_keys=True) + '\n')
print(json.dumps({k: (v if k != 'violations' else len(v)) for k, v in res.items()}, sort_keys=True))
