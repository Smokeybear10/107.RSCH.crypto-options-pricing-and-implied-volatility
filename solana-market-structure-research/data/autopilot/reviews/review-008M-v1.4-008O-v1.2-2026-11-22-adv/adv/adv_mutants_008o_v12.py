#!/usr/bin/env python3
"""Extra mutants of p008o.py v1.2, run with the shipped mutate_p008o.run_one harness against the frozen test_p008o.py.
  record_protocol_unchecked       the capture record's 'protocol' field ('008M v1.4') is not compared
  runner_pin_unchecked_at_A2      A2 no longer requires the list to pin the frozen runner (the capture tool still is)
  feature_entry_candle_lookahead  SOL momentum uses the close of candle T 00:00 (seen at T 01:00) instead of T-1 23:00
  comparator_window_13_days       the comparator clear window covers 13 days instead of 14
  component_root_not_smallest     union-find keeps the larger CIK as the component key
  decision_window_unchecked       a REGULAR event decided outside 2025-01-02..2026-10-30 is not a MEASUREMENT GATE
  momentum_window_6_days          SOL momentum over 6 days instead of 7 (no look-ahead; a different benchmark)
usage: python3 -B -I adv_mutants_008o_v12.py O_DIR M_DIR P8_DIR WORK_DIR OUT.json [--jobs N]
"""
import concurrent.futures
import importlib.util
import json
import os
import sys

odir, mdir, p8dir, work, outp = sys.argv[1:6]
extra = dict(zip(sys.argv[6::2], sys.argv[7::2]))
os.makedirs(work)
spec = importlib.util.spec_from_file_location('mut12', os.path.join(odir, 'mutate_p008o.py'))
mut = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mut)
MUTANTS = [
    ('record_protocol_unchecked', "record 'protocol' not compared", [
        ("        if rec.get('protocol') != META_RECORD or rec.get('stopped_at') != 'metadata' or rec.get('tools_sha256') != tools \\",
         "        if rec.get('stopped_at') != 'metadata' or rec.get('tools_sha256') != tools \\")]),
    ('runner_pin_unchecked_at_A2', 'A2 does not require the frozen runner', [
        ("""            for nm, fixed in (('p008m.py', P008M_SHA256), (md['plan_name'], PLAN_SHA256), (iname, md['inputs_sha256']),
                              ('capture_008m.py', CAPTURE_SHA256), (RUNNER_NAME, RUNNER_SHA256)):""",
         """            for nm, fixed in (('p008m.py', P008M_SHA256), (md['plan_name'], PLAN_SHA256), (iname, md['inputs_sha256']),
                              ('capture_008m.py', CAPTURE_SHA256)):""")]),
    ('feature_entry_candle_lookahead', 'SOL momentum from the entry candle close (1 h look-ahead)', [
        ("        f1, f8, b1, b8 = T['F'][i - 1], T['F'][i - 1 - WIN], T['B'][i - 1], T['B'][i - 1 - WIN]",
         "        f1, f8, b1, b8 = T['E'][i], T['F'][i - 1 - WIN], T['B'][i - 1], T['B'][i - 1 - WIN]")]),
    ('comparator_window_13_days', 'clear window 13 days', [
        ("            sig['comparator'][i] = int(bool(T['plac'][i]) and not any(T['prim'][j] for j in range(i - HOLD + 1, i + 1)))",
         "            sig['comparator'][i] = int(bool(T['plac'][i]) and not any(T['prim'][j] for j in range(i - HOLD + 2, i + 1)))")]),
    ('component_root_not_smallest', 'component keyed by the larger CIK', [
        ("                    parent[max(a_, b_)] = min(a_, b_)", "                    parent[min(a_, b_)] = max(a_, b_)")]),
    ('decision_window_unchecked', 'decision window not enforced', [
        ("        if not EV0 <= day_key(dd[:10]) <= kday(I_L):", "        if False:")]),
    ('momentum_window_6_days', 'SOL momentum over 6 days', [
        ("        f1, f8, b1, b8 = T['F'][i - 1], T['F'][i - 1 - WIN], T['B'][i - 1], T['B'][i - 1 - WIN]",
         "        f1, f8, b1, b8 = T['F'][i - 1], T['F'][i - WIN], T['B'][i - 1], T['B'][i - 1 - WIN]")]),
]
args = {'--work': work, '--protocol-dir': odir, '--m-dir': mdir, '--p008-dir': p8dir}
with concurrent.futures.ThreadPoolExecutor(max_workers=int(extra.get('--jobs', '1'))) as ex:
    res = list(ex.map(lambda m: mut.run_one(args, m), MUTANTS))
rep = {'python': sys.version.split()[0], 'mutants': res, 'survivors': [m['name'] for m in res if m.get('applied') and not m.get('killed')]}
open(outp, 'w').write(json.dumps(rep, indent=1, sort_keys=True) + '\n')
print(json.dumps({m['name']: (m.get('applied'), m.get('killed'), m.get('failed_checks'), m.get('error')) for m in res}, indent=1))
