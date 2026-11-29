#!/usr/bin/env python3
"""R1 hunt for 008-M v1.3 (known-date ordering). Random worlds over 4 CIKs: co-registrants (1-3 CIKs), primaries with filing
dates adjusted back 1-9 business days (accepted later), LATE rows accepted after 17:30 on the previous business day, morning
(reading-dependent) rows, outside-hours rows, missing acceptances, rows outside a CIK's recent response, primaries whose own
smallest-CIK body lacks them, and co-registrant bodies that disagree (source conflicts).

For every world and every distinct file date d, the test world is {every filing KNOWN before d} + {every filing with file date d}
(the md 3a guarantee: filings known on or after d cannot change a row with file date d). Known date, computed here from the
generator's own data (not from p008m): a primary in its own smallest-CIK body with an acceptance -> max(file date, Eastern date
of the latest candidate reading = digits + 5 h); a primary that is REGULAR in the full world but absent from its own body -> its
file date (md: a REGULAR primary is known on its file date); any other primary -> never; a non-3.02 filing -> its file date.
Every CSV column of every row with file date d must be identical to the full world.
  mode efts_only: the submissions bodies keep every filing (as a real capture would); only the EFTS index is cut.
  mode both:      bodies are cut too; coverage is held fixed (each CIK's recent response starts on a fixed date and keeps an
                  older-page entry), so only the filings themselves change.
usage: python3 -B -I adv_r1_known_date_random.py CODE_DIR WORK_DIR OUT.json N_WORLDS SEED
"""
import copy
import datetime
import importlib.util
import json
import os
import shutil
import sys
import zoneinfo

code_dir, work, outp, nworld, seed = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5])
os.makedirs(work)
spec = importlib.util.spec_from_file_location('tp13', os.path.join(code_dir, 'test_p008m.py'))
tp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tp)
code = os.path.join(code_dir, 'p008m.py')
frozen_cfg = json.load(open(os.path.join(code_dir, tp.INPUTS)))
plan_bytes = open(os.path.join(code_dir, tp.PLAN), 'rb').read()
NY, UTC = zoneinfo.ZoneInfo('America/New_York'), datetime.timezone.utc
REG, ELIG = tp.REG, tp.ELIG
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


def prev_biz(x):
    x -= datetime.timedelta(days=1)
    while not tp.biz(x):
        x -= datetime.timedelta(days=1)
    return x


def latest_et_date(acc):
    """Eastern date of the latest candidate instant of the digits (fixed EST reading = digits + 5 h), via zoneinfo."""
    dig = datetime.datetime.strptime(acc, '%Y-%m-%d %H:%M:%S')
    return (dig + datetime.timedelta(hours=5)).replace(tzinfo=UTC).astimezone(NY).date().isoformat()


def random_world(k, rnd, pool):
    i0 = int(rnd() * (len(BD) - 90))
    window = BD[i0:i0 + 60]
    cut = {c: window[10 + int(rnd() * 35)] for c in pool if rnd() < 0.35}      # recent response of c starts here
    specs = []
    for n in range(14):
        fd = window[int(rnd() * len(window))]
        m = 1 if rnd() < 0.55 else (2 if rnd() < 0.78 else 3)
        ciks = sorted(set(pool[int(rnd() * len(pool))] for _ in range(m)))
        prim = rnd() < 0.55
        x = rnd()
        if prim:
            kind = ('robust' if x < 0.35 else 'adj_back' if x < 0.57 else 'morning' if x < 0.67 else 'late_prev' if x < 0.77
                    else 'adj_fwd' if x < 0.85 else 'hours' if x < 0.90 else 'missing' if x < 0.95 else 'late_same')
        else:
            kind = ('robust' if x < 0.55 else 'morning' if x < 0.70 else 'late_prev' if x < 0.80 else 'adj_back' if x < 0.87
                    else 'hours' if x < 0.92 else 'missing')
        t = ('11:30:00', '12:00:00', '13:15:00', '15:45:00')[int(rnd() * 4)]
        if kind == 'robust':
            acc = fd.isoformat() + ' ' + t
        elif kind == 'adj_back':
            a = fd
            for _ in range(1 + int(rnd() * 9)):
                a = tp.next_biz(a)
            acc = a.isoformat() + ' ' + t
        elif kind == 'morning':
            acc = fd.isoformat() + ' 08:30:00'
        elif kind == 'late_prev':
            acc = prev_biz(fd).isoformat() + (' 19:30:00' if rnd() < 0.5 else ' 21:45:00')
        elif kind == 'late_same':
            acc = fd.isoformat() + ' 18:10:00'
        elif kind == 'adj_fwd':
            acc = prev_biz(fd).isoformat() + ' 12:00:00'
        elif kind == 'hours':
            acc = fd.isoformat() + ' 03:30:00'
        else:
            acc = ''
        where = {}
        for c in ciks:
            if c in cut and fd < cut[c]:
                where[c] = 'files'
        if prim and rnd() < 0.08:
            where[ciks[0]] = 'none'                     # own smallest-CIK body lacks the primary
        elif rnd() < 0.05:
            where[ciks[int(rnd() * len(ciks))]] = 'none'
        sub = {'where_by_cik': where} if where else {}
        if len(ciks) > 1 and acc and rnd() < 0.10:
            sub['conflict_cik'] = ciks[int(rnd() * len(ciks))]
            sub['conflict_acc'] = acc[:-2] + '05'
        specs.append(dict(tp.spec('R%02d' % n, ciks, fd.isoformat(), tp.P_ITEMS if prim else tp.C_ITEMS, acc, docs=1, sub=sub), kind=kind))
    seqd = {}
    for s in specs:
        c = s['ciks'][0]
        seqd[c] = seqd.get(c, 0) + 1
        s['adsh'] = '%s-%02d-%06d' % (c, int(s['fd'][2:4]), seqd[c])
    return {'name': 'rw%d' % k, 'encoding': 'ET', 'specs': specs, 'extra': [], 'calib_per': 0, 'times': tp.TIMES}, cut


