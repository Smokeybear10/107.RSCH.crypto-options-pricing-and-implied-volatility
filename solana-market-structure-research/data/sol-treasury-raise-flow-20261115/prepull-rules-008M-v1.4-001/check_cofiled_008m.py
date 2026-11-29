#!/usr/bin/env python3
"""Pre-pull rule R2 for the 008-M v1.4 capture (review N1): co-filed primary issuers. Metadata only: it reads the accession
table, coverage_by_cik, the Phase-2 request plan and the captured Phase-2 bodies. It reads no price and computes no outcome.

F = the CIKs whose submissions body was fetched in Phase 2 (the keys of coverage_by_cik in metadata-008M.json).
L = every accession-table row whose ciks hold two or more CIKs of F.
  - the metadata stage is not accepted   -> STAGE_NOT_ACCEPTED (008-O gates on its own; nothing is checked)
  - L is empty                           -> N1_NOT_APPLICABLE: 008-O may run
  - every row of L is clear              -> N1_CLEAR: 008-O may run
  - otherwise                            -> DATA_GATE_N1_COFILED_PRIMARY_ISSUERS: 008-O's result is reported as DATA GATE
A row of L is clear when, for every CIK c of F among its ciks:
  - c's body holds the accession;
  - its five fields (filingDate, acceptanceDateTime, form, items, primaryDocument) are the same in every such body;
  - its file date is inside c's coverage: c's response is complete (filings.files empty), or the file date is after both the
    earliest filingDate of c's recent rows and the latest filingTo of c's older pages.
No exemption applies (UNRESOLVED_SOURCE_CONFLICT rows are checked like any other). Bodies are parsed with the frozen
p008m.py's own parse_submissions; an unreadable body or a fetched set that differs from coverage_by_cik gives the gate.

usage: python -B -I check_cofiled_008m.py --p008m P008M_PY --metadata-dir DIR --plan2 PHASE2_PLAN_JSON --phase2-run-dir DIR --out NEW.json
"""
import hashlib
import importlib.util
import json
import os
import sys

VERSION = 'check-cofiled-008m-1.0'
ACCEPTED = 'METADATA_ACCEPTED_ASSUMED_LAG_SCREEN_ONLY'
GATE = 'DATA_GATE_N1_COFILED_PRIMARY_ISSUERS'


def sha_bytes(b):
    return hashlib.sha256(b).hexdigest()


def canonical(o):
    return json.dumps(o, sort_keys=True, separators=(',', ':'), ensure_ascii=True)


def check(p008m_path, metadata_dir, plan2_path, phase2_dir):
    sys.dont_write_bytecode = True                 # never write a cache into the frozen 008-M directory
    spec = importlib.util.spec_from_file_location('p008m_frozen_for_r2', p008m_path)
    pm = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pm)
    meta = json.load(open(os.path.join(metadata_dir, 'metadata-008M.json')))
    res = {'rule': 'pre-pull R2 (review N1): co-filed primary issuers', 'version': VERSION, 'metadata_status': meta.get('status'),
           'p008m_sha256': sha_bytes(open(p008m_path, 'rb').read()),
           'metadata_sha256': sha_bytes(open(os.path.join(metadata_dir, 'metadata-008M.json'), 'rb').read())}
    if meta.get('status') != ACCEPTED:
        res['status'] = 'STAGE_NOT_ACCEPTED'
        return res
    table_bytes = open(os.path.join(metadata_dir, 'accessions-008M.csv'), 'rb').read()
    res['accessions_sha256'] = sha_bytes(table_bytes)
    lines = table_bytes.decode('utf-8').split('\n')
    head = lines[0].split(',')
    rows = [dict(zip(head, ln.split(','))) for ln in lines[1:] if ln]
    cov = meta.get('coverage_by_cik') or {}
    fetched = set(cov)
    listed = [r for r in rows if len(set(c for c in r['ciks'].split(';') if c) & fetched) >= 2]
    res['fetched_ciks'] = len(fetched)
    res['rows'] = len(rows)
    res['listed'] = []
    if not listed:
        res['status'] = 'N1_NOT_APPLICABLE'
        return res
    plan = json.load(open(plan2_path))
    res['plan2_sha256'] = sha_bytes(open(plan2_path, 'rb').read())
    bodies, schema = {}, []
    for n, rq in enumerate(plan['requests']):
        m = pm.SUBM_URL_RE.match(rq['url'])
        if m is None:
            schema.append('request %d: not a submissions URL' % n)
            continue
        c = m.group(1)
        raw = open(os.path.join(phase2_dir, 'raw', '%02d.body' % n), 'rb').read()
        rws, fl = pm.parse_submissions(raw, c, schema, 'PHASE2 ' + rq['id'])
        if rws is not None:
            bodies[c] = (rws, fl)
    if schema or set(bodies) != fetched:
        res['status'] = GATE
        res['why'] = (schema or ['the fetched bodies differ from coverage_by_cik'])[:10]
        return res
    clear_all = True
    for r in listed:
        cs = sorted(set(c for c in r['ciks'].split(';') if c) & fetched)
        per = {}
        for c in cs:
            rws, fl = bodies[c]
            row = rws.get(r['adsh'])
            last_to = max((f['filingTo'] for f in fl), default=None)
            rmin = cov[c].get('recent_min_filing_date')
            inside = bool(cov[c].get('complete_per_api')) or (rmin is not None and r['file_date'] > rmin
                                                                and (last_to is None or r['file_date'] > last_to))
            per[c] = {'held': row is not None, 'row_sha256': None if row is None else sha_bytes(canonical(row).encode()),
                      'inside_coverage': inside, 'complete_per_api': bool(cov[c].get('complete_per_api')),
                      'recent_min_filing_date': rmin, 'latest_older_page_filing_to': last_to}
        same = all(v['held'] for v in per.values()) and len(set(v['row_sha256'] for v in per.values())) == 1
        clear = same and all(v['inside_coverage'] for v in per.values())
        clear_all = clear_all and clear
        res['listed'].append({'adsh': r['adsh'], 'ciks': r['ciks'], 'file_date': r['file_date'], 'role': r['role'],
                              'availability': r['availability'], 'fetched_ciks': per, 'rows_equal': same, 'clear': clear})
    res['status'] = 'N1_CLEAR' if clear_all else GATE
    return res


def main(argv):
    a = dict(zip(argv[1::2], argv[2::2]))
    if set(a) != {'--p008m', '--metadata-dir', '--plan2', '--phase2-run-dir', '--out'}:
        sys.stderr.write(__doc__)
        return 2
    if os.path.exists(a['--out']):
        sys.stderr.write('output exists: %s (never overwritten)\n' % a['--out'])
        return 2
    res = check(a['--p008m'], a['--metadata-dir'], a['--plan2'], a['--phase2-run-dir'])
    res['code_sha256'] = sha_bytes(open(os.path.abspath(__file__), 'rb').read())
    with open(a['--out'], 'x') as f:
        f.write(json.dumps(res, indent=1, sort_keys=True) + '\n')
    print(json.dumps({'status': res['status'], 'listed': len(res.get('listed') or [])}))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
