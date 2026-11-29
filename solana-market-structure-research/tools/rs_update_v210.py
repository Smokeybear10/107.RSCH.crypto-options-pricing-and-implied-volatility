#!/usr/bin/env python3
"""Narrow research-sources update (verified research and provenance facts only): recorder 2.1.0 and its offline tests,
rule v2 (PROPOSED), the proposed dq-003 pilot, the dq-001 freeze-pin qualification, the dq-002 pin check, review
qualifications of timing diagnostic 001 and rule v1, and the pinned official slot target (standard library only;
refuses to run twice; never removes a key; hashes computed from the files on disk).

usage: python3 -I rs_update_v210.py <research-sources.json> <staging root>
"""
import datetime, hashlib, json, os, sys

p, root = sys.argv[1], sys.argv[2]
raw = open(p, encoding='utf-8').read()
d = json.loads(raw)
assert json.dumps(d, indent=2, ensure_ascii=False) + '\n' == raw, 'format round-trip failed; refusing to edit'
v = d['research_state']['parallel_studies']['sol_lst_discount_state']
r = v['recorder_v2']
for k in ('version_2_1_0', 'clock_coverage_calibration_rule_v2', 'pilot_dq_003_native_proposed', 'official_slot_target'):
    assert k not in r, 'already updated: ' + k
REL = 'data/lst-recorder-v2-20261115/'
MAC = '/Users/thomasou/sol-research-staging-20261115/' + REL


def sha(rel): return hashlib.sha256(open(os.path.join(root, REL, rel), 'rb').read()).hexdigest()


def pins(frozen_rel):
    ok = bad = 0; badf = []
    for line in open(os.path.join(root, REL, frozen_rel), encoding='utf-8'):
        parts = line.strip().split('  ')
        if len(parts) == 2 and len(parts[0]) == 64:
            if sha(parts[1]) == parts[0]: ok += 1
            else: bad += 1; badf.append(parts[1])
    return ok, bad, badf


tests = {}
for n in ('cloud-py31020', 'cloud-py31318', 'mac-vm-py31012'):
    t = json.load(open(os.path.join(root, REL, 'offline-checks/test-recorder-v2.1.0-%s.json' % n), encoding='utf-8'))
    assert t['all_pass'], n
    tests[n] = {'python': t['python'], 'passed': t['passed'], 'total': t['total'], 'runs': t['runs'], 'sha256': sha('offline-checks/test-recorder-v2.1.0-%s.json' % n)}
ok1, bad1, badf1 = pins('pilot-dq-001.frozen'); ok2, bad2, _ = pins('pilot-dq-002-native.frozen')
assert (ok1, bad1, badf1) == (8, 1, ['README.md']) and (ok2, bad2) == (7, 0), (ok1, bad1, badf1, ok2, bad2)
now = datetime.datetime.now(datetime.timezone.utc).isoformat()

r['official_slot_target'] = {
    'fact': 'mainnet target slot time 200 ms (SIMD-0525), final stage active from epoch 1053 (slot 454,896,000) on 2026-10-09 at about 14:35 UTC; 432,000 slots per epoch',
    'source': 'https://solana.com/upgrades/reduced-slot-times', 'verified': 'read by Claude 2026-11-15; re-verified by root 2026-11-15',
    'role_in_rule_v2': 'pinned operating assumption; no preflight read attests it'}
r['pilot_dq_001']['freeze_pin_status'] = ('8/9 pins match (re-checked 2026-11-15; root reported the same): the living folder README.md pinned f685df84... changed after '
                                          'the 18:09:39Z freeze during documentation updates (first at 19:21:21Z); code, config, protocol, tests and offline-check pins '
                                          'match; dq-001 never ran; nothing restored or rewritten')