def calib_fixed(pool, cut, per=300):
    """Ordinary registrant filings per CIK inside EDGAR hours, independent of the fetch order. A CIK with a cut has its recent
    response start on the cut date."""
    out = {}
    for c in pool:
        dd = cut.get(c, datetime.date(2024, 2, 5))
        if c in cut:
            dd = cut[c]
        rows = []
        for k in range(per):
            while not tp.biz(dd):
                dd += datetime.timedelta(days=1)
            rows.append({'an': '00099%05d-%02d-%06d' % (int(c) % 100000, dd.year % 100, k + 1), 'fd': dd.isoformat(),
                         'acc': dd.isoformat() + ' 11:30:00', 'form': '10-Q' if k % 2 else '4', 'items': ''})
            dd += datetime.timedelta(days=2)
        out[c] = rows
    return out


orig_subm = tp.subm_body


def subm_forced_files(w, c, mods):
    raw = orig_subm(w, c, mods)
    if c not in w.get('cut', {}):
        return raw
    j = json.loads(raw)
    # coverage held fixed: one older page that spans every date exists whatever filings are kept (so followup is stable too)
    j['filings']['files'].append({'name': 'CIK%s-submissions-001.json' % c, 'filingCount': 50, 'filingFrom': '2024-01-01', 'filingTo': '2026-12-31'})
    return tp.jdump(j)


def run_world(name, w_efts, w_body, calib):
    root, cfg, cpath = tp.setup(work, name, w_efts, frozen_cfg, plan_bytes, {})
    o1 = os.path.join(work, name, 'plan2-out')
    r1 = tp.run(code, 'plan2', root, cpath, o1)
    if r1['status'] == 'PHASE2_PLAN_READY':
        plan = json.load(open(os.path.join(o1, 'phase2-request-plan-008M.json')))
        reqs = list(plan['requests'])
        wb = dict(w_body, fetch=[r['url'].split('CIK')[1][:10] for r in reqs], calib=calib)
        bodies = [subm_forced_files(wb, c, {}) for c in wb['fetch']]
        p1 = [json.loads(x) for x in open(os.path.join(root, cfg['phase1_run_dir'], 'receipts.ndjson'))]
        send0 = datetime.datetime.fromisoformat(p1[-1]['send_utc']).timestamp() + 400.5
        recs = tp.receipts(bodies, reqs, send0, 1.12, 900000.0)
        tp.write_run(os.path.join(root, cfg['phase2_run_dir']), bodies, recs, 1.12 * len(reqs) + 0.5)
    o2 = os.path.join(work, name, 'metadata-out')
    meta = tp.run(code, 'metadata', root, cpath, o2)
    csvp = os.path.join(o2, 'accessions-008M.csv')
    table = tp.read_csv(csvp) if os.path.exists(csvp) else None
    return meta['status'], table


