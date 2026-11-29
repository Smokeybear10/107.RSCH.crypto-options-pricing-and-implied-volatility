#!/usr/bin/env python3
"""Decode, reconcile and gate RAY collection-link pilot 002 (stdlib only). No PnL, no forecast, no alpha.

usage: python3 -I decode_ray_pilot_002.py <study_dir> [<tool-result file with a RAYP2 part> ...]
With part files it verifies every part, blob and raw hash and writes raw/ray-pilot-002-raw.json.gz (refuses to overwrite a
different file). It then evaluates R1-R5, the panel cross-check and the labels of ray-collection-link-pilot-002.md and writes
pilot-002-summary.json and pilot-002-flows.json into <study_dir>.
"""
import base64, gzip, hashlib, json, math, os, statistics, struct, sys, datetime
from collections import defaultdict

CLMM = 'CAMMCzo5YL8w4VFF8KVHrK22GGUsp5VTaW7grrKgrWqK'; CPMM = 'CPMMoo8L3F4NbTegBCKVNunggL7H1ZpdTHKxQB5qKP1C'
AMMV4 = '675kPX9MHTjS2zt1qfr1NYHuzeLXfQM9H24wFSUt1Mp8'; ROUTER = 'routeUGWgWzqBWFcrCfv8tritsqukccJPu3q5GPP3xS'
JUP6 = 'JUP6LkbZbjS1jKKwapdHNy74zcZ3tLUZoi5QNyVTaV4'
TOKEN = 'TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA'; TOKEN22 = 'TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb'
BENIGN = {'11111111111111111111111111111111', 'ComputeBudget111111111111111111111111111111', 'ATokenGPvbdGVxr1b2hvZbsiqW5xWH25efTNsLJA8knL',
          'MemoSq4gqABAXKb96qnH8TysNcWxMyWCqXgDLGmfcHr', 'Memo1UhkJRfHyvLMcVucJwxXeuD728EqVDDwQDxFMNo'}
WSOL = 'So11111111111111111111111111111111111111112'
RAY = '4k3Dyjzvzp8eMZWUXbBCjEvwSkkk59S5iCNLY3QrkX6R'; USDC = 'EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v'
MINT = {'ray': RAY, 'usdc': USDC}
OWN = {'clmm_collector': 'projjosVCPQH49d5em7VYS7fJZzaqKixqKtus7yk416', 'cpmm_collector': 'ProCXqRcXJjoUd1RNoo28bSizAA6EEqt9wURZYPDc5u',
       'ray_buyback_holding': 'DdHDoz94o2WJmD9myRobHCwtx1bESpHTd4SSPe6VEZaz', 'program_admin': 'GThUX1Atko4tqhN2NaiTazWSeFWMuiUvfFnyJyUghFMJ'}
NAME = {v: k for k, v in OWN.items()}
CHANNEL = {OWN['clmm_collector'], OWN['cpmm_collector'], OWN['ray_buyback_holding']}
COLLECTORS = {OWN['clmm_collector'], OWN['cpmm_collector']}; HOLDING = OWN['ray_buyback_holding']
DOC_COLLECTOR = {CLMM: OWN['clmm_collector'], CPMM: OWN['cpmm_collector']}
FUND_DOC = {CLMM: 'FundHfY8oo8J9KYGyfXFFuQCHe7Z1VBNmsj84eMcdYs4', CPMM: 'FUNDduJTA7XcckKHKfAoEnnhuSud2JUCUZv6opWEjrBU'}
TREASURY = {'CHynyGLd4fDo35VP4yftAZ9724Gt49uXYXuqmdWtt68F', 'FS3HipLdf13nhaeN9NhRfGr1cnH84GdNEam3WHhUXVYJ'}
SIZE = {CLMM: 1544, CPMM: 637}; CFG_SIZE = {CLMM: 117, CPMM: 236}
D_PROTO, D_FUND = '8888fcddc2427e59', 'a78a4e95dfc2067e'
D_CREATOR, D_CREATOR_PL = '1416567bc61cdb84', 'caca2253e27a91e5'
CLMM_SWAP = {'f8c69e91e17587c8', '2b04ed0b1ac91e62', '457d73daf5baf2c4'}; CPMM_SWAP = {'8fbe5adac41e33de', '37d96256a34ab4ad'}
PAIRS = [('clmm_collector', 'ray'), ('clmm_collector', 'usdc'), ('cpmm_collector', 'ray'), ('cpmm_collector', 'usdc'), ('ray_buyback_holding', 'ray')]
CLASSIFIED = ('COLLECT_PROTOCOL', 'COLLECT_FUND', 'COLLECT_CREATOR', 'AMM_V4_PNL', 'SWAP', 'ROUTER_UTILITY')
A58 = '123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz'
ATA_PROGRAM = 'ATokenGPvbdGVxr1b2hvZbsiqW5xWH25efTNsLJA8knL'
ATAS = {'clmm_collector:ray': 'CAVvfNWWPK3E3omyEDkvh55B9YeYAoydiJpagMY7M6KX', 'clmm_collector:usdc': 'J2qVJJK9CeCVSMQtbUwi8KJiMZfETZUHSawM3E4AgJpS',
        'cpmm_collector:ray': '2UYALq5MMJbDsxyftrjWjP1jDfQ3iQHXTEXh6zGxoo9H', 'cpmm_collector:usdc': 'GSM8xeYHgjfgvYsq1tAV1uYMu7wdKpGFr3NGzM1jCnAe',
        'ray_buyback_holding:ray': 'BEVT2yGq2rvvPCnMipktFWxJaouidExC7scW9GHhMuzi'}


def b58(b):
    x = int.from_bytes(b, 'big'); s = ''
    while x: x, r = divmod(x, 58); s = A58[r] + s
    return '1' * (len(b) - len(b.lstrip(b'\0'))) + s


