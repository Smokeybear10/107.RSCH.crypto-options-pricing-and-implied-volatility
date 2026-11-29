import json, sys, datetime
F, inst, start_utc, end_utc, pilot_json = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5]
raw = open(F, encoding='utf-8').read()
d = json.loads(raw)
assert json.dumps(d, indent=2, ensure_ascii=False) + '\n' == raw, 'round-trip mismatch; aborting'
now = datetime.datetime.now(datetime.timezone.utc).isoformat()
ps = d['research_state']['parallel_studies']
sq = ps['sol_retail_positioning_squeeze']
base = '/Users/thomasou/sol-research-staging-20261115/data/'
sq['addendum_004a'] = {
    'path': base + 'sol-retail-positioning-squeeze-20261115/addendum-004a.md',
    'sha256': '36e82ed20949eed0c0f6b2600f067b1c5cc3bfb2d445e2b846d4d455ddb53f6e',
    'decision_unchanged': 'NOT SUPPORTED, 3 of 8 gates',
    'independent_replay_reported': '177 trades, 0 mismatches, $1000 -> $853.53; second half and best-5 removal fail',
    'qualifications': [
        'count_long_short_ratio counts accounts; it does not measure net notional exposure, leverage, retail identity or forced short covering',
        'B1 clock-only was computed over 42,259 overlapping 48h windows although the protocol says baselines are non-overlapping; descriptive only, no gate uses B1',
        'cash ledger uses proportional costs, full reinvestment and no borrowing; real fees, fills, eligibility and intra-holding losses unverified',
        'one 6-minute cost snapshot is not a stress-cost distribution; a negative sequential quote round trip is not executable arbitrage']}
sq['rejected_before_testing_meaning'] = 'Data gate (missing free history), not an economic rejection; neither RAY nor LST mechanism was tested in lead-ranking-003.'
sq['next_gate'] = 'Superseded by sol_lst_discount_state (forward LST state recorder, protocol 005).'
pilot = json.load(open(pilot_json))
ps['sol_lst_discount_state'] = {
    'as_of_utc': now,
    'status': 'PROTOCOL005_FROZEN_PILOT_PASSED_24H_RECORDING_RUNNING_NO_RESULT_YET',
    'hypothesis': ('SPL stake-pool LST discount to redemption value is a liquidity-constrained arbitrage spread: selling beyond the public '
                   'liquid reserve should widen the accrual-adjusted discount, which then narrows over 30-180 min; pool state (reserve vs selling, '
                   'time to epoch boundary) should predict next-hour discount change and redemptions beyond current level and recent flow.'),
    'choice_vs_ray': ('RAY fee-accrual forecast not chosen: forecasting input needs program-wide enumeration of uncollected protocol fees '
                      '(PublicNode caps getMultipleAccounts at 10 accounts); conversion is a continuous small trickle (2-10 s after collection, median 3.85 RAY).'),
    'protocol': {'path': base + 'sol-lst-discount-state-20261115/protocol-005.md',
                 'sha256': '2d79971d58e3611beb3e94c8ee349b9bbb0f920e2dff6e2bea8f5399da78f957', 'frozen_utc': '2026-11-15T04:49:25Z'},
    'universe': ['JitoSOL', 'JupSOL', 'bbSOL'],
    'sources_used': ['PublicNode Solana RPC (public)', 'Jupiter lite-api quote (free)', 'GeckoTerminal public API', 'Coinbase Exchange public ticker',
                     'Sanctum LST list on GitHub (pool addresses)'],
    'prior_exposure': ('Pre-freeze probe of 7 pool states, one JitoSOL $1k quote pair (format only), GeckoTerminal pool lists and one trades response; '
                       'earlier jito_native_sol_reserve_redemption study (2026-11-09) found the fixed $1,000 instant-redemption quote cycle negative; '
                       'this study forecasts state-conditional discount changes and treats instant redemption as descriptive only.'),
    'pilot': {'instance': 'pilot-20261115T0456Z', 'core_pass': pilot.get('core_pass'), 'dex_stream_kept': pilot.get('dex_stream_kept'),
              'report': base + 'sol-lst-discount-state-20261115/pilot-report-005.md', 'data_excluded_from_test': True},
    'recording': {'instance': inst, 'start_utc': start_utc, 'scheduled_end_utc': end_utc,
                  'status_file': base + 'sol-lst-discount-state-20261115/recorder-status.json',
                  'guards': 'caps rpc 4800, jup 3700, cb 320, gt 90; 150 MB received; 50 MB segments in memory; no automatic restart; duplicate start refused'},
    'decision_rules': 'STOP-DATA, then STOP-ECON (P90 |60-min move| < median quoted round trip), then INCOMPLETE (<20 independent selling episodes or <16 complete evaluation blocks), then SUPPORTED only with IR >= 0.10, bootstrap CI > 0, both halves, >= 2 LSTs and top-decile predictions above cost.',
    'time_to_epoch_component': 'INCOMPLETE by design: no epoch boundary in the 24h window (epoch 1087 was 3.5% complete at freeze).',
    'power_check': 'Synthetic data from real templates: planted predictive effect gives IR about 0.22 but CI spans zero and 8 episodes; 24h is weakly powered.',
    'verified_alpha': False, 'actual_funding_or_trades': 0, 'signatures_or_wallets': 0, 'paid_services': 0,
    'next_gate': 'After the 24h window: run analysis_005.py and replay_005.py on the frozen code, report the decision; no PnL until a longer prospective recording.'}
