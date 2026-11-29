#!/usr/bin/env python3
"""Narrow research-sources update: verified native route, pilot-dq-002-native DATA-QUALITY FAIL, timing diagnostic 001 and
the PROPOSED clock/coverage calibration rule v1 (standard library only; refuses to run twice; never removes a key).

usage: python3 -I rs_update_timing001.py <research-sources.json> <staging root>
Hashes are computed from the files on disk at run time. Only research_state.parallel_studies.sol_lst_discount_state
(recorder_v2, next_gate, as_of_utc) and the top-level last_updated_at_utc are changed.
"""
import datetime, hashlib, json, os, sys

p, root = sys.argv[1], sys.argv[2]
raw = open(p, encoding='utf-8').read()
d = json.loads(raw)
assert json.dumps(d, indent=2, ensure_ascii=False) + '\n' == raw, 'format round-trip failed; refusing to edit'
v = d['research_state']['parallel_studies']['sol_lst_discount_state']
r = v['recorder_v2']
for k in ('version_2_0_1', 'native_route', 'pilot_dq_002_native', 'timing_diagnostic_001', 'clock_coverage_calibration_rule_v1'):
    assert k not in r, 'already updated: ' + k
REL = 'data/lst-recorder-v2-20261115/'
MAC = '/Users/thomasou/sol-research-staging-20261115/' + REL


def sha(rel): return hashlib.sha256(open(os.path.join(root, REL, rel), 'rb').read()).hexdigest()


td = json.load(open(os.path.join(root, REL, 'timing-diagnostic-001/timing-diagnostic-001.json'), encoding='utf-8'))
D = td['decision']; ref = D['references_slots_per_s']; rep = td['rec24']['frozen_band_replay_on_rec24_healthy']
pre = json.load(open(os.path.join(root, REL, 'offline-2.0.1-preflight.json'), encoding='utf-8'))
life = json.load(open(os.path.join(root, REL, 'native-route-lifetime-preflight-001.json'), encoding='utf-8'))
acc = json.load(open(os.path.join(root, REL, 'pilot-dq-002-native-independent-acceptance.json'), encoding='utf-8'))
assert acc['verdict'] == 'DATA-QUALITY FAIL' and acc['stop_reason'] == 'GUARD_SLOT_RATE_ANOMALY'
assert D['verdict_label'] == 'NOT_JUSTIFIED'
now = datetime.datetime.now(datetime.timezone.utc).isoformat()

r['version_2_0_1'] = {
    'author': 'root and an independent code agent (not this Claude session)',
    'code_sha256': {'lst_recorder_v2_0_1.py': sha('lst_recorder_v2_0_1.py'), 'test_recorder_v2_0_1.py': sha('test_recorder_v2_0_1.py')},
    'fixes': 'stale send deadlines after fsync/checkpoint (deadline re-checked before each send); hidden urllib redirects (a redirect is recorded once, then the run stops)',
    'offline_checks': '%d/%d under native CPython %s (%s)' % (pre['tests_passed'], pre['tests_total'], life['python_version'], pre['reported_by']),
    'evidence': {'path': MAC + 'offline-2.0.1-preflight.json', 'sha256': sha('offline-2.0.1-preflight.json')}}
r['native_route'] = {
    'status': 'VERIFIED_NETWORK_FREE_LIFETIME_210S',
    'python': 'native CPython %s (uv-managed, macOS aarch64)' % life['python_version'],
    'platform': life['platform'],
    'route': life['route'],
    'lifetime': 'a network-free process survived %.3f s, beyond the 180-s Claude device bridge' % life['observed_tick_elapsed_seconds'][-1],
    'evidence': {'path': MAC + 'native-route-lifetime-preflight-001.json', 'sha256': sha('native-route-lifetime-preflight-001.json')},
    'endpoints_reached_in_dq002': 'PublicNode RPC (getMultipleAccounts, getEpochInfo), Jupiter lite-api quote, GeckoTerminal, Coinbase Exchange ticker: %d reads, all HTTP 200' % acc['actual_reads'],
    'limits': 'a full 600-s run is not established; no boot clock (CLOCK_BOOTTIME is Linux-only), so suspend detection relies on wall-versus-monotonic divergence '
              '(Python documents macOS time.monotonic as mach_absolute_time, which Apple documents as not incrementing during sleep; not yet observed on this route); '
              'no power or security setting changed'}
