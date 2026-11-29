#!/usr/bin/env python3
"""Decode and gate RAY feasibility pilot 001 (stdlib only). No prices, PnL or alpha.

usage: python3 -I decode_ray_pilot_001.py <study_dir> [<tool-result file with the RAYP1 export>]
With a tool-result file it verifies the export hashes and writes raw/ray-pilot-001-raw.json.gz (refuses to overwrite a different
file). It then evaluates gates G1-G7 of ray-feasibility-pilot-001.md and writes pilot-001-summary.json.
"""
import base64, gzip, hashlib, json, math, os, struct, sys

CLMM = 'CAMMCzo5YL8w4VFF8KVHrK22GGUsp5VTaW7grrKgrWqK'; CPMM = 'CPMMoo8L3F4NbTegBCKVNunggL7H1ZpdTHKxQB5qKP1C'
SIZE = {CLMM: 1544, CPMM: 637}; CFG_SIZE = {CLMM: 117, CPMM: 236}
WALLET = {'clmm_collection': 'projjosVCPQH49d5em7VYS7fJZzaqKixqKtus7yk416', 'cpmm_collection': 'ProCXqRcXJjoUd1RNoo28bSizAA6EEqt9wURZYPDc5u',
          'ray_buyback_holding': 'DdHDoz94o2WJmD9myRobHCwtx1bESpHTd4SSPe6VEZaz'}
FUND_DOC = {CLMM: 'FundHfY8oo8J9KYGyfXFFuQCHe7Z1VBNmsj84eMcdYs4', CPMM: 'FUNDduJTA7XcckKHKfAoEnnhuSud2JUCUZv6opWEjrBU'}
TREASURY = {'CHynyGLd4fDo35VP4yftAZ9724Gt49uXYXuqmdWtt68F', 'FS3HipLdf13nhaeN9NhRfGr1cnH84GdNEam3WHhUXVYJ'}
RAY = '4k3Dyjzvzp8eMZWUXbBCjEvwSkkk59S5iCNLY3QrkX6R'; USDC = 'EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v'
A58 = '123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz'


def b58(b):
    x = int.from_bytes(b, 'big'); s = ''
    while x: x, r = divmod(x, 58); s = A58[r] + s
    return '1' * (len(b) - len(b.lstrip(b'\0'))) + s


def u64(b, o): return struct.unpack_from('<Q', b, o)[0]


def pk(b, o): return b58(b[o:o + 32])


def decode_pool(prog, b):
    if prog == CLMM:   # offsets from raydium-sdk-V2 @32a184eb src/raydium/clmm/layout.ts PoolInfoLayout
        return {'config': pk(b, 9), 'mintA': pk(b, 73), 'mintB': pk(b, 105), 'decA': b[233], 'decB': b[234], 'status': b[389],
                'fees': {'protocol_A': u64(b, 309), 'protocol_B': u64(b, 317), 'fund_A': u64(b, 1064), 'fund_B': u64(b, 1072)}}
    return {'config': pk(b, 8), 'mintA': pk(b, 168), 'mintB': pk(b, 200), 'decA': b[331], 'decB': b[332], 'status': b[329],   # cpmm/layout.ts CpmmPoolInfoLayout
            'fees': {'protocol_A': u64(b, 341), 'protocol_B': u64(b, 349), 'fund_A': u64(b, 357), 'fund_B': u64(b, 365),
                     'creator_A': u64(b, 397), 'creator_B': u64(b, 405)}, 'enable_creator_fee': b[390]}


def decode_config(prog, b):
    if prog == CLMM:   # ClmmConfigLayout
        return {'protocol_owner': pk(b, 11), 'fund_owner': pk(b, 61)}
    return {'protocol_owner': pk(b, 44), 'fund_owner': pk(b, 76)}   # CpmmConfigInfoLayout


def dec14(s):
    acc = bits = 0; out = bytearray()
    for ch in s:
        acc = (acc << 14) | (ord(ch) - 0x4E00); bits += 14
        while bits >= 8: bits -= 8; out.append((acc >> bits) & 0xFF)
        acc &= (1 << bits) - 1
    return bytes(out)


