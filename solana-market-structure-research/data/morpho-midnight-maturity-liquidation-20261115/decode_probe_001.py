#!/usr/bin/env python3
"""Decode, verify and label Morpho Midnight probe 001 (stdlib only). Presence/schema only: no backtest, forecast, PnL or alpha.

usage: python3 -I decode_probe_001.py <study_dir> [<tool-result file with a MORP1 part> ...]
With part files it verifies every part, blob and raw hash and writes raw/probe-001-raw.json.gz (refuses to overwrite a different
file). It then writes probe-001-summary.json into <study_dir>.
"""
import datetime, gzip, hashlib, json, math, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from keccak_abi import decode_market, keccak256, market_id  # noqa: E402

BASE_MIDNIGHT = '0xadedd8ab6de832766fedf0fac4992e5c4d3ea18a'
USDC = '0x833589fcd6edb6e08f4c7c32d4f71b54bda02913'; WETH = '0x4200000000000000000000000000000000000006'; ZERO = '0x' + '0' * 40
T_SAMPLE = 1794733920; WAD = 10 ** 18; OSCALE = 10 ** 36; RAMP_S = 3600
GAS_ASSUMPTION = {'attempts': 10, 'gas_per_attempt': 1_000_000, 'note': 'assumption for a reserve only, not a measured liquidation gas cost'}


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
        if h[0] != 'MORP1' or len(h) != 8: raise SystemExit('not a MORP1 part: ' + f)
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


def iso(ms_or_s, s=False):
    if ms_or_s is None: return None
    v = ms_or_s if s else ms_or_s / 1000
    return datetime.datetime.fromtimestamp(v, datetime.timezone.utc).isoformat().replace('+00:00', 'Z')


def J(r):
    if r is None or r['status'] != 200 or r['err']: return None
    try: j = json.loads(r['text'])
    except Exception: return None
    if r['kind'] == 'rpc' and (not isinstance(j, dict) or 'error' in j or 'result' not in j): return None
    if r['kind'] == 'api' and (not isinstance(j, dict) or 'error' in j or 'data' not in j): return None
    return j


def hx(v): return int(v, 16) if isinstance(v, str) and v.startswith('0x') and len(v) > 2 else None


def max_lif(lltv, cursor): return WAD * WAD // (WAD - cursor * (WAD - lltv) // WAD)


