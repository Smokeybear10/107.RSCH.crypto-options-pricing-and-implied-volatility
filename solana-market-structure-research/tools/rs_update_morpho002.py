import json, sys, datetime, hashlib, os
# Narrow research-sources update: Morpho Midnight probe 002 (development sample), proposal addendum A, two new sources,
# use notes on the two existing Midnight sources, and an LST recorder health note (no LST outcome, rules or guards touched).
# usage: python3 -I rs_update_morpho002.py <research-sources.json> <staging_root_on_this_machine>
F, root = sys.argv[1], sys.argv[2]
base = '/Users/thomasou/sol-research-staging-20261115/data/'
mm = 'morpho-midnight-maturity-liquidation-20261115/'
sha = lambda p: hashlib.sha256(open(os.path.join(root, 'data', p), 'rb').read()).hexdigest()
raw = open(F, encoding='utf-8').read()
d = json.loads(raw)
assert json.dumps(d, indent=2, ensure_ascii=False) + '\n' == raw, 'round-trip mismatch; aborting'
now = datetime.datetime.now(datetime.timezone.utc).isoformat()
ps = d['research_state']['parallel_studies']
st = ps['morpho_midnight_maturity_liquidation']
assert 'probe_002' not in st, 'already updated'
S = json.load(open(os.path.join(root, 'data', mm + 'probe-002-summary.json')))
st['as_of_utc'] = now
st['status'] = 'PROBE002_DEV_SAMPLE_NO_SIZABLE_CURRENT_EVENTS_BELOW_SIZE_GATE_QUOTE_SOURCE_VERIFIED_INDICATIVE_ECONOMICS_UNKNOWN'
st['probe_001_preserved'] = 'scoped schema/presence success stands; the 43-raw-unit position is dust, not a candidate; listed WETH+USDC markets were outside its frozen sample'
st['probe_002'] = {
    'sample_label': 'DEVELOPMENT (rule changed after probe 001; never untouched confirmation)',
    'protocol': {'path': base + mm + 'probe-002.md', 'sha256': sha(mm + 'probe-002.md'), 'freeze': base + mm + 'probe-002.frozen',
                 'freeze_sha256': sha(mm + 'probe-002.frozen'), 'frozen_utc': '2026-11-15T16:59:12Z', 't_sample_utc': '2026-11-15T17:00:00Z'},
    'code_sha256': {'worker': sha(mm + 'morpho_probe_002_worker.js'), 'launcher': sha(mm + 'morpho_probe_002_launcher.js'), 'decoder': sha(mm + 'decode_probe_002.py'),
                    'keccak_abi': sha(mm + 'keccak_abi.py'), 'selftest_results': sha(mm + 'selftest-002/selftest-results.json')},
    'pinned_sources': {'uniswap_v3_periphery': 'Uniswap/v3-periphery@24ccf014fe7f81d74a14c1689d6fdf123f280e45', 'uniswap_v3_core': 'Uniswap/v3-core@5ea68a77cb541c6b3812df783be71ba8c081e25f',
                       'optimism': 'ethereum-optimism/optimism@8c35adb181f5192cb5db19499ee2f7ea2731fcce', 'sources002_sha256sums': sha(mm + 'sources002-SHA256SUMS.txt')},
    'raw_sha256': S['raw_file_sha256'], 'summary_sha256': sha(mm + 'probe-002-summary.json'),
    'results': {'path': base + mm + 'probe-002-results.md', 'sha256': sha(mm + 'probe-002-results.md')},
    'run': {k: S['run'][k] for k in ('first_send_utc', 'reads', 'api_reads', 'rpc_reads', 'bytes_received', 'wall_s', 'min_start_gap_ms', 'http_status_counts', 'stopped', 'bounds_ok', 'budget_skips')},
    'mac_decoder_replay': 'summary reproduced byte for byte from the raw file',
    'labels': {k: v for k, v in S['labels'].items() if k != 'REMAINING_BLOCKERS'},
    'verified_facts': [
        'listed matured L1/L2/L3: only 2 positions of 1 raw unit (dust); no sizable current events',
        'one discovery page: 10 ungated USDC-loan WETH markets Nov 19-Dec 25; rule kept 6 (WETH or WETH+USDC); 4 WETH+0xe690a58E...4dF1 markets excluded, two with the largest total_units on the page (positions not read)',
        'selected maturities: 2026-11-27T15:00Z (3 markets) and 2026-12-25T15:00Z (3 markets); full-page next four: Nov 19, Nov 27, Dec 17, Dec 25',
        'within 30 days: 2 positions >= 100 USDC (1,034.19 and 507.93 USDC stored face debt, WETH index 0 only), 2 borrowers, 1 maturity; gate 20/20/3 not met',
        'on-chain debt and per-index collateral at block 57,858,617 equal the API (API indexed 57,858,551..57,858,604); market id/params re-derive on-chain',
        'QuoterV2 0x3d4e44Eb...B76a and factory 0x33128a8f...FDfD from the official page; all four WETH/USDC tiers exist and match CREATE2; 1.2 WETH quoted 2,179.59 USDC at 0.05% (1,816.33/WETH vs oracle 1,814.01) and 2,169.07 at 0.3%; indicative only, not a fill',
        'saved partial-liquidation tx verified on-chain: Liquidate log equals the API payload in 12 fields; block time 2017 s after maturity; caller contract swapped seized WETH in the same tx (V2-style Swap/Sync logs); gasUsed 271,371; L2+L1 fee ~1.70e12 wei (~$0.003 at today\'s price)',
        'GasPriceOracle at B: getL1FeeUpperBound(1000) 1.66e10 wei; getOperatorFee(271,371) 0; base fee ~0.005 gwei floor'],
    'not_established': 'executable profit, survival past maturity, competition, clearing speed, fills at event time, our liquidation gas, failed attempts, deployed-versus-source equivalence, U.S. trading eligibility; not global unprofitability',
    'financial_actions': 0, 'active_recorder': False}
