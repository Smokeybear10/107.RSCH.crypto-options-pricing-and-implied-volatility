#!/usr/bin/env python3
"""Planted-flow overlap of 008-O comparator trades in the shipped planted worlds (fixture outputs of test_p008o.py). The fixture
plants drift on the 14 days after every Item 3.02 file date + 1 (robust or not). For each comparator trade [T, T+14) count holding
days inside a planted window, split into days covered only by unresolved primaries and days covered by resolved primaries (which,
given the clear window, can only be primaries decided during the hold).
usage: python3 -B -I adv_overlap.py SUITE_WORK_DIR OUT.json
"""
import csv
import datetime
import glob
import json
import os
import sys

REG = 'REGULAR_WINDOW_READING_ROBUST_ASSUMED_LAG'
work, outp = sys.argv[1], sys.argv[2]


def d(s):
    return datetime.date.fromisoformat(s)


out = {}
for case in sorted(glob.glob(os.path.join(work, 'planted_k0.0*-s80?'))):
    tab = glob.glob(case + '/data/*/protocol-008M-v1.2/metadata-out-001/accessions-008M.csv')[0]
    fu, fr = set(), set()
    for r in csv.DictReader(open(tab)):
        if r['role'] == 'PRIMARY_PROXY_3_02':
            t0 = d(r['file_date']) + datetime.timedelta(days=1)
            (fr if r['availability'] == REG else fu).update(t0 + datetime.timedelta(days=j) for j in range(14))
    tr = list(csv.DictReader(open(case + '/out/trades.csv')))
    comp = [t for t in tr if t['strategy'] == 'comparator']
    days = [d(t['decision_day']) + datetime.timedelta(days=k) for t in comp for k in range(14)]
    any_flow = sum(1 for t in comp if any((d(t['decision_day']) + datetime.timedelta(days=k)) in (fu | fr) for k in range(14)))
    out[os.path.basename(case)] = {'comparator_trades': len(comp), 'comparator_trades_with_any_planted_day': any_flow,
                                   'share_holding_days_in_planted_flow': round(sum(1 for x in days if x in fu or x in fr) / len(days), 3),
                                   'share_from_unresolved_only': round(sum(1 for x in days if x in fu and x not in fr) / len(days), 3),
                                   'share_from_resolved_primaries': round(sum(1 for x in days if x in fr) / len(days), 3)}
open(outp, 'w').write(json.dumps(out, indent=1, sort_keys=True) + '\n')
print(json.dumps(out, indent=1, sort_keys=True))