def known_on(s, full_rows):
    if '3.02' not in s['items']:
        return s['fd']
    own = s['ciks'][0]
    where = s['sub'].get('where_by_cik', {}).get(own, 'recent')
    acc = s['sub']['conflict_acc'] if s['sub'].get('conflict_cik') == own else s['acc']
    if where == 'recent' and acc:
        return max(s['fd'], latest_et_date(acc))
    r = full_rows.get(s['adsh'])
    if r is not None and r['availability'] == REG:
        return s['fd']
    return '9999-99-99'


rnd = mulberry(seed)
viol, compared, tradable, skipped, statuses, worlds_ok, skipped_status = [], 0, 0, 0, {}, 0, {}
kinds, r1_configs, never_known_regular = {}, 0, 0
for k in range(nworld):
    pool = [tp.cik(500 + 4 * (k % 50) + j) for j in range(4)]
    w, cut = random_world(k, rnd, pool)
    w['cut'] = cut
    calib = calib_fixed(pool, cut)
    st_full, full = run_world('rw%d-full' % k, w, w, calib)
    statuses[st_full] = statuses.get(st_full, 0) + 1
    if full is None:
        skipped += 1
        continue
    worlds_ok += 1
    frows = {r['adsh']: r for r in full}
    kn = {s['adsh']: known_on(s, frows) for s in w['specs']}
    for s in w['specs']:
        kinds[s['kind']] = kinds.get(s['kind'], 0) + 1
        if '3.02' in s['items'] and kn[s['adsh']] != '9999-99-99' and kn[s['adsh']] > s['fd']:
            # a primary known after its file date: an R1 configuration if a row sharing a CIK is filed in [fd, known]
            if any(o is not s and set(o['ciks']) & set(s['ciks']) and s['fd'] <= o['fd'] <= kn[s['adsh']] for o in w['specs']):
                r1_configs += 1
        if '3.02' in s['items'] and s['sub'].get('where_by_cik', {}).get(s['ciks'][0]) == 'none' and frows.get(s['adsh'], {}).get('availability') == REG:
            never_known_regular += 1
    for dd in sorted(set(s['fd'] for s in w['specs'])):
        keep = [copy.deepcopy(s) for s in w['specs'] if kn[s['adsh']] < dd or s['fd'] == dd]
        wt = dict(copy.deepcopy(w), specs=keep)
        for mode in ('efts_only', 'both'):
            st, part = run_world('rw%d-%s-%s' % (k, dd, mode), wt, w if mode == 'efts_only' else wt, calib)
            if part is None:
                skipped += 1
                skipped_status[st] = skipped_status.get(st, 0) + 1
                continue
            a = {r['adsh']: r for r in full if r['file_date'] == dd}
            b = {r['adsh']: r for r in part if r['file_date'] == dd}
            compared += len(a)
            tradable += sum(1 for r in a.values() if (r['role'] == tp.P and r['availability'] == REG) or r['asof_comparator'] == ELIG)
            if a != b:
                diffs = [(x, {c: (a[x][c], b.get(x, {}).get(c)) for c in a[x] if a[x][c] != b.get(x, {}).get(c)}) for x in a if a[x] != b.get(x)]
                viol.append({'world': k, 'file_date': dd, 'mode': mode, 'rows': diffs[:4],
                             'specs': [{kk: s[kk] for kk in ('key', 'adsh', 'ciks', 'fd', 'items', 'acc', 'sub', 'kind')} for s in w['specs']],
                             'cut': {c: v.isoformat() for c, v in cut.items()}})
    for dn in os.listdir(work):                        # keep the disk small: this world's directories are no longer needed
        if dn.startswith('rw%d-' % k):
            shutil.rmtree(os.path.join(work, dn), ignore_errors=True)
res = {'worlds': nworld, 'worlds_with_table': worlds_ok, 'metadata_statuses_full': statuses, 'row_comparisons': compared,
       'tradable_row_comparisons': tradable, 'skipped_runs': skipped, 'skipped_run_statuses': skipped_status, 'filing_kinds': kinds,
       'r1_configurations_primary_known_after_file_date_with_cik_sharing_row_in_between': r1_configs,
       'regular_primaries_absent_from_own_body': never_known_regular, 'violations': viol}
open(outp, 'w').write(json.dumps(res, indent=1, sort_keys=True) + '\n')
print(json.dumps({k: (v if k != 'violations' else len(v)) for k, v in res.items()}, sort_keys=True))
