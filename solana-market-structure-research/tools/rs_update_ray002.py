import json, sys, datetime, hashlib, os
# Narrow research-sources update for RAY pilot 001 hash correction, addendum A and pilot 002 facts.
# usage: python3 -I rs_update_ray002.py <research-sources.json> <study_dir_on_this_machine>
F, study = sys.argv[1], sys.argv[2]
base = '/Users/thomasou/sol-research-staging-20261115/data/ray-fee-conversion-feasibility-20261115/'
sha = lambda p: hashlib.sha256(open(os.path.join(study, p), 'rb').read()).hexdigest()
raw = open(F, encoding='utf-8').read()
d = json.loads(raw)
assert json.dumps(d, indent=2, ensure_ascii=False) + '\n' == raw, 'round-trip mismatch; aborting'
now = datetime.datetime.now(datetime.timezone.utc).isoformat()
rb = d['research_state']['parallel_studies']['ray_protocol_buyback']
p1 = rb['data_feasibility_pilot_001']
full = sha('raw/ray-pilot-001-raw.json.gz')
assert full.startswith(p1['raw_sha256']) and len(p1['raw_sha256']) < 64, 'pilot 001 raw_sha256 is not a truncated prefix of the file hash'
p1['raw_sha256'] = full
p1['addendum_a'] = {
    'path': base + 'pilot-001-addendum-a.md', 'sha256': sha('pilot-001-addendum-a.md'),
    'qualifications': ['19 of 20 TVL-ranked pools unchanged over about 150 s shows no state change in that window, not that the pools are dead or inactive',
                       'the 102-raw RAY inflow to the buyback holding came from an account owned by PNLCEX..., not from the CLMM collector; it is not collector-attributed']}
S = json.load(open(os.path.join(study, 'pilot-002-summary.json')))
g = S['gates']; run = S['run']; cl = S['collection_link']; sc = S['scale']
rb['collection_link_pilot_002'] = {
    'as_of_utc': now,
    'labels': S['labels'],
    'protocol': {'path': base + 'ray-collection-link-pilot-002.md', 'sha256': sha('ray-collection-link-pilot-002.md'),
                 'freeze': base + 'ray-collection-link-pilot-002.frozen', 'freeze_sha256': sha('ray-collection-link-pilot-002.frozen')},
    'code_sha256': {'worker': sha('ray_pilot_002_worker.js'), 'launcher': sha('ray_pilot_002_launcher.js'), 'decoder': sha('decode_ray_pilot_002.py')},
    'raw_sha256': sha('raw/ray-pilot-002-raw.json.gz'), 'raw_json_sha256': S['raw_json_sha256'],
    'summary': base + 'pilot-002-summary.json', 'summary_sha256': sha('pilot-002-summary.json'),
    'results': base + 'pilot-002-results.md', 'results_sha256': sha('pilot-002-results.md'),
    'run': {'first_send_utc': run['first_send_utc'], 'last_recv_utc': run['last_recv_utc'], 'reads': run['reads'], 'bytes_received': run['bytes_received'],
            'wall_s': run['wall_s'], 'http_status_counts': run['http_status_counts'], 'stop_reason': S['stopped'], 'tx_stage': S['tx_stage'], 'bounds_ok': run['bounds_ok']},
    'gates': {'R1_identity': g['R1_identity']['pass'], 'R2_coverage': g['R2_coverage']['pass'], 'R3a': g['R3_availability']['R3a_target_scope_pass'],
              'R3b': g['R3_availability']['R3b_full_scope_pass'], 'R4_reconciliation': g['R4_reconciliation']['pass'], 'R5_window_reconciliation': g['R5_window_reconciliation']['pass']},
    'collection_link': {k: cl[k] for k in ('collect_transactions', 'protocol_legs', 'protocol_legs_linked', 'fund_legs', 'creator_legs', 'panel_protocol_legs', 'signer_roles', 'completeness')},
    'components': S['components'],
    'panel_rule': 'first 20 CLMM/CPMM items of one list-v2 page sorted by fee24h desc; revised exploratory rule after pilot 001, not all fees or an untouched universe',
    'scale_descriptive_only': {'quotes': [{k: q.get(k) for k in ('usdc_in', 'buy_usdc_per_ray', 'sell_usdc_per_ray', 'sequential_round_trip_frac')} for q in sc['quotes']],
                               'acquisitions_observed': sc['acquisitions_observed'], 'window_totals': sc.get('window_totals')},
    'not_established': 'no forecast, PnL, fills, 30-180 min P90 flow distribution, edge or income; sequential quotes are not fills',
    'earlier_negative_results_preserved': True, 'financial_actions': 0}
srcs = {x['id']: x for x in d['sources']}
pn = srcs['publicnode_public_solana_rpc']
by = run['reads_by_stage']
if all(by.get(k) for k in ('S3', 'S7', 'S8')) and S['stopped'] is None and set(run['http_status_counts']) == {'200'}:
    pn['latest_ray002'] = {'verified': 'getMultipleAccounts (jsonParsed token accounts; base64 pool and config accounts), getSignaturesForAddress (limit 1000) and getTransaction (jsonParsed, maxSupportedTransactionVersion 0) from the built-in browser at <= 1 request/s',
                           'not_used': 'getTokenAccountsByOwner (unverified on this endpoint)', 'use': 'ray-fee-conversion-feasibility pilot 002'}
ra = srcs['raydium_api_v3_public']
if by.get('S1') == 1 and S['discovery'].get('success'):
    ra['latest_ray002'] = {'verified': 'GET /pools/info/list-v2?size=100&hasReward=false&sortField=fee24h&sortType=desc returned success with %d items (1 request)' % S['discovery']['page_items'],
                           'use': 'ray-fee-conversion-feasibility pilot 002 panel'}
    ra['last_verified_date'] = now[:10]
jq = srcs['jupiter_public_quote_api']
if by.get('S9') == 4:
    jq['lite_api_quote_use_ray002'] = {'endpoint': 'https://lite-api.jup.ag/swap/v1/quote', 'calls': 4, 'spacing_s_min': 3.0,
                                       'note': 'USDC<->RAY quotes only, sent outside the LST recorder Jupiter bursts so the combined keyless rate stays under the documented 0.5 RPS; no wallet, signing or execution',
                                       'use': 'ray-fee-conversion-feasibility pilot 002 scale'}
d['last_updated_at_utc'] = now
out = json.dumps(d, indent=2, ensure_ascii=False) + '\n'
json.loads(out)
open(F, 'w', encoding='utf-8').write(out)
print('ok', full, len(d['sources']), 'sources')
