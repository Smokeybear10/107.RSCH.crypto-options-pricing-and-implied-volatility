"""Feasibility probe 011-P3 (follows 011-P2): the trading fee of each JitoSOL/wSOL pool, read from the chain.

P2 took the fee from the pool name, and GeckoTerminal writes none for Orca and Meteora pools. P3 changes only that source. Every
other rule and threshold is P2's, and the candidates come from P2's record (pinned by sha256): the pools that P2 rejected for no
reason other than the fee, plus those it accepted, in GeckoTerminal's order.

It sends at most 12 keyless JSON-RPC reads to the public Solana endpoint, 3 s apart, no retries and no redirects. Each read uses
dataSlice, so the server returns only the named byte range: account type, token mints and fee settings. The bytes that hold a
price, tick, active bin, liquidity, reserve or volume are never requested.

Fee per program (a fraction of the trade):
  Orca Whirlpool   fee_rate / 1e6; an adaptive-fee pool is ineligible (its maximum is not in the pool account)
  Raydium CLMM     trade_fee_rate / 1e6 of the pool's AmmConfig; a dynamic-fee pool is ineligible
  Meteora DAMM v1  trade_fee_numerator / trade_fee_denominator (the protocol fee is a share of it)
  Meteora DLMM     the maximum total fee: base fee plus the variable fee at max_volatility_accumulator, capped at 10%

Selection: the first 3 candidates with a fee of at most 0.05%. Decision:
  SELECTED     at least 2 pools
  DATA_GATE    fewer than 2 pools
  INCOMPLETE   any candidate's fee could not be read, or a fee written in a pool name differs from the chain; nothing is selected

Usage (Python 3.9+, standard library only):
  python3 -B -I probe_jitosol_fees_011_p3.py OUT.json
OUT.json must not exist yet.
"""
import base64
import datetime
import hashlib
import json
import os
import struct
import sys
import time
import urllib.error
import urllib.request
from fractions import Fraction

UA = 'sol-research-probe-011/0.3 (public chain data; no account)'
RPC = 'https://api.mainnet-beta.solana.com'
HERE = os.path.dirname(os.path.abspath(__file__))
P2_RECORD = os.path.join(HERE, '..', 'probe-011-P2', 'probe-011-P2-001.json')
P2_SHA256 = 'cfd6f2aca239274992d5ec05e42663471156737a1c48386cd42846cb9808f996'
JITOSOL = 'J1toso1uCk3RLmjorhTtrVwY9HJ7X8V9yYac6Y7kGCPn'
WSOL = 'So11111111111111111111111111111111111111112'
FEE_REASONS = {'no fee tier in the name', 'fee above 0.05%'}
FEE_MAX = Fraction(5, 10000)
MAX_POOLS = 3
MIN_POOLS = 2
MAX_REQUESTS = 12
SPACING_S = 3.0

ORCA = 'whirLbMiicVdio4qvUfM5KAg6Ct8VwpYzGff3uctyCc'
RAYDIUM = 'CAMMCzo5YL8w4VFF8KVHrK22GGUsp5VTaW7grrKgrWqK'
DAMM1 = 'Eo7WjKq67rjJQSZxS6z3YkapzY3eMj6Xy8X5EQVn5UaB'
DLMM = 'LBUZKhRxPF3XUpBCjp4YzTKgLccjZhTSDM9YuVaPwxo'
# program -> (label, anchor account name, account size or None if it varies, [(offset, length), ...])
PROGRAMS = {
    ORCA: ('orca-whirlpool', 'Whirlpool', 653, [(0, 49), (101, 32), (181, 32)]),
    RAYDIUM: ('raydium-clmm', 'PoolState', 1544, [(0, 137), (1096, 14)]),
    DAMM1: ('meteora-damm-v1', 'Pool', None, [(0, 362)]),
    DLMM: ('meteora-dlmm', 'LbPair', 904, [(0, 40), (80, 72)]),
}
CONFIG_SLICE = (0, 53)
CONFIG_SIZE = 117
B58 = '123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz'


class Unreadable(Exception):
    pass


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def utc():
    return datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def b58(raw):
    n, s = int.from_bytes(raw, 'big'), ''
    while n:
        n, r = divmod(n, 58)
        s = B58[r] + s
    return '1' * (len(raw) - len(raw.lstrip(b'\0'))) + s


def disc(name):
    return hashlib.sha256(('account:' + name).encode()).digest()[:8]


def post(body):
    req = urllib.request.Request(RPC, data=body, headers={'User-Agent': UA, 'Content-Type': 'application/json'})
    try:
        with urllib.request.build_opener(NoRedirect).open(req, timeout=20) as r:
            return r.status, r.read(1_000_000), None
    except urllib.error.HTTPError as e:
        return e.code, b'', None
    except Exception as e:  # network errors: record the class name only
        return None, b'', type(e).__name__