r['pilot_dq_001']['provenance_note'] = {'path': MAC + 'pilot-dq-001-freeze-provenance-note.md', 'sha256': sha('pilot-dq-001-freeze-provenance-note.md')}
r['pilot_dq_002_native']['freeze_pin_status'] = '7/7 pins match (re-checked 2026-11-15 by Claude; root reported the same)'
r['timing_diagnostic_001']['independent_replay'] = 'root reproduced the JSON and report byte for byte (reported 2026-11-15)'
r['timing_diagnostic_001']['review_qualifications'] = [
    'the four rates are cross-checks, not independent sources: most share PublicNode or chain history',
    'the v1 design-check replay (0/325 and 41/42) is design fit on exposed rec24 data, not holdout validation or proof of native Python suspend behavior',
    "its 'suspended' intervals are clock-divergence intervals, not confirmed OS sleep",
    'cf-cache-status DYNAMIC rules out the Cloudflare edge cache only, not every upstream cache']
r['clock_coverage_calibration_rule_v1']['superseded_by'] = 'clock_coverage_calibration_rule_v2 (proposal); v1 files preserved unchanged'
r['clock_coverage_calibration_rule_v1']['review_findings'] = [
    'its P0 formula reduces to absoluteSlot - slotIndex == 432,000 x epoch (epoch-counter consistency) and cannot attest the 200 ms activation',
    'up to 20 step-downs per block-time point: worst case 44 preflight reads plus 52 scheduled, above the 60-read budget']
r['clock_coverage_calibration_rule_v2'] = {
    'path_md': MAC + 'clock-coverage-calibration-rule-v2.md', 'md_sha256': sha('clock-coverage-calibration-rule-v2.md'),
    'path_json': MAC + 'clock-coverage-calibration-rule-v2.json', 'json_sha256': sha('clock-coverage-calibration-rule-v2.json'),
    'status': 'PROPOSED_NOT_REVIEWED_NOT_FROZEN_NO_RUN_AUTHORIZED',
    'budget': '8 preflight + 52 unchanged scheduled = 60 reads; preflight <= 120 s, collection 600 s, total <= 720 s; 5 MB (preflight <= 100 kB); 5 GB free; study <= 100 MB',
    'open_items_for_root': 'verify the listed getBlockTime null/-32004/-32007/-32009 cases and the cf-cache-status cached values against primary sources; re-read the official target on the freeze day; run the mocked tests under native CPython 3.10.21'}
r['version_2_1_0'] = {
    'code_sha256': {'lst_recorder_v2_1_0.py': sha('lst_recorder_v2_1_0.py'), 'verify_run_v2_1_0.py': sha('verify_run_v2_1_0.py'), 'test_recorder_v2_1_0.py': sha('test_recorder_v2_1_0.py')},
    'offline_tests': tests,
    'scope': 'mocked endpoints and loopback only; no public request, API preflight, real sleep or power change',
    'status': 'OFFLINE_TESTS_PASS_NOT_REVIEWED_NOT_FROZEN_NOT_RUN'}
r['pilot_dq_003_native_proposed'] = {
    'protocol': MAC + 'pilot-dq-003-native.PROPOSED.md', 'protocol_sha256': sha('pilot-dq-003-native.PROPOSED.md'),
    'config': MAC + 'pilot-dq-003-native.PROPOSED.config.json', 'config_sha256': sha('pilot-dq-003-native.PROPOSED.config.json'),
    'status': 'PROPOSED_FOR_ROOT_REVIEW_NOT_FROZEN_NOT_RUN',
    'schedule': 'unchanged dq-002 endpoints, universe, sizes, series and caps; 52 scheduled reads'}
r['status'] = 'V2_1_0_OFFLINE_TESTS_PASS_RULE_V2_AND_DQ003_PROPOSED_AWAITING_ROOT_REVIEW_NO_RUN'
v['next_gate'] = ('root review of clock-coverage-calibration-rule-v2, recorder and verifier 2.1.0 and the proposed dq-003 pilot; then a separately frozen and '
                  'explicitly approved data-quality pilot before any new signal test; dq-001 NOT RUN and dq-002-native DATA-QUALITY FAIL stay as recorded; no run launched')
v['as_of_utc'] = now
d['last_updated_at_utc'] = now
out = json.dumps(d, indent=2, ensure_ascii=False) + '\n'
json.loads(out)
open(p, 'w', encoding='utf-8').write(out)
print('research-sources updated', hashlib.sha256(out.encode('utf-8')).hexdigest(), len(d['sources']), 'sources', len(d['research_state']['parallel_studies']), 'studies')
