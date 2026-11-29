#!/usr/bin/env python3
"""Descriptive inspection of pilot 001 raw data (no new requests, no prices): which pool-state fields changed between
snapshot 1 and 3, config fee rates, and token-balance deltas in the fetched transactions.
usage: python3 -I inspect_pilot_001.py <study_dir>   -> writes pilot-001-inspection.json"""
import base64, gzip, json, os, struct, sys
study = sys.argv[1]
E = json.loads(gzip.decompress(open(os.path.join(study, 'raw', 'ray-pilot-001-raw.json.gz'), 'rb').read()))
rows = {r['label']: r for r in E['rows']}; sel = E['selection']; CLMM = 'CAMMCzo5YL8w4VFF8KVHrK22GGUsp5VTaW7grrKgrWqK'
def snap(k):
    v = []
    for b in (0, 1): v += json.loads(rows['S4_snapshot%d_batch%d' % (k, b)]['text'])['result']['value']
    return [base64.b64decode(a['data'][0]) for a in v]
s1, s3 = snap(1), snap(3)
RC = {'liquidity': (237, 253), 'sqrtPrice': (253, 269), 'tickCurrent': (269, 273), 'feeGrowthA': (277, 293), 'feeGrowthB': (293, 309), 'protocolA': (309, 317),
      'protocolB': (317, 325), 'swapInOut': (325, 389), 'totalFees': (1032, 1064), 'fundA': (1064, 1072), 'fundB': (1072, 1080)}
RP = {'lpAmount': (333, 341), 'protocolA': (341, 349), 'protocolB': (349, 357), 'fundA': (357, 365), 'fundB': (365, 373), 'creatorA': (397, 405), 'creatorB': (405, 413)}
api = {x['id']: x for x in json.loads(rows['S2_discovery_list_v2']['text'])['data']['data']}
pools = []
for i, p in enumerate(sel):
    a, b = s1[i], s3[i]; rg = RC if p['programId'] == CLMM else RP; it = api[p['id']]
    pools.append({'pool': p['id'], 'type': 'CLMM' if p['programId'] == CLMM else 'CPMM', 'pair': it['mintA']['symbol'] + '/' + it['mintB']['symbol'],
                  'api_tvl_usd': it['tvl'], 'api_volume24h_usd': it['day']['volume'], 'bytes_changed_snapshot1_to_3': sum(1 for j in range(len(a)) if a[j] != b[j]),
                  'fields_changed': [n for n, (x, y) in rg.items() if a[x:y] != b[x:y]]})
cfg = []
for cid, a in zip(E['configs'], json.loads(rows['S4_configs_batch0']['text'])['result']['value']):
    d = base64.b64decode(a['data'][0])
    if a['owner'] == CLMM:
        cfg.append({'config': cid, 'type': 'CLMM', 'tradeFeeRate': struct.unpack_from('<I', d, 47)[0], 'protocolFeeRate': struct.unpack_from('<I', d, 43)[0], 'fundFeeRate': struct.unpack_from('<I', d, 53)[0]})
    else:
        cfg.append({'config': cid, 'type': 'CPMM', 'tradeFeeRate': struct.unpack_from('<Q', d, 12)[0], 'protocolFeeRate': struct.unpack_from('<Q', d, 20)[0],
                    'fundFeeRate': struct.unpack_from('<Q', d, 28)[0], 'creatorFeeRate': struct.unpack_from('<Q', d, 108)[0]})
txs = {}
for lab in ('S5_transaction_clmm_collection', 'S5_transaction_ray_buyback_holding'):
    if lab not in rows: continue
    tx = json.loads(rows[lab]['text'])['result']; m = tx['meta']
    pre = {(b['accountIndex'], b['mint']): int(b['uiTokenAmount']['amount']) for b in m.get('preTokenBalances') or []}
    deltas = []
    for b in m.get('postTokenBalances') or []:
        a0 = pre.get((b['accountIndex'], b['mint']), 0); a1 = int(b['uiTokenAmount']['amount'])
        if a1 != a0: deltas.append({'mint': b['mint'], 'owner': b.get('owner'), 'delta_raw_units': a1 - a0, 'decimals': b['uiTokenAmount']['decimals']})
    txs[lab] = {'slot': tx['slot'], 'blockTime': tx['blockTime'], 'programs': sorted({ix['programId'] for ix in tx['transaction']['message']['instructions']}), 'token_deltas': deltas}
sig = {}
for lab in ('S5_signatures_clmm_collection', 'S5_signatures_cpmm_collection', 'S5_signatures_ray_buyback_holding'):
    res = json.loads(rows[lab]['text'])['result']
    sig[lab] = {'n': len(res), 'failed': sum(1 for x in res if x['err'] is not None), 'span_s': (max(x['blockTime'] for x in res) - min(x['blockTime'] for x in res)) if res else None}
out = {'pools': pools, 'active_pools': sum(1 for p in pools if p['bytes_changed_snapshot1_to_3']), 'configs': cfg, 'transactions': txs, 'signature_lists': sig}
open(os.path.join(study, 'pilot-001-inspection.json'), 'w').write(json.dumps(out, indent=1) + '\n')
print(json.dumps({'active_pools': out['active_pools'], 'of': len(pools), 'signature_lists': sig}))
