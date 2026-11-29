"""Reviewer's adversarial worlds for p008m v1.1, built with the frozen fixture harness (copied into scratch).
usage: python -B -I adv_worlds.py CODE_DIR WORK_DIR"""
import copy
import datetime
import importlib.util
import json
import os
import subprocess
import sys

cdir, work = sys.argv[1], sys.argv[2]
os.makedirs(work)
spec = importlib.util.spec_from_file_location('tp_copy', os.path.join(cdir, 'test_p008m.py'))
tp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tp)
CODE = os.path.join(cdir, 'p008m.py')
FROZEN = json.load(open(os.path.join(cdir, tp.INPUTS)))
PLAN = open(os.path.join(cdir, tp.PLAN), 'rb').read()
ORIG_SUBM, ORIG_EFTS = tp.subm_body, tp.efts_bodies


def add_specs(w, new):
    seq = {}
    for s in w['specs']:
        seq[s['ciks'][0]] = seq.get(s['ciks'][0], 0) + 1
    for s in new:
        c = s['ciks'][0]
        seq[c] = seq.get(c, 0) + 1
        s['adsh'] = '%s-%02d-%06d' % (c, int(s['fd'][2:4]), seq[c])
        w['specs'].append(s)
    return w


def go(name, w, subm_patch=None, efts_patch=None):
    tp.subm_body = (lambda ww, c, mods: subm_patch(c, ORIG_SUBM(ww, c, mods))) if subm_patch else ORIG_SUBM
    tp.efts_bodies = (lambda ww, mods: efts_patch(ORIG_EFTS(ww, mods))) if efts_patch else ORIG_EFTS
    root, cfg, cpath = tp.setup(work, name, w, FROZEN, PLAN, {})
    o1 = os.path.join(work, name, 'plan2-out')
    r1 = tp.run(CODE, 'plan2', root, cpath, o1)
    out = {'plan2': r1['status']}
    if r1['status'] == 'PHASE2_PLAN_READY':
        tp.phase2(root, cfg, w, o1, {})
        o2 = os.path.join(work, name, 'metadata-out')
        p = subprocess.run([sys.executable, '-B', '-I', CODE, 'metadata', '--data-root', root, '--inputs', cpath, '--out', o2],
                           capture_output=True, text=True)
        out['rc'] = p.returncode
        out['stderr_tail'] = p.stderr.strip().splitlines()[-1] if p.stderr.strip() else ''
        mp = os.path.join(o2, 'metadata-008M.json')
        out['metadata_json_written'] = os.path.exists(mp)
        if os.path.exists(mp):
            meta = json.load(open(mp))
            out['status'] = meta['status']
            out['meta'] = meta
            cp = os.path.join(o2, 'accessions-008M.csv')
            out['csv_lines'] = open(cp).read().rstrip('\n').split('\n') if os.path.exists(cp) else None
            out['table'] = {r['adsh']: r for r in tp.read_csv(cp)} if os.path.exists(cp) else None
    tp.subm_body, tp.efts_bodies = ORIG_SUBM, ORIG_EFTS
    return out


def row(o, s, *f):
    r = (o.get('table') or {}).get(s['adsh'], {})
    return tuple(r.get(x) for x in f)


report = {}
F = ('role', 'availability', 'asof_comparator', 'submissions', 'decision_utc')

# A1. Later single-CIK primary of G2 makes the EARLIER comparator G2a timeable and ELIGIBLE (G1a [G1,G2] is the earlier primary).
w0 = tp.world('baseline')
o0 = go('A1_baseline', w0)
g2a = [s for s in w0['specs'] if s['key'] == 'G2a'][0]
w1 = add_specs(tp.world('baseline'), [tp.spec('G2b', [tp.G2], '2026-05-05', tp.P_ITEMS, '2026-05-05 12:00:00')])
o1 = go('A1_with_later_G2_primary', w1)
g2a1 = [s for s in w1['specs'] if s['key'] == 'G2a'][0]
report['A1_later_primary_flips_earlier_comparator'] = {
    'without_later_primary': row(o0, g2a, *F), 'with_later_primary_2026_05_05': row(o1, g2a1, *F),
    'status_without': o0.get('status'), 'status_with': o1.get('status'),
    'comparator_asof_without': o0['meta']['counts']['comparator_asof'], 'comparator_asof_with': o1['meta']['counts']['comparator_asof']}

# A2. Later single-CIK primary of Y upgrades an EARLIER two-CIK primary X1 [X,Y] from UNKNOWN (outside X's recent coverage) to REGULAR.
X, Y = tp.cik(60), tp.cik(61)


