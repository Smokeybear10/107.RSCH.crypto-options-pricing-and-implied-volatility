#!/usr/bin/env python3
"""F2 / F4 residual probes for 008-M v1.2 (baseline fixture world, one change each).
  items_zero_padded   one primary's EFTS items ['1.01', '03.02', '9.01']: passes ^\\d{1,2}\\.\\d{2}$ but is not ^(item\\s*)?3\\.02$
  items_unicode_digit one primary's EFTS items ['1.01', '\\u0663.\\u0660\\u0662', '9.01'] (Arabic-Indic digits): \\d is Unicode
  items_two_digit     one primary's EFTS items ['1.01', '13.02', '9.01'] (no such 8-K section): accepted as a token
  acc_year_9999       one calibration row's acceptanceDateTime '9999-12-31T23:59:59.000Z' (filingDate inside the diagnostic window)
  acc_year_0001       the same row '0001-01-01T00:00:00.000Z' (midnight: excluded as a placeholder)
  acc_year_0001_t1    the same row '0001-01-01T00:00:01.000Z'
usage: python3 -B -I adv_schema_residuals.py CODE_DIR WORK_DIR OUT.json
"""
import importlib.util
import json
import os
import sys

code_dir, work, outp = sys.argv[1], sys.argv[2], sys.argv[3]
os.makedirs(work)
spec = importlib.util.spec_from_file_location('tp12', os.path.join(code_dir, 'test_p008m.py'))
tp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tp)
code = os.path.join(code_dir, 'p008m.py')
frozen_cfg = json.load(open(os.path.join(code_dir, tp.INPUTS)))
plan_bytes = open(os.path.join(code_dir, tp.PLAN), 'rb').read()
orig_efts, orig_subm = tp.efts_bodies, tp.subm_body
TARGET = {}


def efts_patched(w, mods):
    bodies = orig_efts(w, mods)
    tok = TARGET.get('item')
    if not tok:
        return bodies
    out = []
    for b in bodies:
        j = json.loads(b)
        for h in j['hits']['hits']:
            if h['_source']['adsh'] == TARGET['adsh']:
                h['_source']['items'] = ['1.01', tok, '9.01']
        out.append(tp.jdump(j))
    return out


def subm_patched(w, c, mods):
    raw = orig_subm(w, c, mods)
    acc = TARGET.get('acc')
    if not acc or c != w['fetch'][0]:
        return raw
    j = json.loads(raw)
    rec = j['filings']['recent']
    for n, f in enumerate(rec['form']):
        if f == '10-Q' and '2024-03-01' <= rec['filingDate'][n] <= '2026-12-01':
            rec['acceptanceDateTime'][n] = acc
            break
    return tp.jdump(j)


tp.efts_bodies, tp.subm_body = efts_patched, subm_patched
out = {}
for name, tgt in (('items_zero_padded', {'item': '03.02'}), ('items_unicode_digit', {'item': '٣.٠٢'}),
                  ('items_two_digit', {'item': '13.02'}), ('acc_year_9999', {'acc': '9999-12-31T23:59:59.000Z'}),
                  ('acc_year_0001', {'acc': '0001-01-01T00:00:00.000Z'}), ('acc_year_0001_t1', {'acc': '0001-01-01T00:00:01.000Z'})):
    w = tp.world('baseline')
    TARGET.clear()
    TARGET.update(tgt)
    ad = {s['key']: s['adsh'] for s in w['specs']}
    TARGET['adsh'] = ad['A2']                    # A2: a REG primary in the baseline world
    try:
        res = tp.case_world(code, work, frozen_cfg, plan_bytes, name, w, {})
        rows = {r['adsh']: r for r in (res['table'] or [])}
        a2 = rows.get(ad['A2'], {})
        out[name] = {'plan2': res['plan2']['status'], 'metadata': res['meta']['status'], 'problems': res['meta']['problems'],
                     'A2_row': {k: a2.get(k) for k in ('role', 'items', 'availability', 'asof_comparator')},
                     'resolved_primary_accessions': (res['meta'].get('counts') or {}).get('resolved_primary_accessions')}
    except RuntimeError as err:
        out[name] = {'crash': str(err)[-400:]}
open(outp, 'w').write(json.dumps(out, indent=1, sort_keys=True, ensure_ascii=True) + '\n')
print(json.dumps(out, indent=1, sort_keys=True, ensure_ascii=True))
