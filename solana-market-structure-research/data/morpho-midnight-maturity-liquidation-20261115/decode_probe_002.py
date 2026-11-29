#!/usr/bin/env python3
"""Decode, verify and label Morpho Midnight probe 002 (stdlib only). Presence/coverage and an indicative quote-source check only:
no backtest, forecast, liquidation simulation, PnL or alpha. A quote is not a fill.

usage: python3 -I decode_probe_002.py <study_dir> [<tool-result file with a MORP2 part> ...]
With part files it verifies every part, blob and raw hash and writes raw/probe-002-raw.json.gz (refuses to overwrite a different
file). It then writes probe-002-summary.json into <study_dir>.
"""
import datetime, gzip, hashlib, json, math, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from keccak_abi import decode_market, keccak256, market_id  # noqa: E402

MIDNIGHT = '0xadedd8ab6de832766fedf0fac4992e5c4d3ea18a'
USDC = '0x833589fcd6edb6e08f4c7c32d4f71b54bda02913'; WETH = '0x4200000000000000000000000000000000000006'; ZERO = '0x' + '0' * 40
FACTORY = '0x33128a8fc17869897dce68ed026d694621f6fdfd'; QUOTER = '0x3d4e44eb1374240ce5f1b871ab261cd16335b76a'; GPO = '0x420000000000000000000000000000000000000f'
POOL_INIT_CODE_HASH = bytes.fromhex('e34f199b19b2b4f47f68442619d555527d244f78a3297ea89325f843f87b8b54')
MIN_SQRT_RATIO = 4295128739
T_SAMPLE = 1794762000; WINDOW_S = 2592000; MIN_DEBT = 100_000_000; WAD = 10 ** 18; OSCALE = 10 ** 36; RAMP_S = 3600
CAPS = {'reads': 40, 'bytes': 3145728, 'wall_s': 480, 'min_gap_ms': 1000}
GATE = {'sizable_positions': 20, 'distinct_borrowers': 20, 'distinct_maturities': 3}
LISTED = [('0x24c79f39854ce0e9c6030006459a86ce00f1d32f3820254e67c27b08212234db', 1793372400),
          ('0xbaee1733b9287b3b25e94f792d23097ae3b54f15d01dfbe8ee47fd5e9a4a9f83', 1790780400),
          ('0x5fa5df81fc38dc1b8970cfdb5125c9e9b84a7e5f75ce25dbdfc1ab98ef009730', 1790694000)]
LCOL = [{'token': WETH, 'lltv': 860000000000000000, 'cursor': 300000000000000000, 'oracle': '0xfea2d58cefcb9fcb597723c6bae66ffe4193afe4'},
        {'token': USDC, 'lltv': 980000000000000000, 'cursor': 300000000000000000, 'oracle': '0x4429112b3c00b40cf295db81cfcde39d7d5adc1d'}]
LISTED_RCF = 3000000000
TX = '0x173440c1574f21d0b133c2f11d26179c0e0660a2901d1366aebbe7c71b472a0b'
LIQ_TOPIC0 = '0x' + keccak256(b'Liquidate(address,bytes32,address,uint256,uint256,address,bool,address,address,uint256,uint256,uint256)').hex()
EXPECTED_EVENT = {'market_id': '0x2e7a025cb626e8b69a1e8ca9de0bc249b2c75a3300339494d39865990eef5435', 'collateral': WETH,
                  'borrower': '0xa6e73e41c5bd60c998718f243d99dbdac44b8b6a', 'caller': '0x5ac9bc14376bf2727c6211960cf3cec1e2f295bd',
                  'seized_assets': 456076197112831, 'repaid_units': 1001899, 'post_maturity_mode': True,
                  'receiver': '0x5ac9bc14376bf2727c6211960cf3cec1e2f295bd', 'payer': '0x5ac9bc14376bf2727c6211960cf3cec1e2f295bd',
                  'bad_debt': 0, 'latest_loss_factor': 0, 'latest_continuous_fee_credit': 0, 'created_at': 1793374417, 'maturity': 1793372400,
                  'source': 'probe-001 API transactions payload (raw/probe-001-raw.json.gz)'}
TIERS = [500, 3000, 100, 10000]


def dec14(s):
    acc = bits = 0; out = bytearray()
    for ch in s:
        v = ord(ch) - 0x4E00
        if not 0 <= v < 16384: raise SystemExit('bad symbol in body')
        acc = (acc << 14) | v; bits += 14
        while bits >= 8: bits -= 8; out.append((acc >> bits) & 0xFF)
        acc &= (1 << bits) - 1
    return bytes(out)