def mini(with_y1):
    w = {'name': 'mini', 'encoding': 'ET', 'specs': [], 'extra': [], 'calib_per': 40, 'times': tp.TIMES,
         'calib_start': {X: datetime.date(2025, 7, 1)}}
    new = [tp.spec('X1', [X, Y], '2025-04-01', tp.P_ITEMS, '2025-04-01 12:00:00')]
    if with_y1:
        new.append(tp.spec('Y1', [Y], '2026-03-03', tp.P_ITEMS, '2026-03-03 12:00:00'))
    return add_specs(w, new)


def drop_x1_from_x(x1_adsh):
    def patch(c, body):
        if c != X:
            return body
        o = json.loads(body)
        rec = o['filings']['recent']
        idx = rec['accessionNumber'].index(x1_adsh)
        for k in rec:
            del rec[k][idx]
        o['filings']['files'] = [{'name': 'CIK%s-submissions-001.json' % X, 'filingCount': 50, 'filingFrom': '2024-01-01', 'filingTo': '2025-06-30'}]
        return tp.jdump(o)
    return patch


wa, wb = mini(False), mini(True)
x1a, x1b = wa['specs'][0], wb['specs'][0]
oa = go('A2_without_later_Y_primary', wa, subm_patch=drop_x1_from_x(x1a['adsh']))
ob = go('A2_with_later_Y_primary', wb, subm_patch=drop_x1_from_x(x1b['adsh']))
report['A2_later_primary_upgrades_earlier_primary'] = {
    'without_later_primary': row(oa, x1a, 'role', 'availability', 'submissions', 'fetch_cik', 'decision_utc'),
    'with_later_primary_2026_03_03': row(ob, x1b, 'role', 'availability', 'submissions', 'fetch_cik', 'decision_utc'),
    'resolved_primaries_without': oa['meta']['counts']['resolved_primary_accessions'],
    'resolved_primaries_with': ob['meta']['counts']['resolved_primary_accessions'], 'status_without': oa.get('status'), 'status_with': ob.get('status')}

# A3. Submissions body without the filings.files key: read as complete coverage, no schema gate (contract says absence gates).
w3 = tp.world('baseline')
e2 = [s for s in w3['specs'] if s['key'] == 'E2'][0]


def drop_files_key(c, body):
    if c != tp.E:
        return body
    o = json.loads(body)
    del o['filings']['files']
    return tp.jdump(o)


o3 = go('A3_files_key_missing', w3, subm_patch=drop_files_key)
report['A3_missing_files_key'] = {'status': o3.get('status'), 'E2': row(o3, e2, 'availability', 'submissions', 'followup'),
                                  'coverage_E': o3['meta']['coverage_by_cik'].get(tp.E)}

# A4. Regex-valid but impossible acceptance digits: uncaught ValueError instead of DATA_GATE_SUBMISSIONS_SCHEMA.
for tag, bad in (('feb30', '2025-02-30T12:00:00.000Z'), ('hour24', '2025-03-03T24:00:00.000Z')):
    w4 = tp.world('baseline')

    def bad_acc(c, body, bad=bad):
        if c != tp.A:
            return body
        o = json.loads(body)
        o['filings']['recent']['acceptanceDateTime'][-1] = bad
        return tp.jdump(o)
    o4 = go('A4_impossible_acceptance_' + tag, w4, subm_patch=bad_acc)
    report['A4_impossible_acceptance_' + tag] = {k: o4.get(k) for k in ('plan2', 'rc', 'metadata_json_written', 'stderr_tail', 'status')}

# A5. EFTS file_type containing a newline: CSV row split (only ',' and ';' are sanitised).
w5 = tp.world('baseline')


def nl_filetype(bodies):
    out = []
    for b in bodies:
        o = json.loads(b)
        for h in o['hits']['hits']:
            if h['_source']['file_type'] == 'EX-99.1':
                h['_source']['file_type'] = 'EX-99.1\nINJECTED,ROW'
                break
        out.append(tp.jdump(o))
    return out


o5 = go('A5_newline_file_type', w5, efts_patch=nl_filetype)
report['A5_newline_in_file_type'] = {'status': o5.get('status'), 'csv_physical_lines': len(o5.get('csv_lines') or []),
                                     'table_rows_plus_header': o5['meta']['denominators']['accessions_in_window'] + 1,
                                     'injected_line': [ln for ln in (o5.get('csv_lines') or []) if ln.startswith('INJECTED')]}
for k in list(report):
    print(k, json.dumps(report[k], default=str))
json.dump(report, open(os.path.join(work, 'adv-report.json'), 'w'), indent=1, default=str)
