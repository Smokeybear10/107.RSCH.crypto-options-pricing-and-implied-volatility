import json, sys, datetime, hashlib, os
# Narrow research-sources update: RAY pilot 002 addendum A + proposal 002 status/hash, Morpho Midnight probe 001 study, two new sources.
# usage: python3 -I rs_update_morpho001.py <research-sources.json> <staging_root_on_this_machine>
F, root = sys.argv[1], sys.argv[2]
base = '/Users/thomasou/sol-research-staging-20261115/data/'
sha = lambda p: hashlib.sha256(open(os.path.join(root, 'data', p), 'rb').read()).hexdigest()
raw = open(F, encoding='utf-8').read()
d = json.loads(raw)
assert json.dumps(d, indent=2, ensure_ascii=False) + '\n' == raw, 'round-trip mismatch; aborting'
now = datetime.datetime.now(datetime.timezone.utc).isoformat()
ps = d['research_state']['parallel_studies']
ray = 'ray-fee-conversion-feasibility-20261115/'
c2 = ps['ray_protocol_buyback']['collection_link_pilot_002']
assert 'addendum_a' not in c2 and 'proposal_002' not in c2, 'already updated'
c2['independent_review_reported'] = 'all pilot 002 fields, 8/8 freeze and 39/39 artifact hashes reproduced; 40 reads/1.952 MB/775 s; 9 swaps totaling 57.162150 RAY'
c2['addendum_a'] = {'path': base + ray + 'pilot-002-addendum-a.md', 'sha256': sha(ray + 'pilot-002-addendum-a.md'),
                    'qualifications': ['exact canonical-account NET reconciliation cannot exclude missed offsetting GROSS activity; upper-edge freshness unverified for 8 of 9 lists; gross completeness provider-conditional',
                                       'USDC paid and acquired RAY describe the same purchases; value the flow once',
                                       '12 minutes is not a decisive economic rejection']}
c2['proposal_002'] = {'path': base + ray + 'proposal-ray-conversion-flow-test-002.md', 'sha256': sha(ray + 'proposal-ray-conversion-flow-test-002.md'),
                      'status': 'NOT_READY_TO_FREEZE_NOT_STARTED',
                      'addendum': {'path': base + ray + 'proposal-ray-conversion-flow-test-002-addendum-a.md', 'sha256': sha(ray + 'proposal-ray-conversion-flow-test-002-addendum-a.md')},
                      'review_findings': ['STOP-ECON double-counts USDC paid plus marked acquired RAY', 'linear impact from one $1k/$10k quote is not a valid market-impact bound',
                                          'three day blocks too few; training/warm-up, primary horizon and paper entry rule unspecified']}
mm = 'morpho-midnight-maturity-liquidation-20261115/'
S = json.load(open(os.path.join(root, 'data', mm + 'probe-001-summary.json')))
ps['morpho_midnight_maturity_liquidation'] = {
    'as_of_utc': now,
    'status': 'PROBE001_SCHEMA_PASS_PRESENCE_ONE_DUST_POSITION_DATA_FEASIBILITY_ONLY',
    'relation': 'Same economic family as kamino_maturity_liquidation_screen (scheduled-maturity liquidation incentive); different venue and rule set; not industry novelty or a new economic family; competition may erase all surplus.',
    'protocol': {'path': base + mm + 'probe-001.md', 'sha256': sha(mm + 'probe-001.md'), 'freeze': base + mm + 'probe-001.frozen', 'freeze_sha256': sha(mm + 'probe-001.frozen'), 'frozen_utc': '2026-11-15T09:17:14Z'},
    'code_sha256': {'worker': sha(mm + 'morpho_probe_001_worker.js'), 'launcher': sha(mm + 'morpho_probe_001_launcher.js'), 'decoder': sha(mm + 'decode_probe_001.py'), 'keccak_abi': sha(mm + 'keccak_abi.py')},
    'pinned_sources': {'midnight_repo': 'morpho-org/midnight@1abf68fcd9e9cb6ae6131f32f1bc7b8850dbbdca', 'sdk_repo': 'morpho-org/sdks@56f1ed62827a7aab39d979c0143d1fbf970c37ca',
                       'sources_sha256sums': sha(mm + 'sources-SHA256SUMS.txt')},
    'raw_sha256': S['raw_file_sha256'], 'summary_sha256': sha(mm + 'probe-001-summary.json'),
    'results': {'path': base + mm + 'probe-001-results.md', 'sha256': sha(mm + 'probe-001-results.md')},
    'run': {'first_send_utc': S['run']['first_send_utc'], 'reads': S['run']['reads'], 'api_reads': S['run']['api_reads'], 'rpc_reads': S['run']['rpc_reads'],
            'bytes_received': S['run']['bytes_received'], 'wall_s': S['run']['wall_s'], 'http_status_counts': S['run']['http_status_counts'], 'stop_reason': S['stopped'], 'bounds_ok': S['run']['bounds_ok']},
    'labels': S['labels'],
    'verified_facts': [
        'Base Midnight 0xAdedD8ab6dE832766Fedf0FaC4992E5C4D3EA18A: market id re-derived from on-chain market code (CREATE2-style keccak) equals API id; docs tutorial address 0x2F7a3AA7... is stale',
        'focus market params on-chain equal API: USDC loan, WETH collateral, LLTV 0.915, cursor 0.3 (maxLif 1.026167), zero enter/liquidator gates; USDC 6 / WETH 18 decimals',
        'API last_indexed_block 22 blocks behind head at probe time; focus debt/collateral equal on-chain at head block',
        'one post-maturity partial_liquidation event 33m37s after maturity (post_maturity_mode true) contradicts the concept page "no partial liquidation"; source HEAD also allows partial',
        'frozen sample (single-collateral WETH) = 4 tiny unlisted markets (0-3.5 USDC units); listed markets on the page are WETH+USDC dual-collateral and were excluded by rule',
        'only current matured unpaid debt: 43 raw units (0.000043 USDC) with ~$0.26 WETH collateral, 15.8 days after maturity (dust, economically nil)'],
    'not_established': 'auction survival, clearing speed, competition, executable profit (collateral exit, gas, latency, failed attempts), deployed bytecode equals source, U.S. trading eligibility',
    'falsification_test_proposal': {'path': base + mm + 'probe-001-falsification-test-proposal.md', 'sha256': sha(mm + 'probe-001-falsification-test-proposal.md'), 'status': 'NOT_STARTED'},
    'financial_actions': 0, 'active_recorder': False}