r['pilot_dq_002_native'] = {
    'freeze': MAC + 'pilot-dq-002-native.frozen', 'freeze_sha256': sha('pilot-dq-002-native.frozen'), 'frozen_utc': '2026-11-15T18:44:19Z',
    'protocol': MAC + 'pilot-dq-002-native.md', 'protocol_sha256': sha('pilot-dq-002-native.md'),
    'config_sha256': sha('pilot-dq-002-native.config.json'),
    'result': MAC + 'pilot-dq-002-native-result.md', 'result_sha256': sha('pilot-dq-002-native-result.md'),
    'independent_acceptance_sha256': sha('pilot-dq-002-native-independent-acceptance.json'), 'verifier_sha256': sha('pilot-dq-002-native-verifier.json'),
    'run_dir': MAC + 'runs/pilot-dq-002-native/', 'journal_sha256': sha('runs/pilot-dq-002-native/journal-000.ndjson'),
    'stopped_sha256': sha('runs/pilot-dq-002-native/STOPPED.json'),
    'status': 'DATA_QUALITY_FAIL_GUARD_SLOT_RATE_ANOMALY',
    'observed': 'one live attempt, stopped cleanly after %.3f s monotonic; %d of %d planned reads, %s bytes, all HTTP 200; two state samples %d slots apart over %.3f s = %.3f slots/s, above the frozen 4.0 maximum' % (
        acc['actual_elapsed_mono_s'], acc['actual_reads'], acc['planned_reads'], '{:,}'.format(acc['received_bytes']),
        acc['guard_detail']['dslot'], acc['guard_detail']['dt_s'], acc['guard_detail']['slots_per_s']),
    'not': 'not a 600-s success, not a provider fault, no evidence about LST trading; no threshold widened, no retry or replacement run'}
r['timing_diagnostic_001'] = {
    'path': MAC + 'timing-diagnostic-001/',
    'script_sha256': sha('timing-diagnostic-001/timing_diagnostic_001.py'), 'json_sha256': sha('timing-diagnostic-001/timing-diagnostic-001.json'),
    'report_sha256': sha('timing-diagnostic-001/timing-diagnostic-001.md'),
    'reads': 'already-recorded clock fields only (rec24 state context slots, getEpochInfo, getRecentPerformanceSamples, getBlockTime and receipt times; pilot-002 '
             'recorder-extracted slots, times and headers) plus official documentation; no data-provider request, no price or quote body',
    'verdict': D['verdict_label'],
    'finding': ('absolute [1.5, 4.0] slots/s band not justified under the official 200 ms slots (since epoch 1053, 2026-10-09; 5.0 nominal): rec24 healthy minutes %.3f, '
                'performance samples %.3f, getBlockTime %.3f, official-schedule anchor %.3f (spread %.1f%%); the band trips %d/%d healthy rec24 minutes; the pilot reading %.3f '
                'is inside the rec24 healthy range; wall, monotonic, server Date and chain time agree; the ceiling matches the pre-reduction 400 ms regime (2.5 nominal)') % (
        ref['rec24_state_healthy_median_mono'], ref['rec24_perf_samples_median'], ref['rec24_chain_time_median'], ref['official_schedule_anchor_mean_since_2026_10_09'],
        100 * D['reference_spread_rel'], rep['above_max'] + rep['below_min'], rep['n'], D['pilot_rate_mono']),
    'replay': 'byte-identical JSON and report from the Mac VM Python 3.10.12 and cloud Python 3.13',
    'official_sources': td['official_docs_read_2026_11_15']}
r['clock_coverage_calibration_rule_v1'] = {
    'path_md': MAC + 'clock-coverage-calibration-rule-v1.md', 'md_sha256': sha('clock-coverage-calibration-rule-v1.md'),
    'path_json': MAC + 'clock-coverage-calibration-rule-v1.json', 'json_sha256': sha('clock-coverage-calibration-rule-v1.json'),
    'status': 'PROPOSED_NOT_IMPLEMENTED_NOT_FROZEN_NO_RUN_AUTHORIZED',
    'summary': 'per-run preflight calibration from independent timing sources (performance samples, getBlockTime over >= 1,000 s, official schedule and epoch check, server '
               'Date and chain-versus-wall checks, suspend-detector check), frozen before t0; interval guard on both the monotonic and wall bases with a max(25 slots, 5%) '
               'allowance; elapsed-time audit (monotonic, wall, chain, server Date) at every checkpoint; fixed denominators; pilot-dq-002-native set no threshold and stays FAIL'}
r['status'] = 'DQ002_NATIVE_DATA_QUALITY_FAIL_SLOT_BAND_NOT_JUSTIFIED_RULE_V1_PROPOSED_NO_RUN'
v['next_gate'] = ('a new recorder version implementing clock-coverage-calibration-rule-v1 with its offline tests, then a separately frozen and reviewed data-quality pilot, '
                  'before any new signal test; dq-001 NOT RUN and dq-002-native DATA-QUALITY FAIL stay as recorded; no run launched')
v['as_of_utc'] = now
d['last_updated_at_utc'] = now
out = json.dumps(d, indent=2, ensure_ascii=False) + '\n'
json.loads(out)
open(p, 'w', encoding='utf-8').write(out)
print('research-sources updated', hashlib.sha256(out.encode('utf-8')).hexdigest(), len(d['sources']), 'sources', len(d['research_state']['parallel_studies']), 'studies')