def unpack(files):
    parts = {}; meta = None
    for f in files:
        arr = json.load(open(f, encoding='utf-8')); t = arr[0]['text']
        val = json.loads(t[t.find('"'):t.rfind('"') + 1])
        head, body = val.split('|', 1); h = head.split(' ')
        if h[0] != 'MORP2' or len(h) != 8: raise SystemExit('not a MORP2 part: ' + f)
        k, n, gzb, gzs, raws, ps, plen = int(h[1]), int(h[2]), int(h[3]), h[4], h[5], h[6], int(h[7])
        part = body[:plen]
        if len(part) != plen or hashlib.sha256(part.encode('utf-8')).hexdigest() != ps: raise SystemExit('part sha/length mismatch: ' + f)
        if body[plen:].strip('x'): raise SystemExit('unexpected characters after part: ' + f)
        if meta is not None and meta != (n, gzb, gzs, raws): raise SystemExit('parts come from different exports')
        meta = (n, gzb, gzs, raws); parts[k] = part
    n, gzb, gzs, raws = meta
    if sorted(parts) != list(range(n)): raise SystemExit('missing parts')
    txt = ''.join(parts[k] for k in range(n))
    if len(txt) != math.ceil(gzb * 8 / 14): raise SystemExit('encoded length mismatch')
    gz = dec14(txt)[:gzb]
    if hashlib.sha256(gz).hexdigest() != gzs: raise SystemExit('blob sha mismatch')
    if hashlib.sha256(gzip.decompress(gz)).hexdigest() != raws: raise SystemExit('raw sha mismatch')
    return gz


def iso(v, s=False):
    if v is None: return None
    return datetime.datetime.fromtimestamp(v if s else v / 1000, datetime.timezone.utc).isoformat().replace('+00:00', 'Z')


def J(r):
    if r is None or r['status'] != 200 or r['err']: return None
    try: j = json.loads(r['text'])
    except Exception: return None
    if r['kind'] == 'rpc' and (not isinstance(j, dict) or 'error' in j or 'result' not in j): return None
    if r['kind'] == 'api' and (not isinstance(j, dict) or 'error' in j or 'data' not in j): return None
    return j


def hx(v): return int(v, 16) if isinstance(v, str) and v.startswith('0x') and len(v) > 2 else None