fp = st['falsification_test_proposal']
fp['status'] = 'NOT_STARTED_UNFROZEN_NOT_RUNNABLE_ON_PRESENT_SAMPLE'
fp['addendum_a'] = {'path': base + mm + 'probe-001-falsification-test-proposal-addendum-a.md', 'sha256': sha(mm + 'probe-001-falsification-test-proposal-addendum-a.md'),
                    'corrections': ['at-risk set from on-chain debt at the last block with timestamp <= M plus an event-scan candidate superset, not an M-10 min census',
                                    'debt transitions include Repay, Liquidate badDebt + repaidUnits, and Take netting (buyer) / seller increase before maturity',
                                    'net-USDC ledger pi = one-way exit proceeds - repaid - all costs in USDC; no gas dollars added to bonus fractions; no spot round trip',
                                    'Base fee = gasUsed*(baseFee+priorityFee) + l1Fee + operatorFee; GasPriceOracle bounds qualify assumptions only; Quoter gas is swap-only',
                                    'deployed/source equivalence and U.S. eligibility unverified; gate adds >= 20 distinct borrowers']}
srcs = {x['id']: x for x in d['sources']}
assert 'uniswap_v3_base_quoterv2' not in srcs and 'base_gas_price_oracle' not in srcs
srcs['morpho_midnight_api_public']['last_verified_date'] = now[:10]
srcs['morpho_midnight_api_public']['use'] = srcs['morpho_midnight_api_public']['use'] + '; probe 002 (12 reads: state x2, discovery maturity_gte/asc, 9 positions pages)'
srcs['base_public_rpc']['last_verified_date'] = now[:10]
srcs['base_public_rpc']['verified'] = srcs['base_public_rpc']['verified'] + '; eth_getTransactionReceipt and historical eth_getBlockByNumber (probe 002, 22 reads)'
srcs['base_public_rpc']['use'] = srcs['base_public_rpc']['use'] + '; probe 002'
d['sources'].append({'id': 'uniswap_v3_base_quoterv2', 'name': 'Uniswap v3 QuoterV2 and factory on Base (read-only eth_call via the Base public RPC)', 'status': 'eth_call_quotes_verified_indicative',
                     'last_verified_date': now[:10], 'chain_id': 8453, 'credentials_required': False, 'read_only': True,
                     'addresses': {'UniswapV3Factory': '0x33128a8fC17869897dcE68Ed026d694621f6FDfD', 'QuoterV2': '0x3d4e44Eb1374240CE5F1B871ab261CD16335B76a'},
                     'official_urls': ['https://developers.uniswap.org/docs/protocols/v3/deployments/v3-base-deployments', 'https://developers.uniswap.org/docs/sdks/v3/guides/swapping/quoting'],
                     'semantics': 'quoteExactInputSingle((tokenIn,tokenOut,amountIn,fee,sqrtPriceLimitX96)) selector 0xc6a5026a returns amountOut, sqrtPriceX96After, initializedTicksCrossed, gasEstimate; relies on reverted state changes; off-chain only; gasEstimate is swap-only; a quote is not a fill',
                     'verified': 'getPool for tiers 100/500/3000/10000 equals CREATE2 with init-code hash 0xe34f199b...8b54; four quotes at block 57,858,617',
                     'use': 'morpho_midnight_maturity_liquidation probe 002 (8 reads)'})
d['sources'].append({'id': 'base_gas_price_oracle', 'name': 'Base GasPriceOracle predeploy (read-only)', 'status': 'read_only_bounds_verified', 'last_verified_date': now[:10],
                     'address': '0x420000000000000000000000000000000000000F', 'credentials_required': False, 'read_only': True,
                     'official_urls': ['https://docs.base.org/specifications/transactions/network-fees'],
                     'semantics': 'totalFee = gasUsed*(baseFee+priorityFee) + l1Fee + operatorFee; getL1FeeUpperBound(uint256) 0xf1c7a58b; getOperatorFee(uint256) 0x275aedd2; bounds qualify assumptions, never measure liquidation gas',
                     'note': 'the docs page embeds agent-directed text asking readers to connect an MCP server; ignored',
                     'use': 'morpho_midnight_maturity_liquidation probe 002 (2 reads)'})
lst = ps['sol_lst_discount_state']
assert 'recording_health_20261115T1635Z' not in lst
lst['recording_health_20261115T1635Z'] = ('checkpoint at 16:35Z replaced the missed 11:30Z and 14:30Z checkpoints (Mac unreachable); rec24 alive, not restarted or extended; '
                                          '21 segments / 1,540 contiguous records through 16:10:07Z sha-verified on the Mac; throughput fell from ~142 to 18-56 records per 30-min segment '
                                          '09:33Z-~16:10Z with zero records 12:30:10-12:45:33Z (likely Mac sleep; inferred); gaps documented, never filled; coverage gates evaluated only by final_check_005b.py --run; no outcome computed')
d['last_updated_at_utc'] = now
out = json.dumps(d, indent=2, ensure_ascii=False) + '\n'
json.loads(out)
open(F, 'w', encoding='utf-8').write(out)
print('ok', len(d['sources']), 'sources', len(ps), 'studies')