srcs = {x['id']: x for x in d['sources']}
pn = srcs['publicnode_public_solana_rpc']
pn['getMultipleAccounts_max_accounts'] = 10
pn['latest_005'] = {'verified': 'getMultipleAccounts (stake pool, mint and reserve accounts), getEpochInfo, getBlockTime for recent slots and getRecentPerformanceSamples from the built-in browser', 'use': 'sol_lst_discount_state forward recorder'}
pn['last_verified_date'] = now[:10]
jq = srcs['jupiter_public_quote_api']
jq['lite_api_quote_use_005'] = {'endpoint': 'https://lite-api.jup.ag/swap/v1/quote', 'spacing_s': 3.0, 'note': 'quotes only; contextSlot present on lite-api v1; no wallet, signing or execution', 'use': 'sol_lst_discount_state'}
if 'geckoterminal_public_api' not in srcs:
    d['sources'].append({'id': 'geckoterminal_public_api', 'name': 'GeckoTerminal public API (no key)', 'status': 'pool_lists_and_recent_trades_verified', 'last_verified_date': now[:10],
        'official_urls': ['https://www.geckoterminal.com/dex-api'], 'read_only': True, 'credentials_required': False,
        'limits': 'trades endpoint returns the latest 300 trades of the past 24h per pool (filter trade_volume_in_usd_greater_than); hourly OHLCV before 2025 returned HTTP 401 earlier',
        'use': 'sol_lst_discount_state DEX selling input (LST/SOL pools)'})
if 'sanctum_lst_list_github' not in srcs:
    d['sources'].append({'id': 'sanctum_lst_list_github', 'name': "Sanctum LST list (igneous-labs/sanctum-lst-list on GitHub)", 'status': 'public_list_downloaded', 'last_verified_date': now[:10],
        'official_urls': ['https://github.com/igneous-labs/sanctum-lst-list'], 'read_only': True,
        'copy': {'path': base + 'sol-lst-discount-state-20261115/raw/probe/sanctum-lst-list.toml', 'sha256': 'dfd0e32ca1716338ce2d75acfa276e99043c3f72a7b7e5f11d5f2e59693436aa'},
        'use': 'stake pool and mint addresses for the protocol 005 universe; each address verified on-chain by pool_mint, owner program and mint-supply self-checks'})
d['last_updated_at_utc'] = now
out = json.dumps(d, indent=2, ensure_ascii=False) + '\n'
json.loads(out)
open(F, 'w', encoding='utf-8').write(out)
print('ok', len(d['sources']), 'sources', len(ps), 'studies')