srcs = {x['id']: x for x in d['sources']}
assert 'morpho_midnight_api_public' not in srcs and 'base_public_rpc' not in srcs
d['sources'].append({'id': 'morpho_midnight_api_public', 'name': 'Morpho Midnight public REST API (no key)', 'status': 'anonymous_rest_reads_verified_from_built_in_browser',
                     'last_verified_date': now[:10], 'endpoint': 'https://api.morpho.org/v0/midnight', 'credentials_required': False, 'read_only': True,
                     'official_urls': ['https://docs.morpho.org/developers/midnight/tutorials/get-data/', 'https://docs.morpho.org/api/', 'https://docs.morpho.org/api/midnight/markets/list-markets/',
                                       'https://docs.morpho.org/api/midnight/positions/list-market-positions/', 'https://morpho.org/terms-of-use'],
                     'documented_limits': '750 requests/minute per IP (429, Retry-After 600); severe abuse 3,334 per 10 minutes per IP leads to a 7-day block',
                     'terms_note': 'Terms of use version 11 Sep 2026: Restricted Territories are comprehensive-sanction territories; U.S. persons not named; prohibits substantial database extraction. No legal or eligibility conclusion.',
                     'verified': 'list markets (chain/loan/collateral/liquidator-gate/maturity filters, sort by maturity), market positions (types=borrow, debt_gte, active_only omitted), market state (last_indexed_block), market transactions (event_types); CORS works from the built-in browser',
                     'semantics': 'active_only=true drops matured markets/positions; total_units is units, not debt; position debt is loan-token units owed',
                     'use': 'morpho_midnight_maturity_liquidation probe 001 (8 reads)'})
d['sources'].append({'id': 'base_public_rpc', 'name': 'Base mainnet public RPC (mainnet.base.org)', 'status': 'public_reads_verified_best_effort', 'last_verified_date': now[:10],
                     'endpoint': 'https://mainnet.base.org', 'chain_id': 8453, 'credentials_required': False, 'read_only': True,
                     'official_urls': ['https://docs.base.org/base-chain/quickstart/connecting-to-base'],
                     'documented_limits': 'free, rate limited, best effort, not for production; read-request limit lowered 2026-10-08 (no numbers published)',
                     'verified': 'eth_chainId, eth_getBlockByNumber, eth_getCode, eth_call (pinned to a block), eth_gasPrice from the built-in browser (10 reads)',
                     'use': 'morpho_midnight_maturity_liquidation probe 001'})
d['last_updated_at_utc'] = now
out = json.dumps(d, indent=2, ensure_ascii=False) + '\n'
json.loads(out)
open(F, 'w', encoding='utf-8').write(out)
print('ok', len(d['sources']), 'sources', len(ps), 'studies')