def b58d(s):
    n = 0
    for c in s: n = n * 58 + A58.index(c)
    b = n.to_bytes((n.bit_length() + 7) // 8, 'big') if n else b''
    return b'\0' * (len(s) - len(s.lstrip('1'))) + b


def u64(b, o): return struct.unpack_from('<Q', b, o)[0]


_P = 2 ** 255 - 19; _D = (-121665 * pow(121666, _P - 2, _P)) % _P


def on_curve(b):
    y = (int.from_bytes(b, 'little') & ((1 << 255) - 1)) % _P; u = (y * y - 1) % _P; v = (_D * y * y + 1) % _P
    if v == 0: return False
    x2 = u * pow(v, _P - 2, _P) % _P
    return x2 == 0 or pow(x2, (_P - 1) // 2, _P) == 1


def ata(owner, mint):
    seeds = b58d(owner) + b58d(TOKEN) + b58d(mint)
    for bump in range(255, -1, -1):
        h = hashlib.sha256(seeds + bytes([bump]) + b58d(ATA_PROGRAM) + b'ProgramDerivedAddress').digest()
        if not on_curve(h): return b58(h)


def pk(b, o): return b58(b[o:o + 32])


def decode_pool(prog, b):
    if prog == CLMM:   # raydium-sdk-V2 @32a184eb src/raydium/clmm/layout.ts PoolInfoLayout
        return {'config': pk(b, 9), 'mintA': pk(b, 73), 'mintB': pk(b, 105), 'vaultA': pk(b, 137), 'vaultB': pk(b, 169), 'decA': b[233], 'decB': b[234],
                'fees': {'protocol_A': u64(b, 309), 'protocol_B': u64(b, 317), 'fund_A': u64(b, 1064), 'fund_B': u64(b, 1072)}}
    return {'config': pk(b, 8), 'vaultA': pk(b, 72), 'vaultB': pk(b, 104), 'mintA': pk(b, 168), 'mintB': pk(b, 200), 'decA': b[331], 'decB': b[332],
            'fees': {'protocol_A': u64(b, 341), 'protocol_B': u64(b, 349), 'fund_A': u64(b, 357), 'fund_B': u64(b, 365),
                     'creator_A': u64(b, 397), 'creator_B': u64(b, 405)}}


def decode_config(prog, b):
    if prog == CLMM: return {'protocol_owner': pk(b, 11), 'fund_owner': pk(b, 61)}
    return {'protocol_owner': pk(b, 44), 'fund_owner': pk(b, 76)}


def dec14(s):
    acc = bits = 0; out = bytearray()
    for ch in s:
        acc = (acc << 14) | (ord(ch) - 0x4E00); bits += 14
        while bits >= 8: bits -= 8; out.append((acc >> bits) & 0xFF)
        acc &= (1 << bits) - 1
    return bytes(out)


def unpack(files):
    parts = {}; meta = None
    for f in files:
        arr = json.load(open(f, encoding='utf-8')); t = arr[0]['text']
        val = json.loads(t[t.find('"'):t.rfind('"') + 1])
        head, body = val.split('\n', 1); h = head.split(' ')
        if h[0] != 'RAYP2' or len(h) != 8: raise SystemExit('not a RAYP2 part: ' + f)
        k, n, gzb, gzs, raws, ps, plen = int(h[1]), int(h[2]), int(h[3]), h[4], h[5], h[6], int(h[7])
        part = body[:plen]
        if len(part) != plen or hashlib.sha256(part.encode('utf-8')).hexdigest() != ps: raise SystemExit('part sha/length mismatch: ' + f)
        if any(ord(c) != 0x4E00 for c in body[plen:]): raise SystemExit('unexpected characters after part: ' + f)
        if meta is not None and meta != (n, gzb, gzs, raws): raise SystemExit('parts come from different exports')
        meta = (n, gzb, gzs, raws); parts[k] = part
    n, gzb, gzs, raws = meta
    if sorted(parts) != list(range(n)): raise SystemExit('missing parts: have %s of %d' % (sorted(parts), n))
    txt = ''.join(parts[k] for k in range(n))
    if len(txt) != math.ceil(gzb * 8 / 14): raise SystemExit('encoded length mismatch')
    gz = dec14(txt)[:gzb]
    if hashlib.sha256(gz).hexdigest() != gzs: raise SystemExit('blob sha mismatch')
    if hashlib.sha256(gzip.decompress(gz)).hexdigest() != raws: raise SystemExit('raw sha mismatch')
    return gz


def iso(ms): return datetime.datetime.fromtimestamp(ms / 1000, datetime.timezone.utc).isoformat().replace('+00:00', 'Z') if ms else None


def J(r):
    if r is None or r['status'] != 200 or r['err']: return None
    try: j = json.loads(r['text'])
    except Exception: return None
    if r.get('kind') == 'rpc' and (not isinstance(j, dict) or 'error' in j or 'result' not in j): return None
    return j


def B(r): return json.loads(r['body']) if r.get('body') else None


def ix_kind(ix):
    p = ix.get('programId')
    if p in (TOKEN, TOKEN22): return 'TOKEN'
    if p in BENIGN: return 'BENIGN'
    d = ix.get('data'); raw = b58d(d) if isinstance(d, str) and d else b''
    h = raw[:8].hex() if len(raw) >= 8 else ''
    if p in (CLMM, CPMM):
        if h == D_PROTO: return 'COLLECT_PROTOCOL'
        if h == D_FUND: return 'COLLECT_FUND'
        if p == CPMM and h in (D_CREATOR, D_CREATOR_PL): return 'COLLECT_CREATOR'
        if (p == CLMM and h in CLMM_SWAP) or (p == CPMM and h in CPMM_SWAP): return 'SWAP'
        return 'OTHER_PROGRAM'
    if p == AMMV4:
        t = raw[0] if raw else None
        return 'SWAP' if t in (9, 11, 16, 17) else ('AMM_V4_PNL' if t == 7 else 'OTHER_PROGRAM')
    if p == ROUTER:
        t = raw[0] if raw else None
        return 'SWAP' if t in (0, 1, 8, 9) else ('ROUTER_UTILITY' if t in (5, 6) else 'OTHER_PROGRAM')
    if p == JUP6: return 'SWAP'
    return 'OTHER_PROGRAM'


def collect_slots(kind, prog, ix, accts):
    """Documented account slots (0-based) of a collect instruction: (pool, vault-owner, vaults, mints, recipients, signer)."""
    data = b58d(ix.get('data') or '') if ix.get('data') else b''
    if prog == CLMM and kind in ('COLLECT_PROTOCOL', 'COLLECT_FUND') and len(accts) >= 9:
        return {'pool': accts[1], 'config': accts[2], 'vault_owner': accts[1], 'vaults': (accts[3], accts[4]), 'mints': (accts[5], accts[6]),
                'recipients': (accts[7], accts[8]), 'signer': accts[0],
                'requested': [u64(data, 8), u64(data, 16)] if len(data) >= 24 else None}
    if prog == CPMM and kind in ('COLLECT_PROTOCOL', 'COLLECT_FUND') and len(accts) >= 10:
        return {'pool': accts[2], 'config': accts[3], 'vault_owner': accts[1], 'vaults': (accts[4], accts[5]), 'mints': (accts[6], accts[7]),
                'recipients': (accts[8], accts[9]), 'signer': accts[0], 'requested': None}
    if prog == CPMM and kind == 'COLLECT_CREATOR' and len(accts) >= 10:
        perm = (data[:8].hex() == D_CREATOR_PL)
        if perm and len(accts) >= 15:
            return {'pool': accts[3], 'config': accts[14], 'vault_owner': accts[2], 'vaults': (accts[4], accts[5]), 'mints': (accts[6], accts[7]),
                    'recipients': (accts[8], accts[9]), 'signer': accts[0], 'requested': None}
        if not perm:
            return {'pool': accts[2], 'config': accts[3], 'vault_owner': accts[1], 'vaults': (accts[4], accts[5]), 'mints': (accts[6], accts[7]),
                    'recipients': (accts[8], accts[9]), 'signer': accts[0], 'requested': None}
    return None


def analyze_tx(sig, tx, panel_dec, cfg_owner):
    meta = tx.get('meta') or {}; msg = tx['transaction']['message']
    keys = [k['pubkey'] if isinstance(k, dict) else k for k in msg['accountKeys']]
    res = {'signature': sig, 'slot': tx.get('slot'), 'blockTime': tx.get('blockTime'), 'success': meta.get('err') is None, 'notes': []}
    bal = {}
    for side in ('preTokenBalances', 'postTokenBalances'):
        for b in meta.get(side) or []:
            a = keys[b['accountIndex']]
            e = bal.setdefault(a, {'mint': b['mint'], 'owner': b.get('owner'), 'pre': 0, 'post': 0})
            if e['mint'] != b['mint']: res['notes'].append('mint changed on ' + a)
            amt = int(b['uiTokenAmount']['amount'])
            if side == 'preTokenBalances': e['pre'] = amt
            else: e['post'] = amt; e['owner'] = b.get('owner') or e['owner']
    own = lambda a: (bal.get(a) or {}).get('owner'); mnt = lambda a: (bal.get(a) or {}).get('mint')
    nodes = []
    def add(ix, parent):
        n = {'id': len(nodes), 'ix': ix, 'kind': ix_kind(ix), 'parent': parent}; nodes.append(n); return n
    inner = {x['index']: x['instructions'] for x in (meta.get('innerInstructions') or [])}
    no_sh = False
    for i, ix in enumerate(msg['instructions']):
        root = add(ix, None); stack = [(1, root)]
        for ix2 in inner.get(i, []):
            h = ix2.get('stackHeight')
            if h is None: no_sh = True; h = 2
            while len(stack) > 1 and stack[-1][0] >= h: stack.pop()
            n = add(ix2, stack[-1][1]); stack.append((h, n))
    if no_sh: res['notes'].append('missing stackHeight: inner instructions attached to their top-level instruction')
    flows = []; unparsed = 0; native = set()
    for n in nodes:
        if n['kind'] != 'TOKEN': continue
        anc = []; p = n['parent']
        while p is not None: anc.append(p); p = p['parent']
        cat, cnode = None, None
        for a in anc:
            if a['kind'] in CLASSIFIED: cat, cnode = a['kind'], a; break
        if cat is None: cat = 'DIRECT' if all(a['kind'] in ('BENIGN', 'TOKEN') for a in anc) else 'OTHER_PROGRAM'
        pr = n['ix'].get('parsed')
        if not isinstance(pr, dict): unparsed += 1; continue
        t = pr.get('type'); info = pr.get('info') or {}; rec = None
        try:
            if t == 'transfer': a = int(info['amount']); rec = (info['source'], info['destination'], a, a)
            elif t in ('transferChecked', 'transferCheckedWithFee'):
                a = int(info['tokenAmount']['amount']); fee = int(((info.get('feeAmount') or {}).get('amount')) or 0)
                rec = (info['source'], info['destination'], a, a - fee)
            elif t == 'mintTo': rec = (None, info['account'], 0, int(info['amount']))
            elif t == 'mintToChecked': rec = (None, info['account'], 0, int(info['tokenAmount']['amount']))
            elif t == 'burn': rec = (info['account'], None, int(info['amount']), 0)
            elif t == 'burnChecked': rec = (info['account'], None, int(info['tokenAmount']['amount']), 0)
            elif t == 'syncNative': native.add(info.get('account'))
        except (KeyError, TypeError, ValueError):
            unparsed += 1; continue
        if rec:
            m = mnt(rec[0]) or mnt(rec[1])
            flows.append({'src': rec[0], 'dst': rec[1], 'out': rec[2], 'in': rec[3], 'type': t, 'cat': cat, 'cnode': cnode['id'] if cnode else None, 'mint': m})
    net = defaultdict(int)
    for f in flows:
        if f['src']: net[f['src']] -= f['out']
        if f['dst']: net[f['dst']] += f['in']
    unknown = sorted(a for a in net if a not in bal)
    unknown_rr = [f for f in flows if ((f['src'] and f['src'] not in bal) or (f['dst'] and f['dst'] not in bal)) and f['mint'] in (RAY, USDC, None)]
    recon = {}
    for a, e in bal.items():
        recon[a] = None if (e['mint'] == WSOL or a in native) else (e['post'] - e['pre'] == net.get(a, 0))
    rr_accts = [a for a, e in bal.items() if e['mint'] in (RAY, USDC)]
    rr_ok = unparsed == 0 and not unknown_rr and all(recon[a] for a in rr_accts)
    res.update({'programs_top': [ix.get('programId') for ix in msg['instructions']], 'kinds': sorted({n['kind'] for n in nodes}),
                'unparsed_token_instructions': unparsed, 'flows_to_unknown_accounts': unknown, 'ray_usdc_reconciled': rr_ok,
                'other_mint_unreconciled_accounts': sorted(a for a, v in recon.items() if v is False and bal[a]['mint'] not in (RAY, USDC))})
    od = {}
    for o, m in PAIRS:
        od[o + ':' + m] = sum(e['post'] - e['pre'] for e in bal.values() if e['owner'] == OWN[o] and e['mint'] == MINT[m])
    res['owner_deltas'] = od
    res['ata_deltas'] = {k: (bal[x]['post'] - bal[x]['pre']) if x in bal else 0 for k, x in ATAS.items()}
    comps = []
    # swaps: channel-level net per mint, counted once per transaction
    sw = defaultdict(int); swo = defaultdict(lambda: defaultdict(int))
    for f in flows:
        if f['cat'] != 'SWAP': continue
        for sign, a, amt in ((-1, f['src'], f['out']), (1, f['dst'], f['in'])):
            if a and own(a) in CHANNEL: sw[mnt(a)] += sign * amt; swo[own(a)][mnt(a)] += sign * amt
    rn = sw.get(RAY, 0); paid = {m: -v for m, v in sw.items() if m != RAY and v < 0}; got = {m: v for m, v in sw.items() if m != RAY and v > 0}
    by_owner = {NAME[o]: d[RAY] for o, d in swo.items() if d.get(RAY)}
    payers = sorted(NAME[o] for o, d in swo.items() if any(v < 0 for m, v in d.items() if m != RAY))
    if rn > 0 and paid: comps.append({'type': 'SWAP_ACQUISITION', 'ray_raw': rn, 'paid_raw': paid, 'other_received_raw': got, 'ray_by_owner': by_owner, 'payers': payers})
    elif rn > 0: comps.append({'type': 'SWAP_ANOMALY', 'ray_raw': rn, 'ray_by_owner': by_owner})
    elif rn < 0: comps.append({'type': 'SWAP_DISPOSAL', 'ray_raw': -rn, 'received_raw': got, 'paid_raw': paid})
    elif any(sw.values()): comps.append({'type': 'NON_RAY_SWAP', 'paid_raw': paid, 'received_raw': got})
    # collects: legs with identity and reconciliation
    legs = []; collect_nodes = 0
    for n in nodes:
        if n['kind'] not in ('COLLECT_PROTOCOL', 'COLLECT_FUND', 'COLLECT_CREATOR', 'AMM_V4_PNL'): continue
        collect_nodes += 1
        prog = n['ix'].get('programId'); accts = n['ix'].get('accounts') or []
        mine = [f for f in flows if f['cnode'] == n['id']]
        if n['kind'] == 'AMM_V4_PNL':
            for f in mine:
                legs.append({'kind': 'AMM_V4_PNL', 'program': prog, 'mint': f['mint'], 'amount_raw': f['in'], 'recipient': f['dst'], 'recipient_owner': own(f['dst']),
                             'identity_ok': None, 'reconciled': recon.get(f['dst']), 'channel': 'AMM_V4_PNL_SEPARATE'})
            continue
        sl = collect_slots(n['kind'], prog, n['ix'], accts)
        if sl is None:
            legs.append({'kind': n['kind'], 'program': prog, 'identity_ok': False, 'identity_failures': ['account list shorter than documented'], 'reconciled': None, 'channel': 'UNKNOWN'})
            continue
        for f in mine:
            side = next((i for i in (0, 1) if f['src'] == sl['vaults'][i] and f['dst'] == sl['recipients'][i]), None)
            fails = []
            if side is None: fails.append('transfer is not vault_i -> recipient_i')
            else:
                if mnt(sl['vaults'][side]) != sl['mints'][side] or f['mint'] != sl['mints'][side]: fails.append('mint differs from vault mint slot')
                if own(sl['vaults'][side]) != sl['vault_owner']: fails.append('vault owner is not the documented pool/authority account')
                pdec = panel_dec.get(sl['pool'])
                if pdec is not None and sl['vaults'][side] != (pdec['vaultA'], pdec['vaultB'])[side]: fails.append('vault differs from panel pool state')
            signer = sl['signer']; co = cfg_owner.get(sl['config'])
            role = 'program_admin' if signer == OWN['program_admin'] else ('config_owner' if co and signer in co.values() else ('documented_collector' if signer in COLLECTORS else 'other'))
            ro = own(f['dst'])
            if n['kind'] == 'COLLECT_PROTOCOL':
                ch = ('COLLECTED_RAY_FEE' if f['mint'] == RAY else 'RAY_CHANNEL_INVENTORY') if ro in COLLECTORS else 'PROTOCOL_FEE_OTHER_RECIPIENT'
            else:
                ch = 'FUND_CHANNEL_SEPARATE' if n['kind'] == 'COLLECT_FUND' else 'CREATOR_CHANNEL_SEPARATE'
            legs.append({'kind': n['kind'], 'program': 'CLMM' if prog == CLMM else 'CPMM', 'pool': sl['pool'], 'panel': sl['pool'] in panel_dec,
                         'side': side, 'mint': f['mint'], 'amount_raw': f['in'], 'recipient': f['dst'], 'recipient_owner': ro,
                         'recipient_owner_name': NAME.get(ro), 'signer_role': role, 'requested_raw': sl['requested'],
                         'identity_ok': not fails, 'identity_failures': fails, 'reconciled': recon.get(f['dst']) is True,
                         'isolated_recipient_flow': net.get(f['dst']) == f['in'], 'channel': ch})
    res['collect_instructions'] = collect_nodes
    res['collect_legs'] = legs
    for l in legs:
        if l.get('recipient_owner') in CHANNEL and l.get('mint') is not None:
            comps.append({'type': 'COLLECT_LEG', 'kind': l['kind'], 'channel': l['channel'], 'mint': l['mint'], 'amount_raw': l['amount_raw'], 'to_owner': NAME.get(l['recipient_owner'])})
    # other flows touching the channel
    for f in flows:
        if f['cat'] in ('SWAP', 'COLLECT_PROTOCOL', 'COLLECT_FUND', 'COLLECT_CREATOR', 'AMM_V4_PNL'):
            if f['cat'] != 'SWAP' and not any(l.get('recipient') == f['dst'] and l.get('amount_raw') == f['in'] for l in legs):
                if (own(f['src']) in CHANNEL or own(f['dst']) in CHANNEL) and f['mint'] == RAY:
                    comps.append({'type': 'UNCLASSIFIED', 'reason': 'RAY flow inside a collect instruction that is not a collect leg'})
            continue
        so = own(f['src']) if f['src'] else None; do = own(f['dst']) if f['dst'] else None
        if so not in CHANNEL and do not in CHANNEL: continue
        m = f['mint']
        if f['cat'] != 'DIRECT':
            comps.append({'type': 'UNCLASSIFIED' if m == RAY else 'OTHER_PROGRAM_FLOW', 'category': f['cat'], 'mint': m, 'amount_raw': f['in'] or f['out']})
            continue
        if f['src'] is None or f['dst'] is None:
            comps.append({'type': 'UNCLASSIFIED' if m == RAY else 'OTHER_MINT_SUPPLY_CHANGE', 'reason': f['type'], 'mint': m}); continue
        if so == do: typ = 'SELF_TRANSFER'
        elif m == RAY:
            typ = ('BUYBACK_HOLDING_TRANSFER' if (so in COLLECTORS and do == HOLDING) else 'HOLDING_INFLOW_OTHER' if do == HOLDING
                   else 'HOLDING_OUTFLOW' if so == HOLDING else 'RAY_TRANSFER_IN' if do in COLLECTORS else 'RAY_TRANSFER_OUT')
        elif m == USDC:
            typ = 'TREASURY_SWEEP' if (so in COLLECTORS and do in TREASURY) else ('USDC_TRANSFER_IN' if do in CHANNEL else 'USDC_TRANSFER_OUT')
        else: typ = 'OTHER_MINT_TRANSFER'
        comps.append({'type': typ, 'mint': m, 'amount_raw': f['in'], 'from_owner': NAME.get(so, so), 'to_owner': NAME.get(do, do), 'to_treasury': do in TREASURY})
    res['components'] = comps
    touches = any(e['mint'] == RAY and e['owner'] in CHANNEL and e['post'] != e['pre'] for e in bal.values()) or \
        any(f['mint'] == RAY and (own(f['src']) in CHANNEL or own(f['dst']) in CHANNEL) for f in flows)
    owner_ray_ok = True
    for o in CHANNEL:
        fl = sum((f['in'] if own(f['dst']) == o else 0) - (f['out'] if own(f['src']) == o else 0) for f in flows if f['mint'] == RAY)
        dl = sum(e['post'] - e['pre'] for e in bal.values() if e['owner'] == o and e['mint'] == RAY)
        if fl != dl: owner_ray_ok = False
    res['touches_channel_ray'] = touches
    res['channel_rayusdc_accounts_moved'] = sorted(a for a, e in bal.items() if e['owner'] in CHANNEL and e['mint'] in (RAY, USDC) and e['post'] != e['pre'])
    res['r4_ok'] = (not touches) or (rr_ok and owner_ray_ok and not any(c['type'] in ('UNCLASSIFIED', 'SWAP_ANOMALY') for c in comps))
    return res


def evaluate(E):
    rows = E['rows']
    out = {'protocol': E.get('protocol'), 'hashes': E.get('hashes'), 'stopped': E.get('stopped'), 'tx_stage': E.get('tx'), 'gates': {}, 'labels': {}}
    sends = [r['send_ms'] for r in rows]; recvs = [r['recv_ms'] for r in rows]
    gaps = [b - a for a, b in zip(sends, sends[1:])]
    jup = [r for r in rows if r['kind'] == 'jup']; jg = [b['send_ms'] - a['send_ms'] for a, b in zip(jup, jup[1:])]
    st = defaultdict(int)
    for r in rows: st[str(r['status'])] += 1
    by_stage = defaultdict(int)
    for r in rows: by_stage[r['stage']] += 1
    wall = (max(recvs) - min(sends)) / 1000 if rows else 0
    out['run'] = {'reads': len(rows), 'reads_reported': E.get('reads'), 'bytes_received': sum(r['bytes'] for r in rows), 'first_send_utc': iso(min(sends)) if rows else None,
                  'last_recv_utc': iso(max(recvs)) if rows else None, 'wall_s': round(wall, 1), 'http_status_counts': dict(st), 'reads_by_stage': dict(by_stage),
                  'min_start_gap_ms': min(gaps) if gaps else None, 'min_jupiter_gap_ms': min(jg) if jg else None,
                  'jupiter_send_phase_s': [round((r['send_ms'] % 300000) / 1000, 1) for r in jup]}
    out['run']['bounds_ok'] = (len(rows) <= 250 and out['run']['bytes_received'] <= 30e6 and wall <= 1200 and (not gaps or min(gaps) >= 1000)
                               and (not jg or min(jg) >= 3000) and all(80 <= p <= 290 for p in out['run']['jupiter_send_phase_s']))
    lab = {r['label']: r for r in rows}
    # discovery and panel
    d = J(lab.get('S1_discovery_fee24h'))
    lst = (d.get('data') if isinstance(d.get('data'), list) else (d.get('data') or {}).get('data', [])) if d else []
    sel = [x for x in lst if x and x.get('programId') in (CLMM, CPMM)][:20]
    out['discovery'] = {'success': d.get('success') if d else None, 'page_items': len(lst), 'panel': len(sel), 'clmm': sum(x['programId'] == CLMM for x in sel),
                        'cpmm': sum(x['programId'] == CPMM for x in sel), 'browser_panel_matches_rule': [x['id'] for x in sel] == [x['id'] for x in (E.get('panel') or [])]}
    api = {x['id']: x for x in sel}
    # balances
    bal = {'A': {}, 'B': {}}; r1_bal = []
    ata_ok = all(ata(OWN[o], MINT[m]) == ATAS[o + ':' + m] for o, m in PAIRS) and ((E.get('cfg') or {}).get('atas') == ATAS)
    for r in rows:
        if r['label'] not in ('S3_balances_A', 'S5_balances_B'): continue
        tag = 'A' if r['label'].startswith('S3') else 'B'; keys = B(r)['params'][0]; j = J(r)
        if not j or keys != [ATAS[o + ':' + m] for o, m in PAIRS]: continue
        for (o, m), k, a in zip(PAIRS, keys, j['result']['value']):
            if a is None: amt, exists = 0, False
            else:
                info = ((a.get('data') or {}).get('parsed') or {}).get('info') or {} if isinstance(a.get('data'), dict) else {}
                if a.get('owner') != TOKEN or info.get('mint') != MINT[m] or info.get('owner') != OWN[o]: r1_bal.append({'pair': o + ':' + m, 'snapshot': tag, 'account': k})
                amt, exists = int(((info.get('tokenAmount') or {}).get('amount')) or 0), True
            bal[tag][o + ':' + m] = {'slot': j['result']['context']['slot'], 'amount': amt, 'exists': exists, 'account': k, 'recv_utc': iso(r['recv_ms'])}
    have_b = len(bal['B']) == len(PAIRS)
    # panel state and configs
    pools = defaultdict(dict)
    for r in rows:
        if not (r['label'].startswith('S4_panel_A_') or r['label'].startswith('S6_panel_B_')): continue
        tag = 'A' if r['label'].startswith('S4') else 'B'; j = J(r)
        if not j: continue
        for pid, a in zip(B(r)['params'][0], j['result']['value']): pools[pid][tag] = {'acct': a, 'slot': j['result']['context']['slot']}
    layout = {}; dec = defaultdict(dict); disc = defaultdict(set)
    for pid, snaps in pools.items():
        prog = (api.get(pid) or {}).get('programId'); reasons = []
        for tag, v in snaps.items():
            a = v['acct']
            if a is None or prog is None: reasons.append('missing account or API entry (%s)' % tag); continue
            b = base64.b64decode(a['data'][0])
            if a['owner'] != prog: reasons.append('owner %s' % a['owner'])
            if len(b) != SIZE.get(prog): reasons.append('length %d' % len(b)); continue
            disc[prog].add(b[:8].hex()); dd = decode_pool(prog, b); dec[pid][tag] = dict(dd, slot=v['slot'])
            if dd['mintA'] != api[pid]['mintA']['address'] or dd['mintB'] != api[pid]['mintB']['address']: reasons.append('mint order/address')
            if dd['decA'] != api[pid]['mintA']['decimals'] or dd['decB'] != api[pid]['mintB']['decimals']: reasons.append('decimals')
        layout[pid] = sorted(set(reasons))
    for prog, ds in disc.items():
        if len(ds) > 1:
            for pid in layout:
                if (api.get(pid) or {}).get('programId') == prog: layout[pid].append('discriminator differs within type')
    passed = [p for p, rs in layout.items() if not rs and 'A' in dec[p]]
    need = 15 if len(sel) >= 20 else math.ceil(0.75 * len(sel))
    cfg_owner = {}; cfg_rep = {}
    for r in rows:
        if not r['label'].startswith('S4_configs_batch'): continue
        j = J(r)
        if not j: continue
        for cid, a in zip(B(r)['params'][0], j['result']['value']):
            if a is None or a['owner'] not in CFG_SIZE: cfg_rep[cid] = {'error': 'missing or unknown owner'}; continue
            b = base64.b64decode(a['data'][0])
            if len(b) != CFG_SIZE[a['owner']]: cfg_rep[cid] = {'error': 'length %d' % len(b)}; continue
            c = decode_config(a['owner'], b); cfg_owner[cid] = c
            cfg_rep[cid] = dict(c, type='CLMM' if a['owner'] == CLMM else 'CPMM', protocol_owner_is_documented_collector=c['protocol_owner'] == DOC_COLLECTOR[a['owner']],
                                fund_owner_is_documented=c['fund_owner'] == FUND_DOC[a['owner']])
    r1 = len(passed) >= need and not r1_bal and ata_ok and len(bal['A']) == len(PAIRS) and d is not None
    out['gates']['R1_identity'] = {'pass': r1, 'panel_layout_passed': len(passed), 'of': len(sel), 'needed': need, 'canonical_atas_rederived_and_match': ata_ok,
                                   'balance_accounts_exist': {k: [bal['A'].get(k, {}).get('exists'), bal['B'].get(k, {}).get('exists')] for k in ATAS},
                                   'layout_failures': {p: rs for p, rs in layout.items() if rs}, 'balance_identity_failures': r1_bal,
                                   'configs': cfg_rep, 'configs_with_undocumented_protocol_owner': sorted(c for c, v in cfg_rep.items() if v.get('protocol_owner_is_documented_collector') is False)}
    panel_dec = {p: dec[p]['A'] for p in passed}
    # signature lists and coverage
    win = None
    if have_b:
        win = {'lo': bal['A'][PAIRS[0][0] + ':' + PAIRS[0][1]]['slot'], 'hi': bal['B'][PAIRS[0][0] + ':' + PAIRS[0][1]]['slot']}
    sigs = defaultdict(list); pages = defaultdict(int)
    for r in rows:
        if not r['label'].startswith('S7_sigs_'): continue
        addr = B(r)['params'][0]; j = J(r)
        if not j: continue
        pages[addr] += 1; sigs[addr].append(j['result'])
    watched = E.get('watched') or []
    cov = {}
    for w in watched:
        a = w['address']; pg = sigs.get(a, []); ent = [e for p in pg for e in p]
        covered = bool(pg) and (len(pg[-1]) < 1000 or (pg[-1] and pg[-1][-1]['slot'] <= win['lo']))
        cov[a] = {'kind': w['kind'], 'owner': w['owner'], 'mint': w['mint'], 'pages': len(pg), 'entries': len(ent), 'covered_to_window_lo': covered,
                  'newest_slot': ent[0]['slot'] if ent else None, 'newest_at_or_after_window_hi': (ent[0]['slot'] >= win['hi']) if (ent and win) else None,
                  'in_window_success': sum(1 for e in ent if win and win['lo'] < e['slot'] <= win['hi'] and e.get('err') is None),
                  'in_window_failed': sum(1 for e in ent if win and win['lo'] < e['slot'] <= win['hi'] and e.get('err') is not None)}
    r2 = bool(watched) and all(v['covered_to_window_lo'] for v in cov.values())
    out['window'] = win; out['window_matches_browser'] = win == E.get('window')
    out['gates']['R2_coverage'] = {'pass': r2, 'token_accounts_covered': sum(v['covered_to_window_lo'] for v in cov.values() if v['kind'] == 'token_account'),
                                   'token_accounts': sum(v['kind'] == 'token_account' for v in cov.values()),
                                   'wallet_lists_covered': all(v['covered_to_window_lo'] for v in cov.values() if v['kind'] == 'wallet'), 'per_address': cov}
    # candidates (recomputed) and availability
    cand = {}; failed = set()
    for w in watched:
        pr = 1 if w['kind'] == 'token_account' else 2
        for e in (x for p in sigs.get(w['address'], []) for x in p):
            if not (win and win['lo'] < e['slot'] <= win['hi']): continue
            if e.get('err') is not None: failed.add(e['signature']); continue
            c = cand.setdefault(e['signature'], {'slot': e['slot'], 'priority': pr}); c['priority'] = min(c['priority'], pr)
    txres = {}
    for r in rows:
        if not r['label'].startswith('S8_tx_'): continue
        j = J(r)
        if j is not None and 'result' in j: txres[B(r)['params'][0]] = j['result']
    p1 = [s for s, c in cand.items() if c['priority'] == 1]
    miss1 = [s for s in p1 if txres.get(s) is None]; miss_all = [s for s in cand if txres.get(s) is None]
    out['candidates'] = {'distinct_success_in_window': len(cand), 'priority1': len(p1), 'priority2': len(cand) - len(p1), 'failed_in_window_distinct': len(failed),
                         'fetched_nonnull': sum(1 for s in cand if txres.get(s) is not None), 'null_results': sum(1 for s in txres if txres[s] is None),
                         'browser_candidates_match': sorted(cand) == sorted(c['signature'] for c in (E.get('candidates') or []))}
    r3a, r3b = bool(have_b) and not miss1, bool(have_b) and not miss_all
    out['gates']['R3_availability'] = {'R3a_target_scope_pass': r3a, 'R3b_full_scope_pass': r3b, 'priority1_missing': len(miss1), 'all_missing': len(miss_all)}
    # per-transaction analysis
    txs = []
    for s in sorted(txres, key=lambda s: (txres[s]['slot'] if txres[s] else 0, s)):
        if txres[s] is None: continue
        a = analyze_tx(s, txres[s], panel_dec, cfg_owner)
        a['slot_matches_list'] = s in cand and cand[s]['slot'] == a['slot']; a['priority'] = (cand.get(s) or {}).get('priority')
        txs.append(a)
    r4_fail = [t['signature'] for t in txs if not t['r4_ok']]
    canon = set(ATAS.values())
    noncanon = sorted({(t['signature'], a) for t in txs for a in t.get('channel_rayusdc_accounts_moved', []) if a not in canon})
    out['noncanonical_channel_accounts_moved'] = [list(x) for x in noncanon[:50]]
    out['gates']['R4_reconciliation'] = {'pass': not r4_fail, 'transactions_analyzed': len(txs), 'touching_channel_ray': sum(t['touches_channel_ray'] for t in txs),
                                         'failures': r4_fail[:50], 'nonsuccess_fetched': sum(1 for t in txs if not t['success']),
                                         'other_mint_unreconciled_tx': sum(1 for t in txs if t['other_mint_unreconciled_accounts'])}
    # R5 window reconciliation
    r5 = {}; r5_ok = None
    if r2 and r3a:
        r5_ok = True
        for o, m in PAIRS:
            k = o + ':' + m; a, b = bal['A'][k], bal['B'][k]
            ssum = sum(t['ata_deltas'][k] for t in txs if t['success'] and a['slot'] < t['slot'] <= b['slot'])
            r5[k] = {'A_slot': a['slot'], 'B_slot': b['slot'], 'A_raw': a['amount'], 'B_raw': b['amount'], 'B_minus_A_raw': b['amount'] - a['amount'], 'sum_tx_deltas_raw': ssum,
                     'match': b['amount'] - a['amount'] == ssum}
            r5_ok = r5_ok and r5[k]['match']
    out['gates']['R5_window_reconciliation'] = {'evaluated': r5_ok is not None, 'pass': r5_ok, 'pairs': r5}
    # collection link
    legs = [dict(l, signature=t['signature'], slot=t['slot']) for t in txs if t['success'] for l in t['collect_legs']]
    proto = [l for l in legs if l['kind'] == 'COLLECT_PROTOCOL']
    good = [l for l in proto if l.get('identity_ok') and l.get('reconciled') and (l.get('amount_raw') or 0) > 0]
    n_collect_tx = sum(1 for t in txs if t['success'] and t['collect_instructions'])
    if good: cl = 'ESTABLISHED'
    elif not n_collect_tx: cl = 'UNKNOWN (no collect observed; not an economic rejection)'
    elif not proto: cl = 'UNKNOWN (collect instructions observed without CollectProtocolFee legs)'
    else: cl = 'FAILED (CollectProtocolFee legs observed; none passes identity and reconciliation)'
    chan = defaultdict(lambda: defaultdict(int))
    for l in proto:
        chan[l['channel']][l.get('mint')] += l.get('amount_raw') or 0
    out['collection_link'] = {'label': cl, 'collect_transactions': n_collect_tx, 'protocol_legs': len(proto), 'protocol_legs_linked': len(good),
                              'fund_legs': sum(l['kind'] == 'COLLECT_FUND' for l in legs), 'creator_legs': sum(l['kind'] == 'COLLECT_CREATOR' for l in legs),
                              'amm_v4_pnl_legs': sum(l['kind'] == 'AMM_V4_PNL' for l in legs), 'panel_protocol_legs': sum(1 for l in proto if l.get('panel')),
                              'pools_with_protocol_legs': len({l.get('pool') for l in proto}),
                              'protocol_raw_by_channel_and_mint': {c: dict(v) for c, v in chan.items()},
                              'completeness': 'complete for watched lists' if r3b and out['gates']['R2_coverage']['wallet_lists_covered'] else 'selected sample (wallet-list scope incomplete)',
                              'examples': good[:5] or proto[:5]}
    sr = defaultdict(int)
    for l in proto: sr[l.get('signer_role')] += 1
    out['collection_link']['signer_roles'] = dict(sr)
    # panel cross-check
    xc = []
    for pid in passed:
        if 'B' not in dec[pid]: continue
        A_, B_ = dec[pid]['A'], dec[pid]['B']
        for c in A_['fees']:
            if B_['fees'][c] < A_['fees'][c]:
                kind = {'protocol': 'COLLECT_PROTOCOL', 'fund': 'COLLECT_FUND', 'creator': 'COLLECT_CREATOR'}[c.split('_')[0]]
                seen = [l for l in legs if l.get('pool') == pid and l['kind'] == kind and A_['slot'] < l['slot'] <= B_['slot']]
                xc.append({'pool': pid, 'counter': c, 'A_raw': A_['fees'][c], 'B_raw': B_['fees'][c], 'observed_collect_legs': len(seen),
                           'watched_signer': kind == 'COLLECT_PROTOCOL'})
    out['panel_cross_check'] = {'counter_decreases': len(xc), 'protocol_decreases_without_observed_collect': sum(1 for x in xc if x['watched_signer'] and not x['observed_collect_legs']),
                                'fund_or_creator_decreases': sum(1 for x in xc if not x['watched_signer']), 'detail': xc,
                                'pairs_increase': sum(1 for p in passed if 'B' in dec[p] for c in dec[p]['A']['fees'] if dec[p]['B']['fees'][c] > dec[p]['A']['fees'][c]),
                                'pairs_unchanged': sum(1 for p in passed if 'B' in dec[p] for c in dec[p]['A']['fees'] if dec[p]['B']['fees'][c] == dec[p]['A']['fees'][c])}
    # target label
    if not have_b: tl = 'INCOMPLETE (run stopped before balances B: %s)' % E.get('stopped')
    elif not r1 or r4_fail or r5_ok is False: tl = 'FAILED (explicit %s failure)' % ','.join(x for x, bad in (('R1', not r1), ('R4', bool(r4_fail)), ('R5', r5_ok is False)) if bad)
    elif r2 and r3a and r3b and r5_ok and not noncanon: tl = 'MEASURED'
    else: tl = 'PARTIAL (selected sample: %s; no window totals)' % ','.join(x for x, bad in (('R2 coverage', not r2), ('R3a availability', not r3a), ('R3b availability', not r3b),
                                                                                         ('non-canonical channel accounts moved', bool(noncanon))) if bad)
    out['labels'] = {'collection_link': cl, 'target_measurement': tl}
    # components
    comp_counts = defaultdict(int)
    for t in txs:
        for c in t['components']: comp_counts[c['type']] += 1
    out['components'] = dict(comp_counts)
    acq = [dict(c, signature=t['signature'], slot=t['slot'], blockTime=t['blockTime']) for t in txs if t['success'] for c in t['components'] if c['type'] == 'SWAP_ACQUISITION']
    out['scale'] = scale(rows, acq, tl, bal)
    out['flows_summary'] = {'transactions': len(txs), 'swap_acquisitions': len(acq)}
    return out, txs


def scale(rows, acq, tl, bal):
    q = {}
    for r in rows:
        if r['kind'] != 'jup': continue
        j = J(r); lab = r['label']
        if not j: q[lab] = {'status': r['status']}; continue
        rp = j.get('routePlan') or []
        q[lab] = {'inAmount': j.get('inAmount'), 'outAmount': j.get('outAmount'), 'priceImpactPct': j.get('priceImpactPct'), 'contextSlot': j.get('contextSlot'),
                  'hops': len(rp), 'labels': sorted({(x.get('swapInfo') or {}).get('label') for x in rp if x.get('swapInfo')} - {None}), 'recv_utc': iso(r['recv_ms'])}
    quotes = []
    for k, usd in enumerate((1000, 10000)):
        b, s = q.get('S9_quote_buy_%d' % k), q.get('S9_quote_sell_%d' % k)
        e = {'usdc_in': usd, 'buy': b, 'sell': s}
        if b and b.get('outAmount'):
            ray = int(b['outAmount']) / 1e6; e['buy_usdc_per_ray'] = usd / ray if ray else None; e['ray_out'] = ray
        if s and s.get('outAmount') and b and b.get('outAmount'):
            e['sell_usdc_per_ray'] = (int(s['outAmount']) / 1e6) / (int(b['outAmount']) / 1e6)
            e['sequential_round_trip_frac'] = int(s['outAmount']) / (usd * 1e6) - 1
        quotes.append(e)
    items = []
    for a in acq:
        it = {'signature': a['signature'], 'slot': a['slot'], 'blockTime': a['blockTime'], 'ray': a['ray_raw'] / 1e6, 'paid_raw': a['paid_raw'], 'payers': a['payers']}
        if set(a['paid_raw']) == {USDC}: it['usdc_paid'] = a['paid_raw'][USDC] / 1e6; it['usdc_per_ray'] = it['usdc_paid'] / it['ray']
        items.append(it)
    out = {'quotes': quotes, 'quote_caveat': 'sequential public quotes, not fills; one route snapshot, not a universal impact bound',
           'acquisitions_observed': len(items), 'acquisition_examples': items[:10]}
    if items:
        rays = [x['ray'] for x in items]; usd = [x['usdc_paid'] for x in items if 'usdc_paid' in x]
        out['per_acquisition'] = {'median_ray': statistics.median(rays), 'max_ray': max(rays), 'usdc_paid_count': len(usd),
                                  'median_usdc_paid': statistics.median(usd) if usd else None, 'other_paid_mints': sorted({m for x in items for m in x['paid_raw'] if m != USDC}),
                                  'note': 'non-USDC paid mints are unpriced (UNKNOWN); raw units are never summed across mints'}
    if tl == 'MEASURED':
        a0 = min(v['recv_utc'] for v in bal['A'].values()); b0 = max(v['recv_utc'] for v in bal['B'].values())
        secs = (datetime.datetime.fromisoformat(b0.replace('Z', '+00:00')) - datetime.datetime.fromisoformat(a0.replace('Z', '+00:00'))).total_seconds()
        tot_ray = sum(x['ray'] for x in items); tot_usdc = sum(x['usdc_paid'] for x in items if 'usdc_paid' in x)
        out['window_totals'] = {'window_s_receipt_clock': secs, 'acquisitions': len(items), 'ray_acquired': tot_ray, 'usdc_paid_in_usdc_only_acquisitions': tot_usdc,
                                'acquisitions_paid_in_other_mints': sum(1 for x in items if 'usdc_paid' not in x), 'usdc_paid_per_hour': tot_usdc * 3600 / secs if secs else None,
                                'window_usdc_vs_1k': tot_usdc / 1000, 'window_usdc_vs_10k': tot_usdc / 10000,
                                'caveat': 'one ~12-minute window; cannot establish a 30-180 min P90 flow distribution, a forecast edge or income'}
    else:
        out['window_totals'] = None
        out['window_totals_note'] = 'not computed: target label is %s' % tl
    return out


def main():
    study = sys.argv[1]; rawp = os.path.join(study, 'raw', 'ray-pilot-002-raw.json.gz')
    if len(sys.argv) > 2:
        gz = unpack(sys.argv[2:])
        if os.path.exists(rawp) and open(rawp, 'rb').read() != gz: raise SystemExit('refusing to overwrite a different raw file')
        os.makedirs(os.path.dirname(rawp), exist_ok=True)
        if not os.path.exists(rawp): open(rawp, 'wb').write(gz)
    gzb = open(rawp, 'rb').read(); raw = gzip.decompress(gzb); E = json.loads(raw)
    out, txs = evaluate(E)
    out['raw_file_sha256'] = hashlib.sha256(gzb).hexdigest(); out['raw_json_sha256'] = hashlib.sha256(raw).hexdigest()
    s = json.dumps(out, indent=1, sort_keys=True, default=str)
    open(os.path.join(study, 'pilot-002-summary.json'), 'w').write(s + '\n')
    open(os.path.join(study, 'pilot-002-flows.json'), 'w').write(json.dumps(txs, indent=1, sort_keys=True, default=str) + '\n')
    print(json.dumps({'labels': out['labels'], 'gates': {k: v.get('pass', v.get('R3a_target_scope_pass')) for k, v in out['gates'].items()},
                      'run': out['run'], 'collection_link': {k: out['collection_link'][k] for k in ('collect_transactions', 'protocol_legs', 'protocol_legs_linked')},
                      'components': out['components']}, indent=1, sort_keys=True, default=str))


if __name__ == '__main__':
    main()