def words(res):
    if not isinstance(res, str) or not res.startswith('0x') or (len(res) - 2) % 64: return None
    return [int(res[2 + 64 * i: 66 + 64 * i], 16) for i in range((len(res) - 2) // 64)]


def toint(v):
    return int(v) if isinstance(v, (int, str)) and not isinstance(v, bool) and str(v).isdigit() else None


def addr_of(word_int): return '0x' + ('%064x' % word_int)[24:]


def max_lif(lltv, cursor): return WAD * WAD // (WAD - cursor * (WAD - lltv) // WAD)


def pool_address(fee):
    t0, t1 = sorted([WETH, USDC])
    salt = keccak256(bytes(12) + bytes.fromhex(t0[2:]) + bytes(12) + bytes.fromhex(t1[2:]) + fee.to_bytes(32, 'big'))
    return '0x' + keccak256(b'\xff' + bytes.fromhex(FACTORY[2:]) + salt + POOL_INIT_CODE_HASH)[12:].hex()


def qual_u(m):
    if not m or not re.fullmatch(r'0x[0-9a-fA-F]{64}', str(m.get('market_id', ''))) or m.get('chain_id') != 8453: return False
    if str(m.get('loan_token', '')).lower() != USDC or str(m.get('liquidator_gate', '')).lower() != ZERO: return False
    if not isinstance(m.get('maturity'), int) or isinstance(m.get('maturity'), bool) or m['maturity'] < T_SAMPLE: return False
    cols = m.get('collaterals') or []
    toks = [str((c or {}).get('token', '')).lower() for c in cols]
    return bool(cols) and WETH in toks and all(t in (WETH, USDC) for t in toks)


def evaluate(E, frozen):
    rows = E['rows']; lab = {r['label']: r for r in rows}
    sends = [r['send_ms'] for r in rows]; gaps = [b - a for a, b in zip(sends, sends[1:])]
    st = {}
    for r in rows: st[str(r['status'])] = st.get(str(r['status']), 0) + 1
    wall = (max(r['recv_ms'] for r in rows) - min(sends)) / 1000 if rows else 0
    run = {'reads': len(rows), 'api_reads': sum(r['kind'] == 'api' for r in rows), 'rpc_reads': sum(r['kind'] == 'rpc' for r in rows),
           'bytes_received': sum(r['bytes'] for r in rows), 'wall_s': round(wall, 1), 'first_send_utc': iso(min(sends)) if rows else None,
           'last_recv_utc': iso(max(r['recv_ms'] for r in rows)) if rows else None, 'http_status_counts': st, 'min_start_gap_ms': min(gaps) if gaps else None,
           'errors': [(r['label'], r['status'], r['err']) for r in rows if r['status'] != 200 or r['err']], 'stopped': E.get('stopped'), 'budget_skips': E.get('skips') or []}
    run['bounds_ok'] = (run['reads'] <= CAPS['reads'] and run['bytes_received'] <= CAPS['bytes'] and wall <= CAPS['wall_s'] and (not gaps or min(gaps) >= CAPS['min_gap_ms']))
    h = E.get('hashes') or {}
    out = {'protocol': E.get('protocol'), 'run': run,
           'integrity': {'worker_sha256': h.get('worker_sha256'), 'launcher_sha256': h.get('launcher_sha256'), 'lst_instance_untouched': h.get('lst_instance'),
                         'matches_freeze': h.get('worker_sha256') == frozen.get('worker') and h.get('launcher_sha256') == frozen.get('launcher')}}
    # ---- sample
    d = J(lab.get('A2_discovery')); items = (d or {}).get('data') or []
    sel = sorted([m for m in items if qual_u(m)], key=lambda m: (m['maturity'], m['market_id'].lower()))[:10]
    page_maturities = [m.get('maturity') for m in items if isinstance(m.get('maturity'), int)]
    out['sample'] = {'label': 'DEVELOPMENT (sample rule changed after probe 001; never untouched confirmation)', 'discovery_ok': d is not None, 'page_items': len(items),
                     'discovery_cursor_non_null': bool((d or {}).get('cursor')), 'page_last_maturity_utc': iso(max(page_maturities), s=True) if page_maturities else None,
                     'upcoming_selected': len(sel), 'browser_selection_matches_rule': [m['market_id'] for m in sel] == [m['market_id'] for m in (E.get('upcoming') or [])],
                     'page': [{'market_id': m.get('market_id'), 'maturity_utc': iso(m.get('maturity'), s=True) if isinstance(m.get('maturity'), int) else None,
                               'listed': m.get('listed'), 'enter_gate': m.get('enter_gate'), 'liquidator_gate': m.get('liquidator_gate'),
                               'collateral_tokens': [str((c or {}).get('token', '')).lower() for c in m.get('collaterals') or []],
                               'total_units_raw_units_not_debt': m.get('total_units'), 'selected': m in sel} for m in items]}
    markets = [{'k': i, 'group': 'L', 'market_id': mid, 'maturity': mat, 'listed': True, 'collaterals': LCOL, 'rcf_threshold': LISTED_RCF, 'enter_gate': ZERO}
               for i, (mid, mat) in enumerate(LISTED)]
    for m in sel:
        markets.append({'k': len(markets), 'group': 'U', 'market_id': m['market_id'], 'maturity': m['maturity'], 'listed': m.get('listed'),
                        'collaterals': [{'token': str(c['token']).lower(), 'lltv': toint(c.get('lltv')), 'cursor': toint(c.get('liquidation_cursor')), 'oracle': str(c.get('oracle')).lower()}
                                        for c in m['collaterals']],
                        'rcf_threshold': toint(m.get('rcf_threshold')), 'enter_gate': str(m.get('enter_gate') or ZERO).lower()})
    out['sample']['census_order_matches_browser'] = [m['market_id'] for m in markets] == [c['market_id'] for c in (E.get('census') or [])]
    # ---- census from raw pages
    pages = {}
    for r in rows:
        mm = re.fullmatch(r'A[345]_pos_(\d+)_p(\d+)', r['label'])
        if mm: pages.setdefault(int(mm.group(1)), []).append(r)
    census = []; per_market = []
    for M in markets:
        prs = sorted(pages.get(M['k'], []), key=lambda r: r['i'])
        js = [J(r) for r in prs]
        if not prs or js[0] is None:
            per_market.append({'k': M['k'], 'group': M['group'], 'market_id': M['market_id'], 'status': 'NOT_READ', 'pages': len(prs)}); continue
        seen = set(); debts = []; final_cursor = None; ok_pages = 0; dups = 0
        tok_index = {c['token']: i for i, c in enumerate(M['collaterals'])}
        for r, j in zip(prs, js):
            if j is None: break
            ok_pages += 1; final_cursor = j.get('cursor') or None
            for p in j.get('data') or []:
                debts.append(int(p.get('debt') or 0) if str(p.get('debt', '')).isdigit() else None)
                u = str(p.get('user_address', '')).lower()
                if u in seen: dups += 1; continue
                seen.add(u)
                debt = int(p['debt']) if str(p.get('debt', '')).isdigit() else 0
                cols = []
                for c in p.get('collaterals') or []:
                    t = str((c or {}).get('token', '')).lower(); a = int(c.get('amount') or 0) if str(c.get('amount', '')).isdigit() else None
                    cols.append({'token': t, 'index': tok_index.get(t), 'amount_raw': a})
                census.append({'k': M['k'], 'group': M['group'], 'market_id': M['market_id'], 'maturity': M['maturity'], 'maturity_utc': iso(M['maturity'], s=True),
                               'user': p.get('user_address'), 'debt_raw': debt, 'debt_usdc': debt / 1e6, 'collaterals': cols,
                               'unknown_collateral_token': any(c['index'] is None for c in cols), 'page_recv_utc': iso(r['recv_ms'])})
        last_debt = debts[-1] if debts else None
        nonincreasing = all(a is not None and b is not None and a >= b for a, b in zip(debts, debts[1:]))
        if ok_pages < len(prs): status = 'INCOMPLETE_PAGE_ERROR'
        elif final_cursor is None: status = 'COMPLETE'
        elif last_debt is not None and last_debt < MIN_DEBT and nonincreasing: status = 'SIZABLE_COMPLETE_DUST_TAIL_TRUNCATED'
        else: status = 'TRUNCATED'
        per_market.append({'k': M['k'], 'group': M['group'], 'market_id': M['market_id'], 'maturity_utc': iso(M['maturity'], s=True), 'listed': M['listed'],
                           'pages': ok_pages, 'items': len(debts), 'unique_users': len(seen), 'duplicates': dups, 'final_cursor_non_null': final_cursor is not None,
                           'last_item_debt_raw': last_debt, 'debt_nonincreasing': nonincreasing, 'status': status,
                           'positions_debt_ge_1': sum(1 for c in census if c['k'] == M['k']),
                           'positions_debt_ge_100usdc': sum(1 for c in census if c['k'] == M['k'] and c['debt_raw'] >= MIN_DEBT),
                           'sum_debt_ge_100usdc_usdc': sum(c['debt_usdc'] for c in census if c['k'] == M['k'] and c['debt_raw'] >= MIN_DEBT)})
    census.sort(key=lambda c: (-c['debt_raw'], c['k'], str(c['user']).lower()))
    statuses = [m['status'] for m in per_market]
    out['census'] = {'per_market': per_market, 'positions_debt_ge_1': len(census), 'positions_debt_ge_100usdc': sum(c['debt_raw'] >= MIN_DEBT for c in census),
                     'positions': census[:300], 'positions_listed_out': max(0, len(census) - 300),
                     'note': 'debt = stored face debt in loan-token units; total_units and permitted collateral lists are not used as debt or holdings'}
    # ---- matured listed presence
    Lc = [c for c in census if c['group'] == 'L']; Ls = [c for c in Lc if c['debt_raw'] >= MIN_DEBT]
    out['matured_listed'] = {'positions_debt_ge_1': len(Lc), 'positions_debt_ge_100usdc': len(Ls), 'sum_sizable_usdc': sum(c['debt_usdc'] for c in Ls),
                             'max_debt_usdc': max((c['debt_usdc'] for c in Lc), default=None), 'markets': [m for m in per_market if m['group'] == 'L']}
    # ---- upcoming coverage
    Um = [m for m in markets if m['group'] == 'U']
    mats = sorted({m['maturity'] for m in Um})
    by_mat = []
    for t in mats[:4]:
        ks = {m['k'] for m in Um if m['maturity'] == t}
        sz = [c for c in census if c['k'] in ks and c['debt_raw'] >= MIN_DEBT]
        by_mat.append({'maturity_utc': iso(t, s=True), 'days_after_T_SAMPLE': round((t - T_SAMPLE) / 86400, 2), 'markets': len(ks),
                       'markets_census_complete_for_sizable': all(m['status'] in ('COMPLETE', 'SIZABLE_COMPLETE_DUST_TAIL_TRUNCATED') for m in per_market if m['k'] in ks),
                       'sizable_positions': len(sz), 'sizable_debt_usdc': sum(c['debt_usdc'] for c in sz), 'distinct_borrowers': len({str(c['user']).lower() for c in sz}),
                       'positions_debt_ge_1': sum(1 for c in census if c['k'] in ks)})
    win = [c for c in census if c['group'] == 'U' and c['maturity'] <= T_SAMPLE + WINDOW_S and c['debt_raw'] >= MIN_DEBT]
    w_b = len({str(c['user']).lower() for c in win}); w_m = len({c['maturity'] for c in win})
    gate_met = len(win) >= GATE['sizable_positions'] and w_b >= GATE['distinct_borrowers'] and w_m >= GATE['distinct_maturities']
    page_boundary_inside = bool((d or {}).get('cursor')) and bool(page_maturities) and max(page_maturities) <= T_SAMPLE + WINDOW_S
    out['upcoming'] = {'distinct_maturities_in_sample': len(mats), 'next_four_maturities': by_mat,
                       'window_30d': {'end_utc': iso(T_SAMPLE + WINDOW_S, s=True), 'sizable_positions': len(win), 'distinct_borrowers': w_b, 'distinct_maturities': w_m,
                                      'sizable_debt_usdc': sum(c['debt_usdc'] for c in win), 'gate': GATE, 'gate_met_by_current_census': gate_met,
                                      'page_boundary_inside_window': page_boundary_inside},
                       'caveat': 'current stored debt only; it may be repaid or netted before maturity; nothing is scheduled or assumed unpaid'}
    # ---- blocks
    def sp(lbl):
        j = J(lab.get(lbl)); return ((j or {}).get('data') or {}).get('last_indexed_block') if j else None
    R = lambda name: (J(lab.get(name)) or {}).get('result')
    blk = R('R2_block') or {}
    B = hx(blk.get('number')); Bts = hx(blk.get('timestamp')); brecv = (lab.get('R2_block') or {}).get('recv_ms')
    lib_pre, lib_post = sp('A1_state_pre'), sp('A6_state_post')
    out['blocks'] = {'api_last_indexed_block_pre': lib_pre, 'api_last_indexed_block_post': lib_post, 'state_pre_recv_utc': iso((lab.get('A1_state_pre') or {}).get('recv_ms')),
                     'state_post_recv_utc': iso((lab.get('A6_state_post') or {}).get('recv_ms')), 'chain_id': R('R1_chain_id'), 'B': B,
                     'B_timestamp_utc': iso(Bts, s=True) if Bts else None, 'B_read_recv_utc': iso(brecv), 'B_base_fee_wei': hx(blk.get('baseFeePerGas')),
                     'receipt_minus_B_timestamp_s': round(brecv / 1000 - Bts, 3) if (brecv and Bts) else None,
                     'B_minus_indexed_post': (B - int(lib_post)) if (B is not None and str(lib_post).isdigit()) else None,
                     'B_minus_indexed_pre': (B - int(lib_pre)) if (B is not None and str(lib_pre).isdigit()) else None,
                     'qualification': 'API census reflects the indexer between the pre and post indexed blocks; on-chain spot checks are at B (later); differences can be real activity between blocks'}
    # ---- spot checks
    mk = {m['k']: m for m in markets}; prices = {}
    spots = []
    for rec in E.get('spot') or []:
        s = rec['rank']; M = mk.get(rec['k'])
        if M is None: continue
        api_c = next((c for c in census if c['k'] == M['k'] and str(c['user']).lower() == str(rec['user']).lower()), None)
        od = words(R('R3_s%d_debt' % s)); od = od[0] if od else None
        oc = []
        for i in range(len(M['collaterals'])):
            w_ = words(R('R3_s%d_col%d' % (s, i))); oc.append(w_[0] if w_ else None)
        for i, c in enumerate(M['collaterals']):
            pw = words(R('R3_s%d_price%d' % (s, i)))
            if pw: prices[c['oracle']] = pw[0]
        api_by_idx = [None] * len(M['collaterals'])
        for c in (api_c or {}).get('collaterals') or []:
            if c['index'] is not None: api_by_idx[c['index']] = c['amount_raw']
        api_by_idx = [a if a is not None else 0 for a in api_by_idx]
        code = R('R3_s%d_code' % s); mv = None
        if isinstance(code, str) and len(code) > 2:
            try:
                dm = decode_market(bytes.fromhex(code[2:]))
                ck = {'canonical_reencoding': dm['canonical_reencoding_matches'], 'midnight': dm['midnight'].lower() == MIDNIGHT, 'chain_id': dm['chain_id'] == 8453,
                      'id_recomputed_equals': market_id(dm).lower() == M['market_id'].lower(), 'loan_token': dm['loan_token'].lower() == USDC,
                      'maturity': dm['maturity'] == M['maturity'], 'rcf_threshold': dm['rcf_threshold'] == M['rcf_threshold'],
                      'enter_gate': dm['enter_gate'].lower() == M['enter_gate'], 'liquidator_gate_zero': dm['liquidator_gate'].lower() == ZERO,
                      'collaterals': [(c['token'].lower(), c['lltv'], c['liquidation_cursor'], c['oracle'].lower()) for c in dm['collaterals']]
                      == [(c['token'], c['lltv'], c['cursor'], c['oracle']) for c in M['collaterals']]}
                mv = {'checks': ck, 'all_ok': all(ck.values())}
            except Exception as e:  # noqa: BLE001
                mv = {'error': 'decode failed: %s' % e, 'all_ok': False}
        spots.append({'rank': s, 'group': M['group'], 'market_id': M['market_id'], 'maturity_utc': iso(M['maturity'], s=True), 'user': rec['user'],
                      'api_debt_raw': (api_c or {}).get('debt_raw'), 'onchain_debt_raw_at_B': od, 'debt_equal': od == (api_c or {}).get('debt_raw'),
                      'api_collateral_by_index': api_by_idx, 'onchain_collateral_by_index_at_B': oc, 'collateral_equal': oc == api_by_idx,
                      'active_indexes_onchain': [i for i, a in enumerate(oc) if a], 'market_code': mv if mv else ('read earlier in this run' if any(x['market_id'] == M['market_id'] for x in spots) else None)})
    for x in spots:
        M = next(m for m in markets if m['market_id'] == x['market_id'])
        if x['onchain_debt_raw_at_B'] is None: continue
        vals = []; maxdebt = 0; nobad = 0; unknown = False
        for i, c in enumerate(M['collaterals']):
            a = x['onchain_collateral_by_index_at_B'][i] or 0
            if not a: continue
            p = prices.get(c['oracle'])
            if p is None: unknown = True; continue
            v = a * p // OSCALE; vals.append(v); maxdebt += v * c['lltv'] // WAD; nobad += a * p * WAD // OSCALE // max_lif(c['lltv'], c['cursor'])
        tot = sum(vals); dbt = x['onchain_debt_raw_at_B']
        x['at_oracle_prices'] = None if unknown else {'collateral_value_usdc': tot / 1e6, 'ltv': (dbt / tot) if tot else None, 'max_debt_usdc': maxdebt / 1e6,
                                                     'health_liquidatable_pre_maturity': dbt > maxdebt, 'bad_debt_if_liquidated_usdc': max(0, dbt - nobad) / 1e6}
    out['spot_checks'] = {'candidates_debt_ge_100usdc': E.get('spot_candidates'), 'checked': len(spots), 'positions': spots,
                          'oracle_prices_raw_1e36_at_B': {k: v for k, v in prices.items()},
                          'usd_per_weth_at_B': (prices.get(LCOL[0]['oracle']) or 0) / 1e24 or None}
    # ---- pools and quotes
    Q = E.get('quote_target'); pools = {}
    for fee in TIERS:
        w_ = words(R('R4_pool_%d' % fee))
        if w_ is None: pools[str(fee)] = {'read': False}; continue
        a = addr_of(w_[0]); pools[str(fee)] = {'read': True, 'pool': a, 'exists': a != ZERO, 'create2_recomputed': pool_address(fee), 'create2_match': (a == pool_address(fee)) if a != ZERO else None}
    quotes = []
    qm = mk.get(Q['k']) if Q else None
    wprice = int(Q['price']) if Q else None
    for q, x in enumerate(E.get('quote_plan') or []):
        w_ = words(R('R5_quote_%d' % q))
        ent = {'tag': x['tag'], 'fee': x['fee'], 'amount_in_weth_raw': int(x['amount']), 'amount_in_weth': int(x['amount']) / 1e18, 'block': B,
               'quantity_source': 'Q on-chain WETH collateral at B' if x['tag'] == 'full' else 'WETH seized by repaying min(Q on-chain debt, %s USDC) at maxLif, rounded down as in source' % (int(x['tag'].split('_')[1]) // 10 ** 6)}
        if w_ is None or len(w_) < 4: ent['read'] = False; quotes.append(ent); continue
        out_, sqrt_after, ticks, gas_est = w_[0], w_[1], w_[2], w_[3]
        px = (out_ / 1e6) / (int(x['amount']) / 1e18) if int(x['amount']) else None
        ent.update({'read': True, 'amount_out_usdc_raw': out_, 'amount_out_usdc': out_ / 1e6, 'exec_usdc_per_weth': px, 'oracle_usdc_per_weth': wprice / 1e24 if wprice else None,
                    'exit_haircut_vs_oracle': (1 - px / (wprice / 1e24)) if (px and wprice) else None, 'sqrt_price_x96_after': sqrt_after,
                    'near_min_sqrt_ratio': sqrt_after <= MIN_SQRT_RATIO * 2, 'initialized_ticks_crossed': ticks, 'quoter_gas_estimate_swap_only': gas_est})
        if x['tag'] != 'full':
            r_ = int(x['repaid']); ml = int(x['max_lif'])
            ent['indicative_net_usdc_ledger'] = {'repaid_usdc': r_ / 1e6, 'seized_weth': int(x['amount']) / 1e18, 'quoted_exit_proceeds_usdc': out_ / 1e6,
                                                 'proceeds_minus_repaid_usdc_before_all_costs': (out_ - r_) / 1e6, 'lif_used': ml / WAD,
                                                 'caveat': 'INDICATIVE ONLY: quote is not a fill; maxLif applies only >= 60 min after maturity; current pool state, one pool, no competition; '
                                                           'L2 execution + L1 data + operator fees, failed attempts and latency are NOT subtracted; not profit, not executable'}
        quotes.append(ent)
    out['quote_source'] = {'status': E.get('quote_status'), 'addresses': {'factory': FACTORY, 'quoterV2': QUOTER, 'source': 'developers.uniswap.org v3 Base deployments page (read 2026-11-15)'},
                           'quote_target': ({'rank': Q['rank'], 'market_id': qm['market_id'], 'group': qm['group'], 'maturity_utc': iso(qm['maturity'], s=True),
                                             'weth_collateral_raw': int(Q['amount']), 'weth_collateral': int(Q['amount']) / 1e18, 'onchain_debt_usdc': int(Q['debt']) / 1e6,
                                             'weth_value_usdc_at_oracle': int(Q['value_usdc_raw']) / 1e6} if Q and qm else None),
                           'pools': pools, 'quotes': quotes,
                           'note': 'one-way WETH->USDC eth_call quotes at block B; no transaction, signature or wallet; a quote is not a fill; Quoter gasEstimate is swap-only, not whole-operation gas'}
    # ---- receipt of the saved partial liquidation
    rc = R('R6_receipt'); rb = R('R6_receipt_block'); rec_out = None
    if 'R6_receipt' in lab:
        if J(lab['R6_receipt']) is None: rec_out = {'read': True, 'read_error': True, 'found': None}
        elif not isinstance(rc, dict): rec_out = {'read': True, 'found': False}
        else:
            logs = rc.get('logs') or []
            liq = [lg for lg in logs if str(lg.get('address', '')).lower() == MIDNIGHT and (lg.get('topics') or [''])[0].lower() == LIQ_TOPIC0]
            dec = None
            if len(liq) == 1:
                tp = liq[0]['topics']; dw = words(liq[0].get('data'))
                if dw and len(dw) == 9 and len(tp) == 4:
                    dec = {'market_id': tp[1].lower(), 'collateral': addr_of(int(tp[2], 16)), 'borrower': addr_of(int(tp[3], 16)), 'caller': addr_of(dw[0]),
                           'seized_assets': dw[1], 'repaid_units': dw[2], 'post_maturity_mode': bool(dw[3]), 'receiver': addr_of(dw[4]), 'payer': addr_of(dw[5]),
                           'bad_debt': dw[6], 'latest_loss_factor': dw[7], 'latest_continuous_fee_credit': dw[8]}
            bts = hx((rb or {}).get('timestamp'))
            cmp_ = {k: (dec or {}).get(k) == v for k, v in EXPECTED_EVENT.items() if k not in ('created_at', 'maturity', 'source')} if dec else None
            fee = {k: hx(rc.get(k)) for k in ('gasUsed', 'effectiveGasPrice', 'l1Fee', 'l1GasUsed', 'l1GasPrice', 'l1BaseFeeScalar', 'l1BlobBaseFee',
                                               'l1BlobBaseFeeScalar', 'operatorFeeScalar', 'operatorFeeConstant', 'cumulativeGasUsed') if rc.get(k) is not None}
            l2 = fee['gasUsed'] * fee['effectiveGasPrice'] if ('gasUsed' in fee and 'effectiveGasPrice' in fee) else None
            op_zero = fee.get('operatorFeeScalar', 0) == 0 and fee.get('operatorFeeConstant', 0) == 0
            emit = {}
            for lg in logs:
                key = str(lg.get('address', '')).lower() + ' ' + str((lg.get('topics') or ['none'])[0])[:10]
                emit[key] = emit.get(key, 0) + 1
            rec_out = {'read': True, 'found': True, 'status': rc.get('status'), 'block': hx(rc.get('blockNumber')), 'block_timestamp_utc': iso(bts, s=True) if bts else None,
                       'block_ts_equals_api_created_at': (bts == EXPECTED_EVENT['created_at']) if bts else None,
                       'seconds_after_maturity': (bts - EXPECTED_EVENT['maturity']) if bts else None, 'from': rc.get('from'), 'to': rc.get('to'),
                       'to_is_midnight': str(rc.get('to', '')).lower() == MIDNIGHT, 'logs': len(logs), 'log_emitters_topic0_prefix': emit,
                       'liquidate_logs_from_midnight': len(liq), 'decoded_liquidate': dec, 'field_match_vs_api': cmp_,
                       'all_fields_match': bool(cmp_) and all(cmp_.values()), 'fee_fields_wei': fee, 'l2_execution_fee_wei': l2,
                       'l1_data_fee_wei': fee.get('l1Fee'), 'operator_fee_params_zero': op_zero if ('operatorFeeScalar' in fee or 'operatorFeeConstant' in fee) else None,
                       'total_fee_wei_if_operator_zero': (l2 + fee.get('l1Fee', 0)) if (l2 is not None and op_zero) else None,
                       'note': 'a third-party transaction; its gas covers whatever its caller did (possibly a callback or swap) and is not our liquidation gas'}
    out['receipt'] = rec_out
    # ---- GasPriceOracle bounds
    ub = words(R('R7_l1_fee_upper_bound')); opf = words(R('R7_operator_fee'))
    weth_px = wprice or prices.get(LCOL[0]['oracle'])
    usd = lambda wei: (wei * weth_px / 1e24 / 1e18) if (wei is not None and weth_px) else None
    out['gas_price_oracle'] = {'l1_fee_upper_bound_wei_for_1000_byte_unsigned_tx': ub[0] if ub else None, 'l1_fee_upper_bound_usd': usd(ub[0]) if ub else None,
                               'operator_fee_wei': opf[0] if opf else None, 'operator_fee_gas_input': hx(E.get('op_gas')), 'operator_fee_usd': usd(opf[0]) if opf else None,
                               'usd_conversion_price_usdc_per_weth': weth_px / 1e24 if weth_px else None, 'base_fee_floor_wei_doc': 5000000, 'B_base_fee_wei': out['blocks']['B_base_fee_wei'],
                               'note': 'read-only bounds that can qualify assumptions; actual liquidation gas is unmeasured; the 1,000-byte size is an assumption'}
    # ---- labels
    stopped = E.get('stopped'); skips = E.get('skips') or []
    sizable_complete = all(s in ('COMPLETE', 'SIZABLE_COMPLETE_DUST_TAIL_TRUNCATED') for s in statuses) and len(statuses) == len(markets)
    labels = {}
    labels['RUN'] = ('COMPLETE (no stop)' if not stopped else 'INCOMPLETE (stopped: %s)' % stopped) + ('; budget skips: ' + ', '.join(skips) if skips else '')
    labels['INTEGRITY'] = 'PASS' if out['integrity']['matches_freeze'] else 'FAIL (in-page hashes differ from probe-002.frozen)'
    labels['SAMPLE'] = 'DEVELOPMENT: %d listed matured + %d upcoming selected of %d page items; never untouched confirmation' % (len(LISTED), len(sel), len(items))
    if statuses and all(x == 'COMPLETE' for x in statuses): labels['CENSUS'] = 'COMPLETE'
    elif sizable_complete: labels['CENSUS'] = 'SIZABLE-COMPLETE (dust tail truncated in %d markets)' % statuses.count('SIZABLE_COMPLETE_DUST_TAIL_TRUNCATED')
    else: labels['CENSUS'] = 'INCOMPLETE (%s)' % ', '.join('%s:%s' % (m['k'], m['status']) for m in per_market if m['status'] not in ('COMPLETE', 'SIZABLE_COMPLETE_DUST_TAIL_TRUNCATED'))
    ml_ = out['matured_listed']
    l_ok = all(m['status'] in ('COMPLETE', 'SIZABLE_COMPLETE_DUST_TAIL_TRUNCATED') for m in per_market if m['group'] == 'L')
    u_ok = all(m['status'] in ('COMPLETE', 'SIZABLE_COMPLETE_DUST_TAIL_TRUNCATED') for m in per_market if m['group'] == 'U') and d is not None
    labels['MATURED_LISTED_PRESENCE'] = ('INCOMPLETE (listed census not complete) ' if not l_ok else '') + (('SIZABLE CURRENT EVENTS PRESENT (%d positions >= 100 USDC, %.2f USDC)' % (ml_['positions_debt_ge_100usdc'], ml_['sum_sizable_usdc']))
                                         if ml_['positions_debt_ge_100usdc'] else
                                         ('NO SIZABLE CURRENT EVENTS (listed matured sample; %d positions with debt >= 1 unit; not global unprofitability)' % ml_['positions_debt_ge_1']))
    w = out['upcoming']['window_30d']
    labels['UPCOMING_30D'] = ('INCOMPLETE (stop or upcoming census not complete) ' if (stopped or not u_ok) else '') + (('CURRENT CENSUS MEETS SIZE GATE (%d sizable positions, %d borrowers, %d maturities within 30 d; current debt only, not assumed unpaid)'
                               % (w['sizable_positions'], w['distinct_borrowers'], w['distinct_maturities'])) if gate_met else
                              ('BELOW SIZE GATE: NO SIZABLE CURRENT EVENTS / INCOMPLETE for this sample (%d sizable positions, %d borrowers, %d maturities within 30 d; gate 20/20/3)'
                               % (w['sizable_positions'], w['distinct_borrowers'], w['distinct_maturities'])))
    labels['COVERAGE_30D'] = '30-DAY COVERAGE INCOMPLETE (discovery page boundary inside the window)' if page_boundary_inside else 'page covers the window or no further markets'
    labels['NEXT_FOUR_MATURITIES'] = [x['maturity_utc'] for x in by_mat] if len(by_mat) == 4 else ('FEWER THAN FOUR on the single page: %s' % [x['maturity_utc'] for x in by_mat])
    if spots:
        eq = [x['debt_equal'] and x['collateral_equal'] for x in spots]
        labels['SPOT_CHECKS'] = '%d positions at block %s: %d equal to API, %d differ (API indexed %s..%s; qualify as different blocks)' % (len(spots), B, sum(eq), len(eq) - sum(eq), lib_pre, lib_post)
        labels['MARKET_CODE'] = 'PASS' if all((x['market_code'] or {}).get('all_ok', True) if isinstance(x['market_code'], dict) else True for x in spots) else 'MISMATCH'
    else:
        labels['SPOT_CHECKS'] = 'NONE (no census position with debt >= 100 USDC)'
    if Q and any(q.get('read') for q in quotes):
        labels['QUOTE_SOURCE'] = 'QUOTE SOURCE VERIFIED (INDICATIVE): official addresses, pool tier exists (CREATE2 recomputed), eth_call at block %s; a quote is not a fill' % B
    else:
        labels['QUOTE_SOURCE'] = 'NOT RUN (%s); executable economics stays UNKNOWN' % (E.get('quote_status') or 'not reached')
    labels['RECEIPT'] = ('NOT READ' if not rec_out else 'READ ERROR' if rec_out.get('read_error') else 'TX NOT FOUND' if not rec_out.get('found') else
                         'ON-CHAIN LOG MATCHES API PAYLOAD' if rec_out.get('all_fields_match') and rec_out.get('block_ts_equals_api_created_at') else 'MISMATCH OR PARTIAL (see receipt)')
    labels['EXECUTABLE_ECONOMICS'] = 'UNKNOWN (indicative quote only; no fill, no liquidation simulation, actual gas unmeasured, competition and survival unknown)'
    labels['ACCESS'] = {'api_anonymous': 'ACCESSIBLE' if run['api_reads'] and all(r['status'] == 200 for r in rows if r['kind'] == 'api') else 'ACCESS GATE OR STOP',
                        'base_rpc': 'ACCESSIBLE' if run['rpc_reads'] and all(r['status'] == 200 for r in rows if r['kind'] == 'rpc') else ('NOT REACHED' if not run['rpc_reads'] else 'ACCESS GATE OR STOP'),
                        'liquidator_gate_in_sample': 'ZERO in all census markets (contract-level ungated)',
                        'us_trading_eligibility': 'UNVERIFIED (API access and an ungated contract are not eligibility; no legal conclusion)'}
    labels['REMAINING_BLOCKERS'] = ['auction survival and clearing speed after maturity', 'competition', 'real exit fills and impact at event time',
                                    'actual liquidation gas (L2 execution + L1 data + operator), failed attempts and latency',
                                    'deployed-versus-source equivalence (Midnight, QuoterV2, GasPriceOracle)', 'U.S. trading eligibility']
    out['labels'] = labels
    return out


def main():
    study = sys.argv[1]; rawp = os.path.join(study, 'raw', 'probe-002-raw.json.gz')
    frozen = {}
    for line in open(os.path.join(study, 'probe-002.frozen'), encoding='utf-8'):
        if line.startswith('worker_function_sha256'): frozen['worker'] = line.split(':', 1)[1].strip()
        if line.startswith('launcher_function_sha256'): frozen['launcher'] = line.split(':', 1)[1].strip()
    if len(sys.argv) > 2:
        gz = unpack(sys.argv[2:])
        if os.path.exists(rawp) and open(rawp, 'rb').read() != gz: raise SystemExit('refusing to overwrite a different raw file')
        os.makedirs(os.path.dirname(rawp), exist_ok=True)
        if not os.path.exists(rawp): open(rawp, 'wb').write(gz)
    gzb = open(rawp, 'rb').read(); raw = gzip.decompress(gzb); E = json.loads(raw)
    out = evaluate(E, frozen); out['raw_file_sha256'] = hashlib.sha256(gzb).hexdigest(); out['raw_json_sha256'] = hashlib.sha256(raw).hexdigest()
    open(os.path.join(study, 'probe-002-summary.json'), 'w').write(json.dumps(out, indent=1, sort_keys=True, default=str) + '\n')
    print(json.dumps({'labels': out['labels'], 'run': {k: out['run'][k] for k in ('reads', 'api_reads', 'rpc_reads', 'bytes_received', 'wall_s', 'min_start_gap_ms', 'stopped', 'bounds_ok')}},
                     indent=1, default=str))


if __name__ == '__main__':
    main()