def lif_at(ml, t, maturity): return None if t <= maturity else min(ml, WAD + (ml - WAD) * (t - maturity) // RAMP_S)


def evaluate(E):
    rows = E['rows']; lab = {r['label']: r for r in rows}
    sends = [r['send_ms'] for r in rows]; gaps = [b - a for a, b in zip(sends, sends[1:])]
    st = {}
    for r in rows: st[str(r['status'])] = st.get(str(r['status']), 0) + 1
    wall = (max(r['recv_ms'] for r in rows) - min(sends)) / 1000 if rows else 0
    out = {'protocol': E.get('protocol'), 'hashes': E.get('hashes'), 'stopped': E.get('stopped'),
           'run': {'reads': len(rows), 'bytes_received': sum(r['bytes'] for r in rows), 'wall_s': round(wall, 1), 'first_send_utc': iso(min(sends)) if rows else None,
                   'last_recv_utc': iso(max(r['recv_ms'] for r in rows)) if rows else None, 'http_status_counts': st, 'min_start_gap_ms': min(gaps) if gaps else None,
                   'api_reads': sum(r['kind'] == 'api' for r in rows), 'rpc_reads': sum(r['kind'] == 'rpc' for r in rows), 'errors': [(r['label'], r['status'], r['err']) for r in rows if r['status'] != 200 or r['err']]}}
    out['run']['bounds_ok'] = len(rows) <= 25 and out['run']['bytes_received'] <= 2097152 and wall <= 300 and (not gaps or min(gaps) >= 1000)
    # discovery and selection
    d = J(lab.get('S1_discovery')); items = (d or {}).get('data') or []
    sel = [m for m in items if m and m.get('chain_id') == 8453 and str(m.get('loan_token', '')).lower() == USDC and len(m.get('collaterals') or []) == 1
           and str(m['collaterals'][0].get('token', '')).lower() == WETH and str(m.get('liquidator_gate', '')).lower() == ZERO
           and isinstance(m.get('maturity'), int) and m['maturity'] < T_SAMPLE][:10]
    out['discovery'] = {'ok': d is not None, 'page_items': len(items), 'cursor_non_null': bool((d or {}).get('cursor')), 'selected': len(sel),
                        'browser_selection_matches_rule': [m['market_id'] for m in sel] == [m['market_id'] for m in (E.get('selected') or [])],
                        'items': [{k: m.get(k) for k in ('market_id', 'chain_id', 'loan_token', 'maturity', 'enter_gate', 'liquidator_gate', 'rcf_threshold', 'listed', 'total_units', 'lend_depth', 'borrow_depth')}
                                  | {'maturity_utc': iso(m.get('maturity'), s=True), 'collaterals': m.get('collaterals'), 'selected': m in sel} for m in items]}
    # positions census
    census = []; trunc = []; pos_ok = True
    for k, m in enumerate(sel):
        r = lab.get('S2_positions_%d' % k); j = J(r)
        if j is None: pos_ok = False; continue
        if j.get('cursor'): trunc.append(m['market_id'])
        for p in j.get('data') or []:
            debt = int(p.get('debt') or 0)
            if debt < 1: continue
            col = {str(c.get('token', '')).lower(): int(c.get('amount') or 0) for c in p.get('collaterals') or []}
            census.append({'k': k, 'market_id': m['market_id'], 'maturity': m['maturity'], 'maturity_utc': iso(m['maturity'], s=True), 'user': p.get('user_address'),
                           'type': p.get('type'), 'debt_raw': debt, 'debt_usdc': debt / 1e6, 'weth_raw': col.get(WETH, 0), 'weth': col.get(WETH, 0) / 1e18,
                           'other_collateral_tokens': sorted(t for t in col if t != WETH), 'created_at_utc': iso(p.get('created_at'), s=True),
                           'census_recv_utc': iso(r['recv_ms']), 'seconds_after_maturity_at_receipt': int(r['recv_ms'] / 1000) - m['maturity'],
                           'loss_factor': p.get('loss_factor'), 'last_loss_factor': p.get('last_loss_factor')})
    census.sort(key=lambda c: (-c['debt_raw'], c['k'], str(c['user']).lower()))
    focus = census[0] if census else None
    out['census'] = {'positions_reads_ok': pos_ok, 'matured_positions_with_debt': len(census), 'markets_with_debt': len({c['market_id'] for c in census}),
                     'truncated_markets': trunc, 'focus_matches_browser': (focus or {}).get('user', '').lower() == str((E.get('focus') or {}).get('user', '')).lower() if focus or E.get('focus') else True,
                     'positions': census[:100]}
    fm = None
    if focus: fm = next(m for m in sel if m['market_id'] == focus['market_id'])
    elif sel: fm = sel[0]
    # focus-market API reads
    sj = J(lab.get('S3_state')); state = (sj or {}).get('data') or {}
    out['state'] = {'ok': sj is not None, 'last_indexed_block': state.get('last_indexed_block'), 'total_units_raw_units_not_debt': state.get('total_units')} if fm else None
    ev = {}
    for kind in ('full_liquidation', 'partial_liquidation'):
        tj = J(lab.get('S4_tx_' + kind))
        if tj is None: ev[kind] = None; continue
        data = tj.get('data') or []
        ev[kind] = {'events': len(data), 'cursor_non_null': bool(tj.get('cursor')), 'payload_keys': sorted({k for x in data for k in (x.get('data') or {})}),
                    'item_keys': sorted({k for x in data for k in x}), 'created_at_utc': [iso(x.get('created_at'), s=True) for x in data[:20]], 'examples': data[:3]}
    out['liquidation_events_focus_market'] = ev if fm else None
    # chain reads
    R = lambda name: (J(lab.get(name)) or {}).get('result')
    blk = R('S5_block') or {}
    B = hx(blk.get('number')); Bts = hx(blk.get('timestamp')); brecv = (lab.get('S5_block') or {}).get('recv_ms')
    chain = {'chain_id': R('S5_chain_id'), 'chain_id_ok': R('S5_chain_id') == '0x2105', 'block': B, 'block_timestamp_utc': iso(Bts, s=True) if Bts else None,
             'block_read_recv_utc': iso(brecv), 'receipt_minus_block_timestamp_s': round(brecv / 1000 - Bts, 3) if (brecv and Bts) else None}
    mcode = R('S5_code_midnight')
    chain['midnight_code_bytes'] = (len(mcode) - 2) // 2 if isinstance(mcode, str) else None
    chain['midnight_code_keccak'] = '0x' + keccak256(bytes.fromhex(mcode[2:])).hex() if isinstance(mcode, str) and len(mcode) > 2 else None
    lib = state.get('last_indexed_block')
    chain['indexing_lag_blocks'] = (B - int(lib)) if (B is not None and lib is not None and str(lib).isdigit()) else None
    dec_u, dec_w = hx(R('S5_decimals_usdc')), hx(R('S5_decimals_weth'))
    chain['decimals'] = {'USDC': dec_u, 'WETH': dec_w, 'ok': dec_u == 6 and dec_w == 18}
    price = hx(R('S5_oracle_price')); gas = hx(R('S5_gas_price'))
    chain['oracle_price_raw_1e36'] = price; chain['usd_per_weth_from_oracle'] = price / 1e24 if price else None
    chain['gas_price_wei'] = gas
    mv = None
    if fm:
        code = R('S5_code_market')
        if isinstance(code, str) and len(code) > 2:
            try:
                dm = decode_market(bytes.fromhex(code[2:]))
                api_c = fm['collaterals'][0]
                checks = {'canonical_reencoding': dm['canonical_reencoding_matches'], 'midnight_is_sdk_base': dm['midnight'].lower() == BASE_MIDNIGHT,
                          'chain_id_8453': dm['chain_id'] == 8453, 'id_recomputed_equals_api': market_id(dm).lower() == fm['market_id'].lower(),
                          'loan_token': dm['loan_token'].lower() == str(fm['loan_token']).lower(), 'maturity': dm['maturity'] == fm['maturity'],
                          'rcf_threshold': dm['rcf_threshold'] == int(fm.get('rcf_threshold') or 0), 'enter_gate': dm['enter_gate'].lower() == str(fm['enter_gate']).lower(),
                          'liquidator_gate_zero': dm['liquidator_gate'].lower() == ZERO, 'single_collateral': len(dm['collaterals']) == 1,
                          'collateral_token': dm['collaterals'][0]['token'].lower() == str(api_c['token']).lower(),
                          'lltv': dm['collaterals'][0]['lltv'] == int(api_c['lltv']), 'cursor': dm['collaterals'][0]['liquidation_cursor'] == int(api_c['liquidation_cursor']),
                          'oracle': dm['collaterals'][0]['oracle'].lower() == str(api_c['oracle']).lower()}
                ml = max_lif(dm['collaterals'][0]['lltv'], dm['collaterals'][0]['liquidation_cursor'])
                mv = {'market_id': fm['market_id'], 'decoded': {k: v for k, v in dm.items() if k != 'canonical_reencoding_matches'}, 'checks': checks, 'all_ok': all(checks.values()),
                      'lltv': dm['collaterals'][0]['lltv'] / WAD, 'liquidation_cursor': dm['collaterals'][0]['liquidation_cursor'] / WAD, 'max_lif': ml / WAD}
            except Exception as e:  # noqa: BLE001
                mv = {'market_id': fm['market_id'], 'error': 'decode failed: %s' % e, 'all_ok': False}
        else:
            mv = {'market_id': fm['market_id'], 'error': 'no market code read', 'all_ok': False}
    out['market_verification'] = mv
    fv = None
    if focus:
        od, oc = hx(R('S5_debt_focus')), hx(R('S5_collateral_focus'))
        fv = {'market_id': focus['market_id'], 'user': focus['user'], 'api_debt_raw': focus['debt_raw'], 'onchain_debt_raw_at_block': od,
              'api_weth_raw': focus['weth_raw'], 'onchain_collateral0_raw_at_block': oc, 'block': B, 'api_last_indexed_block': lib,
              'debt_match': od == focus['debt_raw'], 'collateral_match': oc == focus['weth_raw']}
    out['focus_onchain'] = fv
    chain['all_reads_ok'] = all(x is not None for x in (R('S5_chain_id'), B, mcode, dec_u, dec_w, gas)) and (fm is None or (price is not None and mv is not None))
    out['chain'] = chain
    # constraints for hypothetical TOTAL capital, descriptive only
    cons = None
    if census and mv and mv.get('all_ok') and price and gas is not None:
        ml = max_lif(mv['decoded']['collaterals'][0]['lltv'], mv['decoded']['collaterals'][0]['liquidation_cursor'])
        reserve_eth = GAS_ASSUMPTION['attempts'] * GAS_ASSUMPTION['gas_per_attempt'] * gas / 1e18; reserve_usd = reserve_eth * price / 1e24
        rows_c = []
        for c in census:
            if c['market_id'] != mv['market_id']: continue
            t = int(c['census_recv_utc'] and datetime.datetime.fromisoformat(c['census_recv_utc'].replace('Z', '+00:00')).timestamp())
            lf = lif_at(ml, t, c['maturity'])
            col_value_usdc = c['weth_raw'] * price / OSCALE / 1e6
            entry = {'user': c['user'], 'debt_usdc': c['debt_usdc'], 'weth': c['weth'], 'collateral_value_usdc_at_oracle': col_value_usdc,
                     'collateral_over_debt': col_value_usdc / c['debt_usdc'] if c['debt_usdc'] else None, 'lif_at_census_receipt': lf / WAD if lf else None, 'max_lif': ml / WAD}
            for K in (1000, 10000):
                cap = max(0.0, K - reserve_usd); rep = min(c['debt_usdc'], cap)
                if lf:
                    seized_val = rep * lf / WAD; seized_val = min(seized_val, col_value_usdc)
                    entry['K%d' % K] = {'usdc_after_gas_reserve': round(cap, 2), 'max_repay_usdc': round(rep, 6), 'partial': rep < c['debt_usdc'],
                                        'theoretical_gross_bonus_usdc_at_census_lif': round(seized_val - rep, 6),
                                        'theoretical_gross_bonus_usdc_at_max_lif': round(min(rep * ml / WAD, col_value_usdc) - rep, 6)}
            rows_c.append(entry)
        cons = {'gas_reserve_assumption': GAS_ASSUMPTION, 'gas_reserve_eth': reserve_eth, 'gas_reserve_usd': reserve_usd, 'positions': rows_c,
                'caveat': 'theoretical incentive only, not executable profit: collateral exit cost, gas actually used, latency, failed attempts, competition and U.S. eligibility unresolved; partial post-maturity repayment is allowed by source HEAD but the concept page says no partial liquidation and deployed bytecode is not verified'}
    out['capital_constraints'] = cons
    # labels
    miss = []
    if not out['discovery']['ok']: miss.append('discovery')
    if sel and not pos_ok: miss.append('positions')
    if fm and not out['state']['ok']: miss.append('market state / last_indexed_block')
    if fm and not (mv or {}).get('all_ok'): miss.append('on-chain market verification')
    if not chain['chain_id_ok']: miss.append('chain id')
    if not chain['decimals']['ok']: miss.append('token decimals')
    if fm and not price: miss.append('oracle price')
    if focus and not (fv and fv['debt_match'] is not None and fv['onchain_debt_raw_at_block'] is not None): miss.append('on-chain debt')
    if not sel: miss.append('no market in the frozen sample (market fields unverifiable in this sample)')
    out['labels'] = {
        'SCHEMA': 'PASS' if not miss else 'DATA GATE (%s)' % '; '.join(miss),
        'PRESENCE': ('CURRENT EVENTS PRESENT (%d matured positions with debt >= 1 unit in %d markets at census)' % (len(census), out['census']['markets_with_debt'])) if census
        else ('NO CURRENT EVENTS (no matured unpaid debt in the frozen sample at census; not global unprofitability)' if pos_ok and out['discovery']['ok'] else 'NOT DETERMINED'),
        'COMPLETENESS': 'COMPLETE for the frozen sample' if (not E.get('stopped') and not trunc) else 'INCOMPLETE (%s)' % ', '.join(x for x in (E.get('stopped') or '', 'truncated positions in %d markets' % len(trunc) if trunc else '') if x),
        'ACCESS': {'api_anonymous': 'ACCESSIBLE' if out['run']['api_reads'] and all(r['status'] == 200 for r in rows if r['kind'] == 'api') else 'ACCESS GATE',
                   'base_rpc': 'ACCESSIBLE' if out['run']['rpc_reads'] and all(r['status'] == 200 for r in rows if r['kind'] == 'rpc') else ('NOT REACHED' if not out['run']['rpc_reads'] else 'ACCESS GATE'),
                   'liquidator_gate_in_sample': 'ZERO (contract-level ungated)' if sel else 'NO SAMPLE',
                   'us_trading_eligibility': 'UNVERIFIED (API access and an ungated contract are not eligibility; no legal conclusion)'}}
    if focus and fv and fv['onchain_debt_raw_at_block'] is not None and not fv['debt_match']:
        out['labels']['API_ONCHAIN_NOTE'] = 'focus debt differs between API (indexed to %s) and chain at block %s' % (lib, B)
    return out


def main():
    study = sys.argv[1]; rawp = os.path.join(study, 'raw', 'probe-001-raw.json.gz')
    if len(sys.argv) > 2:
        gz = unpack(sys.argv[2:])
        if os.path.exists(rawp) and open(rawp, 'rb').read() != gz: raise SystemExit('refusing to overwrite a different raw file')
        os.makedirs(os.path.dirname(rawp), exist_ok=True)
        if not os.path.exists(rawp): open(rawp, 'wb').write(gz)
    gzb = open(rawp, 'rb').read(); raw = gzip.decompress(gzb); E = json.loads(raw)
    out = evaluate(E); out['raw_file_sha256'] = hashlib.sha256(gzb).hexdigest(); out['raw_json_sha256'] = hashlib.sha256(raw).hexdigest()
    open(os.path.join(study, 'probe-001-summary.json'), 'w').write(json.dumps(out, indent=1, sort_keys=True, default=str) + '\n')
    print(json.dumps({'labels': out['labels'], 'run': out['run'], 'discovery': {k: out['discovery'][k] for k in ('page_items', 'selected', 'cursor_non_null')},
                      'census': {k: out['census'][k] for k in ('matured_positions_with_debt', 'markets_with_debt', 'truncated_markets')}}, indent=1, default=str))


if __name__ == '__main__':
    main()