class Reader:
    """Sends the reads, 3 s apart, and keeps one row per request with the returned slices."""

    def __init__(self):
        self.rows = []

    def call(self, tag, method, target, offset, length):
        if len(self.rows) >= MAX_REQUESTS:
            raise Unreadable('request cap reached')
        if self.rows:
            time.sleep(SPACING_S)
        params = [target, {'encoding': 'base64', 'commitment': 'finalized', 'dataSlice': {'offset': offset, 'length': length}}]
        body = json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params}, separators=(',', ':')).encode()
        row = {'tag': tag, 'utc': utc(), 'method': method, 'params': params}
        self.rows.append(row)
        row['status'], raw, row['error'] = post(body)
        row['bytes'] = len(raw)
        if row['status'] != 200:
            raise Unreadable('%s: HTTP %s %s' % (tag, row['status'], row['error'] or ''))
        try:
            obj = json.loads(raw)
        except ValueError:
            raise Unreadable('%s: not JSON' % tag)
        if isinstance(obj, dict) and isinstance(obj.get('error'), dict):
            row['rpc_error_code'] = obj['error'].get('code')
            raise Unreadable('%s: RPC error %s' % (tag, row['rpc_error_code']))
        try:
            row['slot'] = obj['result']['context']['slot']
            value = obj['result']['value']
        except (KeyError, TypeError):
            raise Unreadable('%s: unexpected answer' % tag)
        accounts = value if isinstance(value, list) else [value]
        if len(accounts) != (len(target) if isinstance(target, list) else 1):
            raise Unreadable('%s: wrong number of accounts' % tag)
        out = []
        for a in accounts:
            try:
                owner, space, data = a['owner'], a.get('space'), base64.b64decode(a['data'][0], validate=True)
            except (KeyError, TypeError, IndexError, ValueError, AttributeError):
                raise Unreadable('%s: account missing or malformed' % tag)
            if len(data) != length:
                raise Unreadable('%s: slice has %d bytes, not %d' % (tag, len(data), length))
            out.append((owner, space, data))
        row['accounts'] = [{'owner': o, 'space': s, 'slice_base64': base64.b64encode(d).decode()} for o, s, d in out]
        return out

    def account(self, tag, address, offset, length, owner, size):
        got_owner, space, data = self.call(tag, 'getAccountInfo', address, offset, length)[0]
        if got_owner != owner:
            raise Unreadable('%s: owner changed' % tag)
        if size is not None and space not in (None, size):
            raise Unreadable('%s: account size %s, not %d' % (tag, space, size))
        return data


def check_mints(a, b):
    if {b58(a), b58(b)} != {JITOSOL, WSOL}:
        raise Unreadable('the mints at the expected offsets are not JitoSOL and wSOL')


def check_disc(data, name):
    if data[:8] != disc(name):
        raise Unreadable('not a %s account' % name)


def read_fee(rd, tag, address, owner):
    """(fee as a Fraction, details, reason the pool is ineligible or None)"""
    label, name, size, slices = PROGRAMS[owner]
    parts = []
    for i, (o, n) in enumerate(slices):
        parts.append(rd.account('%s_slice%d' % (tag, i + 1), address, o, n, owner, size))
        if i == 0:
            check_disc(parts[0], name)
    p = parts[0]
    if owner == ORCA:
        check_mints(parts[1], parts[2])
        spacing, tier, rate = struct.unpack_from('<HHH', p, 41)
        d = {'tick_spacing': spacing, 'fee_tier_index': tier, 'fee_rate': rate}
        return Fraction(rate, 10**6), d, 'adaptive fee' if tier != spacing else None
    if owner == RAYDIUM:
        check_mints(p[73:105], p[105:137])
        control, max_vol = struct.unpack_from('<II', parts[1], 6)
        config = b58(p[9:41])
        c = rd.account('%s_config' % tag, config, CONFIG_SLICE[0], CONFIG_SLICE[1], RAYDIUM, CONFIG_SIZE)
        check_disc(c, 'AmmConfig')
        rate = struct.unpack_from('<I', c, 47)[0]
        d = {'amm_config': config, 'trade_fee_rate': rate, 'dynamic_fee_control': control, 'max_volatility_accumulator': max_vol}
        return Fraction(rate, 10**6), d, 'dynamic fee' if control else None
    if owner == DAMM1:
        check_mints(p[40:72], p[72:104])
        num, den = struct.unpack_from('<QQ', p, 330)
        if not 0 < den or num > den:
            raise Unreadable('%s: impossible fee %d/%d' % (tag, num, den))
        return Fraction(num, den), {'trade_fee_numerator': num, 'trade_fee_denominator': den}, None
    q = parts[1]
    check_mints(q[8:40], q[40:72])
    base_factor = struct.unpack_from('<H', p, 8)[0]
    control, max_vol = struct.unpack_from('<II', p, 16)
    power, step = p[34], struct.unpack_from('<H', q, 0)[0]
    base = base_factor * step * 10 * 10**power
    variable = (control * (max_vol * step) ** 2 + 99_999_999_999) // 100_000_000_000 if control else 0
    d = {'base_factor': base_factor, 'bin_step': step, 'base_fee_power_factor': power, 'variable_fee_control': control,
         'max_volatility_accumulator': max_vol, 'base_fee_1e9': base, 'max_variable_fee_1e9': variable}
    return Fraction(min(base + variable, 100_000_000), 10**9), d, None