def unpack(tool_file):
    arr = json.load(open(tool_file, encoding='utf-8')); t = arr[0]['text']
    val = json.loads(t[t.find('"'):t.rfind('"') + 1])
    head, body = val.split('\n', 1); h = head.split(' ')
    if h[0] != 'RAYP1': raise SystemExit('not a RAYP1 export')
    nb = int(h[1]); txt = body[:math.ceil(nb * 8 / 14)]
    if hashlib.sha256(txt.encode()).hexdigest() != h[3]: raise SystemExit('body sha mismatch')
    gz = dec14(txt)[:nb]
    if hashlib.sha256(gz).hexdigest() != h[2]: raise SystemExit('blob sha mismatch')
    return gz


def main():
    study = sys.argv[1]; rawp = os.path.join(study, 'raw', 'ray-pilot-001-raw.json.gz')
    if len(sys.argv) > 2:
        gz = unpack(sys.argv[2])
        if os.path.exists(rawp) and open(rawp, 'rb').read() != gz: raise SystemExit('refusing to overwrite a different raw file')
        os.makedirs(os.path.dirname(rawp), exist_ok=True); open(rawp, 'wb').write(gz)
    gzb = open(rawp, 'rb').read(); E = json.loads(gzip.decompress(gzb)); rows = E['rows']
    by = {r['label']: r for r in rows}; J = lambda r: json.loads(r['text']) if r and r['status'] == 200 and not r['err'] else None
    out = {'raw_file_sha256': hashlib.sha256(gzb).hexdigest(), 'requests': len(rows), 'bytes_received': sum(r['bytes'] for r in rows),
           'first_to_last_request_s': round((max(r['recv_ms'] for r in rows) - min(r['send_ms'] for r in rows)) / 1000, 1), 'stopped': E.get('stopped'),
           'http_status_counts': {}, 'gates': {}}
    for r in rows: out['http_status_counts'][str(r['status'])] = out['http_status_counts'].get(str(r['status']), 0) + 1
    def gate(name, ok, detail):
        out['gates'][name] = {'pass': bool(ok), 'detail': detail}; return ok
    v = J(by.get('S1_access_version'))
    if not gate('G1_access', v is not None, {'status': by.get('S1_access_version', {}).get('status'), 'success': v.get('success') if v else None}): return finish(study, out, 'DATA GATE (access)')
    d = J(by.get('S2_discovery_list_v2'))
    lst = (d.get('data') if isinstance(d.get('data'), list) else (d.get('data') or {}).get('data', [])) if d else []
    sel = [x for x in lst if x and x.get('programId') in (CLMM, CPMM)][:20]
    same = [x['id'] for x in sel] == [x['id'] for x in (E.get('selection') or [])]
    fields_ok = all(x.get('id') and (x.get('mintA') or {}).get('address') and (x.get('mintB') or {}).get('address') and 'decimals' in (x.get('mintA') or {}) for x in sel)
    disc_meta = {'success': d.get('success') if d else None, 'page_items': len(lst), 'selected': len(sel), 'clmm': sum(x['programId'] == CLMM for x in sel),
                 'cpmm': sum(x['programId'] == CPMM for x in sel), 'browser_selection_matches_rule': same,
                 'page_keys': sorted((d.get('data') or {}).keys()) if d and isinstance(d.get('data'), dict) else None,
                 'item_fields': sorted(sel[0].keys()) if sel else None}
    if not gate('G2_discovery', d is not None and d.get('success') and sel and same and fields_ok, disc_meta): return finish(study, out, 'DATA GATE (discovery)')
    api = {x['id']: x for x in sel}
    snaps = {}
    for r in rows:
        if r['label'].startswith('S4_snapshot'):
            k = int(r['label'][len('S4_snapshot')]); snaps.setdefault(k, []).append(r)
    pools = {}; coherent = []
    for k in sorted(snaps):
        rs = snaps[k]; js = [J(r) for r in rs]
        if any(j is None or 'result' not in j for j in js): continue
        slots = [j['result']['context']['slot'] for j in js]; recv = [r['recv_ms'] for r in rs]
        ok = max(slots) - min(slots) <= 150 and max(recv) - min(recv) <= 10000
        if ok and coherent and min(slots) <= coherent[-1]['max_slot']: ok = False
        if ok: coherent.append({'k': k, 'min_slot': min(slots), 'max_slot': max(slots), 'recv_ms': max(recv)})
        ids = [x['id'] for x in sel]
        vals = [a for j in js for a in j['result']['value']]
        for pid, a in zip(ids, vals):
            pools.setdefault(pid, {})[k] = {'acct': a, 'slot': slots[ids.index(pid) // 10]}
    gate('G4_coherence', len(coherent) >= 2, {'snapshots': len(snaps), 'coherent': [c['k'] for c in coherent],
                                            'slots': [[c['min_slot'], c['max_slot']] for c in coherent]})
    disc = {}; layout = {}; dec = {}
    for pid, snapsd in pools.items():
        prog = api[pid]['programId']; reasons = []
        for k, v_ in snapsd.items():
            a = v_['acct']
            if a is None: reasons.append('missing account in snapshot %d' % k); continue
            b = base64.b64decode(a['data'][0])
            if a['owner'] != prog: reasons.append('owner %s' % a['owner'])
            if len(b) != SIZE[prog]: reasons.append('length %d' % len(b))
            disc.setdefault(prog, set()).add(b[:8].hex())
            if len(b) == SIZE[prog]:
                dd = decode_pool(prog, b); dec.setdefault(pid, {})[k] = dd
                if dd['mintA'] != api[pid]['mintA']['address'] or dd['mintB'] != api[pid]['mintB']['address']: reasons.append('mint order/address')
                if dd['decA'] != api[pid]['mintA']['decimals'] or dd['decB'] != api[pid]['mintB']['decimals']: reasons.append('decimals')
        layout[pid] = sorted(set(reasons))
    for prog, ds in disc.items():
        if len(ds) > 1:
            for pid in layout:
                if api[pid]['programId'] == prog: layout[pid].append('discriminator differs within type')
    passed = [p for p, rs in layout.items() if not rs]
    need = 15 if len(sel) >= 20 else math.ceil(0.75 * len(sel))
    gate('G3_layout', len(passed) >= need, {'passed': len(passed), 'of': len(sel), 'needed': need, 'failures': {p: rs for p, rs in layout.items() if rs},
                                           'discriminators': {('CLMM' if p == CLMM else 'CPMM'): sorted(v) for p, v in disc.items()}})
    if not out['gates']['G3_layout']['pass']: return finish(study, out, 'DATA GATE (layout)')
    if not out['gates']['G4_coherence']['pass']: return finish(study, out, 'DATA GATE (coherence)')
    # G5 fee-stock units and movement (per counter, per mint, never summed across mints, never priced)
    ck = [c['k'] for c in coherent]; inc = decr = same_ = 0; table = []
    for pid in passed:
        d0 = dec[pid]; prog = api[pid]['programId']
        row = {'pool': pid, 'type': 'CLMM' if prog == CLMM else 'CPMM', 'mintA': d0[ck[0]]['mintA'], 'decA': d0[ck[0]]['decA'],
               'mintB': d0[ck[0]]['mintB'], 'decB': d0[ck[0]]['decB'], 'config': d0[ck[0]]['config'], 'status': d0[ck[0]]['status'], 'counters': {}}
        for name in d0[ck[0]]['fees']:
            series = [d0[k]['fees'][name] for k in ck if k in d0]
            row['counters'][name] = series
            for x, y in zip(series, series[1:]):
                inc += y > x; decr += y < x; same_ += y == x
        table.append(row)
    gate('G5_fee_stock_units', True, {'pairs_increase': inc, 'pairs_decrease': decr, 'pairs_unchanged': same_,
                                      'note': 'raw integer units per mint; decreases imply collections, increases do not exclude them'})
    out['panel'] = table
    # G6 collection authority from AmmConfig accounts
    cfgrows = [r for r in rows if r['label'].startswith('S4_configs')]
    cfg_ids = E.get('configs') or []; cfg_vals = [a for r in cfgrows for a in (J(r) or {}).get('result', {}).get('value', [])]
    auth = {}
    for cid, a in zip(cfg_ids, cfg_vals):
        if a is None: auth[cid] = {'error': 'missing'}; continue
        prog = a['owner']; b = base64.b64decode(a['data'][0])
        if prog not in CFG_SIZE or len(b) != CFG_SIZE[prog]: auth[cid] = {'error': 'owner/length %s %d' % (prog, len(b))}; continue
        c = decode_config(prog, b)
        doc = WALLET['clmm_collection'] if prog == CLMM else WALLET['cpmm_collection']
        auth[cid] = dict(c, type='CLMM' if prog == CLMM else 'CPMM', protocol_owner_matches_doc=c['protocol_owner'] == doc, fund_owner_matches_doc=c['fund_owner'] == FUND_DOC[prog])
    gate('G6_collection_authority', True, auth)
    # G7 target evidence from fetched transactions
    ev = {}
    for name in WALLET:
        r = by.get('S5_transaction_' + name); j = J(r)
        if not j or not j.get('result'):
            ev[name] = {'fetched': False}; continue
        tx = j['result']; meta = tx.get('meta') or {}
        logs = meta.get('logMessages') or []
        keys = [k['pubkey'] if isinstance(k, dict) else k for k in tx['transaction']['message']['accountKeys']]
        pre = {(b['accountIndex'], b['mint']): b for b in meta.get('preTokenBalances') or []}
        post = {(b['accountIndex'], b['mint']): b for b in meta.get('postTokenBalances') or []}
        moves = []
        for key in set(pre) | set(post):
            a0 = float((pre.get(key) or {}).get('uiTokenAmount', {}).get('amount', 0) or 0); a1 = float((post.get(key) or {}).get('uiTokenAmount', {}).get('amount', 0) or 0)
            if a0 != a1:
                owner = (post.get(key) or pre.get(key) or {}).get('owner')
                moves.append({'mint': key[1], 'owner': owner, 'delta_raw': a1 - a0})
        cls = []
        if any('CollectProtocolFee' in l for l in logs): cls.append('collect_protocol_fee')
        if any('CollectFundFee' in l for l in logs): cls.append('collect_fund_fee')
        if any(m['mint'] == RAY and m['delta_raw'] > 0 and m['owner'] == WALLET['ray_buyback_holding'] for m in moves): cls.append('RAY_into_buyback_holding')
        if any(m['mint'] == RAY and m['delta_raw'] > 0 for m in moves) and any('wap' in l for l in logs): cls.append('swap_into_RAY')
        if any(m['mint'] == USDC and (m['owner'] in TREASURY) for m in moves): cls.append('USDC_treasury_route')
        ev[name] = {'fetched': True, 'slot': tx.get('slot'), 'blockTime': tx.get('blockTime'), 'classification': cls or ['unclassified'],
                    'token_balance_changes': len(moves), 'instruction_logs': sorted({l.split('Instruction: ')[1] for l in logs if 'Instruction: ' in l})[:12],
                    'touches_documented_wallets': sorted({n for n, w in WALLET.items() if w in keys})}
    sig_rows = {n: J(by.get('S5_signatures_' + n)) for n in WALLET}
    sig_meta = {n: {'returned': len((j or {}).get('result') or []), 'span_s': (lambda res: (max(x['blockTime'] for x in res if x.get('blockTime')) - min(x['blockTime'] for x in res if x.get('blockTime'))) if res and any(x.get('blockTime') for x in res) else None)((j or {}).get('result') or [])} for n, j in sig_rows.items()}
    evidenced = any(set(e.get('classification', [])) & {'collect_protocol_fee', 'collect_fund_fee', 'swap_into_RAY', 'RAY_into_buyback_holding'} for e in ev.values())
    gate('G7_target_evidence', evidenced, {'transactions': ev, 'signature_lists': sig_meta})
    if not evidenced: return finish(study, out, 'DATA GATE (target)')
    return finish(study, out, 'FEASIBLE (pilot scale; provider-conditional; no prices, PnL or alpha)')


def finish(study, out, verdict):
    out['verdict'] = verdict
    s = json.dumps(out, indent=1, sort_keys=True, default=str)
    open(os.path.join(study, 'pilot-001-summary.json'), 'w').write(s + '\n'); print(s)


if __name__ == '__main__':
    main()
