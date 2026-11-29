#!/usr/bin/env python3
"""Extra mutants of p008o.py v1.1, run with the shipped mutate_p008o.run_one harness against the frozen test_p008o.py.
  schedule_next_decision_T15            one-position schedule: next decision T+15 instead of T+14
  schedule_overlap_one_day              next decision T+13 (control: protocol 008's cash replay checks overlap)
  issuer_components_primaries_only      CIK components built from primary rows only, not the whole accession table
  comparator_exclusions_misreported     results.json over-reports the untimed comparators by one per row
  capture_record_digest_field_unchecked the record's metadata digest is not compared (the file hashes still are)
  yhat_without_btc_term                 the OLS forecast drops the BTC momentum term (run on 3.13 with NumPy and 3.12 without)
usage: python3 -B -I adv_mutants_008o.py O_DIR M_DIR P8_DIR WORK_DIR OUT.json [--only NAME] [--jobs N]
"""
import concurrent.futures
import importlib.util
import json
import os
import sys

odir, mdir, p8dir, work, outp = sys.argv[1:6]
extra = dict(zip(sys.argv[6::2], sys.argv[7::2]))
os.makedirs(work)
spec = importlib.util.spec_from_file_location('mut11', os.path.join(odir, 'mutate_p008o.py'))
mut = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mut)
MUTANTS = [
    ('schedule_next_decision_T15', 'next decision T+15', [("                nxt = i + HOLD\n", "                nxt = i + HOLD + 1\n")]),
    ('schedule_overlap_one_day', 'next decision T+13 (overlapping legs)', [("                nxt = i + HOLD\n", "                nxt = i + HOLD - 1\n")]),
    ('issuer_components_primaries_only', 'components from primary rows only', [
        ("""        if len(parts) == len(META_CSV_COLS):
            cs = [c for c in dict(zip(META_CSV_COLS, parts))['ciks'].split(';') if c]""",
         """        if len(parts) == len(META_CSV_COLS) and dict(zip(META_CSV_COLS, parts))['role'] == ROLE_P:
            cs = [c for c in dict(zip(META_CSV_COLS, parts))['ciks'].split(';') if c]""")]),
    ('comparator_exclusions_misreported', 'untimed comparators counted twice', [
        ("""            excl['comparator_other_issuer_untimed'] += 1""", """            excl['comparator_other_issuer_untimed'] += 2""")]),
    ('capture_record_digest_field_unchecked', 'record metadata digest not compared', [
        ("""        if bad or any(n not in listed for n in need) or rec.get('metadata_results_canonical_sha256') != stored.get('results_canonical_sha256'):""",
         """        if bad or any(n not in listed for n in need):""")]),
    ('yhat_without_btc_term', 'OLS forecast without the BTC term', [
        ("""        yhat[i] = beta[0] + beta[1] * D['m'][i] + beta[2] * D['b'][i]""", """        yhat[i] = beta[0] + beta[1] * D['m'][i]""")]),
]
if '--only' in extra:
    MUTANTS = [m for m in MUTANTS if m[0] == extra['--only']]
args = {'--work': work, '--protocol-dir': odir, '--m-dir': mdir, '--p008-dir': p8dir}
with concurrent.futures.ThreadPoolExecutor(max_workers=int(extra.get('--jobs', '2'))) as ex:
    res = list(ex.map(lambda m: mut.run_one(args, m), MUTANTS))
rep = {'python': sys.version.split()[0], 'mutants': res, 'survivors': [m['name'] for m in res if m.get('applied') and not m.get('killed')]}
open(outp, 'w').write(json.dumps(rep, indent=1, sort_keys=True) + '\n')
print(json.dumps({m['name']: (m.get('applied'), m.get('killed'), m.get('failed_checks'), m.get('error')) for m in res}, indent=1))