def candidates():
    raw = open(P2_RECORD, 'rb').read()
    if hashlib.sha256(raw).hexdigest() != P2_SHA256:
        raise SystemExit('refusing: the P2 record is not the pinned one')
    rows = json.loads(raw)['requests'][0]['pools']
    return [p for p in rows if set(p['ineligible_because']) <= FEE_REASONS]


def probe(cands):
    rd, pools, problems = Reader(), [], []
    try:
        heads = rd.call('owners', 'getMultipleAccounts', [p['address'] for p in cands], 0, 8)
    except Unreadable as e:
        heads, problems = [], [str(e)]
    for i, (p, (owner, _, _)) in enumerate(zip(cands, heads)):
        row = {k: p[k] for k in ('address', 'name', 'dex', 'pool_created_at', 'reserve_in_usd_now', 'fee_pct_from_name')}
        row.update(program=owner, program_label=None, fee_pct=None, eligible=False, ineligible_because=[])
        pools.append(row)
        try:
            if owner not in PROGRAMS:
                raise Unreadable('pool%d: unknown program %s' % (i + 1, owner))
            row['program_label'] = PROGRAMS[owner][0]
            fee, row['fee_fields'], why = read_fee(rd, 'pool%d' % (i + 1), p['address'], owner)
        except Unreadable as e:
            problems.append(str(e))
            row['ineligible_because'] = ['fee unreadable']
            continue
        row['fee_pct'] = float(fee * 100)
        if p['fee_pct_from_name'] is not None and row['fee_pct'] != p['fee_pct_from_name']:
            problems.append('pool%d: the fee in the name differs from the chain' % (i + 1))
        row['ineligible_because'] = ([why] if why else []) + (['fee above 0.05%'] if fee > FEE_MAX else [])
        row['eligible'] = not row['ineligible_because']
    sel = [] if problems else [p for p in pools if p['eligible']][:MAX_POOLS]
    decision = 'INCOMPLETE' if problems else 'SELECTED' if len(sel) >= MIN_POOLS else 'DATA_GATE'
    return {'probe': '011-P3', 'follows': '011-P2', 'p2_record_sha256': P2_SHA256, 'ua': UA, 'rpc': RPC,
            'what': 'account type, mint and fee bytes only; no price, tick, liquidity, reserve or volume byte requested',
            'eligibility': 'P2 rules for tokens, creation date and reserve (from the P2 record); fee read from the chain <= 0.05%; '
                           'first 3 in the order GeckoTerminal returned to P2; at least 2 needed',
            'decision': decision, 'problems': problems, 'pools': pools, 'requests': rd.rows,
            'selected_pools': None if problems else [p['address'] for p in sel],
            'selected_fees_pct': None if problems else [p['fee_pct'] for p in sel]}


def main(argv):
    if len(argv) != 2:
        print(__doc__)
        return 2
    if os.path.exists(argv[1]):
        print('refusing: %s exists' % argv[1])
        return 2
    res = probe(candidates())
    txt = json.dumps(res, indent=1, sort_keys=True) + '\n'
    with open(argv[1], 'x') as f:
        f.write(txt)
        f.flush()
        os.fsync(f.fileno())
    for p in res['pools']:
        print('%s  %-16s fee %s%%  %s' % (p['address'], p['program_label'], p['fee_pct'],
                                          'eligible' if p['eligible'] else '; '.join(p['ineligible_because'])))
    for x in res['problems']:
        print('problem: %s' % x)
    print('requests %d, statuses %s' % (len(res['requests']), [r['status'] for r in res['requests']]))
    print('decision %s, selected %s, fees %% %s' % (res['decision'], res['selected_pools'], res['selected_fees_pct']))
    print('record sha256 %s' % hashlib.sha256(txt.encode()).hexdigest())
    return 0 if res['decision'] != 'INCOMPLETE' else 3


if __name__ == '__main__':
    sys.exit(main(sys.argv))
