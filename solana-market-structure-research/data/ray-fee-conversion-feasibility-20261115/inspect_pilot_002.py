#!/usr/bin/env python3
"""Descriptive inspection of pilot 002 (not a gate; written after the frozen decoder ran). Pairs each SWAP_ACQUISITION with the most
recent earlier collect leg into the same collector for the same paid mint, and reports delay and amount match. No prices beyond the
pilot's public quotes, no forecast, no PnL.
usage: python3 -I inspect_pilot_002.py <study_dir>   (reads pilot-002-flows.json and pilot-002-summary.json; writes pilot-002-inspection.json)
"""
import json, os, statistics, sys

RAY = '4k3Dyjzvzp8eMZWUXbBCjEvwSkkk59S5iCNLY3QrkX6R'; USDC = 'EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v'
study = sys.argv[1]
T = json.load(open(os.path.join(study, 'pilot-002-flows.json'))); S = json.load(open(os.path.join(study, 'pilot-002-summary.json')))
legs = [dict(l, slot=t['slot'], blockTime=t['blockTime'], signature=t['signature']) for t in T if t['success'] for l in t['collect_legs'] if l['kind'] == 'COLLECT_PROTOCOL']
acq = [dict(c, slot=t['slot'], blockTime=t['blockTime'], signature=t['signature']) for t in T if t['success'] for c in t['components'] if c['type'] == 'SWAP_ACQUISITION']
pairs = []
for a in acq:
    for mint, paid in a['paid_raw'].items():
        prior = [l for l in legs if l['mint'] == mint and l.get('recipient_owner_name') in a['payers'] and l['slot'] <= a['slot']]
        l = max(prior, key=lambda x: (x['slot'], x['blockTime'])) if prior else None
        rec = None
        if l:
            got = l['amount_raw']
            match = 'exact' if paid == got else ('paid_more_than_last_collect' if paid > got else 'paid_less_than_last_collect')
            rec = {'collect_signature': l['signature'], 'collect_slot': l['slot'], 'pool': l['pool'], 'panel': l['panel'], 'collect_amount_raw': got,
                   'collect_leg_reconciled': l['reconciled'], 'amount_match': match, 'delay_s_blocktime': a['blockTime'] - l['blockTime'], 'delay_slots': a['slot'] - l['slot']}
        pairs.append({'swap_signature': a['signature'], 'swap_slot': a['slot'], 'payer': a['payers'], 'paid_mint': mint, 'paid_raw': paid,
                      'paid_usdc': paid / 1e6 if mint == USDC else None, 'ray_raw': a['ray_raw'], 'prior_collect': rec})
matched = [p for p in pairs if p['prior_collect']]
delays = [p['prior_collect']['delay_s_blocktime'] for p in matched]
uncollected = []
for l in legs:
    if not any(p['prior_collect'] and p['prior_collect']['collect_signature'] == l['signature'] and p['paid_mint'] == l['mint'] for p in pairs):
        uncollected.append({'collect_signature': l['signature'], 'pool': l['pool'], 'panel': l['panel'], 'mint': l['mint'], 'amount_raw': l['amount_raw'],
                            'reconciled': l['reconciled'], 'note': 'no conversion of this mint by the same collector later in the window'})
out = {'note': 'descriptive only; written after the frozen decoder; not a gate',
       'labels': S['labels'], 'acquisitions': len(acq), 'paid_legs': len(pairs), 'paid_legs_with_prior_collect_of_same_mint': len(matched),
       'amount_match_counts': {k: sum(1 for p in matched if p['prior_collect']['amount_match'] == k) for k in ('exact', 'paid_more_than_last_collect', 'paid_less_than_last_collect')},
       'collect_to_swap_delay_s_blocktime': {'n': len(delays), 'min': min(delays) if delays else None, 'median': statistics.median(delays) if delays else None, 'max': max(delays) if delays else None,
                                             'caveat': 'integer blockTime, not our receipt clock'},
       'collected_legs_not_converted_in_window': uncollected, 'pairs': pairs}
open(os.path.join(study, 'pilot-002-inspection.json'), 'w').write(json.dumps(out, indent=1, sort_keys=True) + '\n')
print(json.dumps({k: out[k] for k in ('acquisitions', 'paid_legs', 'paid_legs_with_prior_collect_of_same_mint', 'amount_match_counts', 'collect_to_swap_delay_s_blocktime')}, indent=1))
print('not converted in window:', [(u['mint'][:6], u['amount_raw'], u['panel']) for u in uncollected])
