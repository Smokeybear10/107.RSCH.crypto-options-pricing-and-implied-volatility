import json, sys, datetime, hashlib, os
# Narrow research-sources update: LST 005b closed STOP-DATA (recording failure, mechanism untested), file-backed recorder v2
# prepared, and Midnight probe 002 addendum A qualifications. No outcome, price or alpha field is written.
# usage: python3 -I rs_update_lst_stopdata.py <research-sources.json> <staging_root_on_this_machine>
F, root = sys.argv[1], sys.argv[2]
base = '/Users/thomasou/sol-research-staging-20261115/data/'
lst, mm, v2 = 'sol-lst-discount-state-20261115/', 'morpho-midnight-maturity-liquidation-20261115/', 'lst-recorder-v2-20261115/'
sha = lambda p: hashlib.sha256(open(os.path.join(root, 'data', p), 'rb').read()).hexdigest()
raw = open(F, encoding='utf-8').read()
d = json.loads(raw)
assert json.dumps(d, indent=2, ensure_ascii=False) + '\n' == raw, 'round-trip mismatch; aborting'
now = datetime.datetime.now(datetime.timezone.utc).isoformat()
ps = d['research_state']['parallel_studies']
L = ps['sol_lst_discount_state']
assert 'stop_data_closure' not in L, 'already updated'
A = json.load(open(os.path.join(root, 'data', lst, 'stop-data-audit-005b.json')))
RS = json.load(open(os.path.join(root, 'data', lst, 'recorder-status.json')))
T = RS['terminal_status']
L['as_of_utc'] = now
L['status'] = 'STOP_DATA_RECORDING_FAILURE_005B_IRRECOVERABLE_MECHANISM_UNTESTED'
L['verified_alpha'] = False
L['stop_data_closure'] = {
    'stop_utc': T['stop_utc'], 'stop_reason': T['stop_reason'], 'configured_end_unchanged': T['configured_end_utc_unchanged'],
    'report': {'path': base + lst + 'stop-data-report-005b.md', 'sha256': sha(lst + 'stop-data-report-005b.md')},
    'audit': {'path': base + lst + 'stop-data-audit-005b.json', 'sha256': sha(lst + 'stop-data-audit-005b.json'),
              'script': base + lst + 'stop_data_audit_005b.py', 'script_sha256': sha(lst + 'stop_data_audit_005b.py'),
              'reads': 'metadata only (seq, stream, label, times, HTTP status, meta.cyc/lst/dir/sz/kind); no body, url, amount, price, target or forecast'},
    'final_counts': T['final_counts_full_denominators'],
    'bound_at_last_live_export': 'max final pairs 216/284 per LST (need 256) and state 1051/1420 (need 1349) even with every remaining sample perfect; 6-cycle (35-min gap) quote run 12:05-12:30Z for all three LSTs',
    'cause': 'browser-memory recorder in a hidden pane; Mac sleep suspended timers 09:33Z to about 16:10Z; loops resume at nextAligned(now), so closed cycles were skipped, not backfilled',
    'records_and_segments': {'records': T['records'], 'segments_verified_on_mac': T['segments_ingested_and_verified']},
    'not_done': T['not_done'], 'outcomes_computed': False,
    'future_messages': 'scheduled checkpoints only re-verify the terminal state; never run original 005 or any 005b/005c analysis for decisions'}
L['next_gate'] = 'file-backed recorder v2 data-quality pilot dq-001 before any new signal test (data/lst-recorder-v2-20261115/)'
L['recorder_v2'] = {'path': base + v2, 'version': '2.0.0',
                    'code_sha256': {f: sha(v2 + f) for f in ('lst_recorder_v2.py', 'verify_run_v2.py', 'test_recorder_v2.py', 'integration_localhost_v2.py')},
                    'offline_checks': '22/22 mocked tests (clock jumps, suspend, frozen-clock pause, stall, partial-write crash, duplicate starts, request/byte/disk/study/wall caps, spacing) under the Mac VM Python 3.10.12 and cloud 3.10/3.11/3.13; localhost real-clock urllib integration passes (clean run PASS; 429 stops after 6 requests, no retry); staging mount supports O_EXCL, append+fsync, dir fsync, flock',
                    'pilot_dq_001': {'freeze': base + v2 + 'pilot-dq-001.frozen', 'freeze_sha256': sha(v2 + 'pilot-dq-001.frozen'),
                                     'result': base + v2 + 'pilot-dq-001-result.md', 'result_sha256': sha(v2 + 'pilot-dq-001-result.md'),
                                     'status': 'NOT_RUN_DATA_GATE: no native host from this session keeps a process alive 10 minutes (Cowork VM ends every process when its call ends, <=180 s; one-shot cgroups); 0 public reads; egress not tested; no account, paid API or browser fallback added'},
                    'status': 'PREPARED_OFFLINE_CHECKS_PASS_PILOT_DATA_GATE'}
M = ps['morpho_midnight_maturity_liquidation']['probe_002']
assert 'addendum_a' not in M
M['independent_audit_reported'] = '11/11 freeze, 6/6 source and 46/46 artifact hashes; pure decoder replay reproduces the summary'
M['addendum_a'] = {'path': base + mm + 'probe-002-addendum-a.md', 'sha256': sha(mm + 'probe-002-addendum-a.md'),
                   'qualifications': ['the two Nov 27 borrowers are not currently liquidatable (LTV 0.475/0.644 vs LLTV 0.86) and may repay or net; not events or candidates',
                                      'the ~$0.003 is one third-party tx recorded L2 execution + L1 data fee, conditional on no extra operator fee (receipt has no operator-fee fields), at today\'s price; not our cost',
                                      'take/netting reconstruction needs whole-block, transaction-order reconciliation (all Take/Repay/Liquidate logs in order plus pinned pre/post debt)',
                                      'no maturity schedule, recorder or larger census now']}
d['last_updated_at_utc'] = now
out = json.dumps(d, indent=2, ensure_ascii=False) + '\n'
json.loads(out)
open(F, 'w', encoding='utf-8').write(out)
print('ok', len(d['sources']), 'sources', len(ps), 'studies')
