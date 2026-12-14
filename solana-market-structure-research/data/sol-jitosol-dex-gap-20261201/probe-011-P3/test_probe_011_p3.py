"""Offline test of probe 011-P3 against a fake JSON-RPC server on 127.0.0.1. No outside request is sent.

Accounts are built field by field from the published layouts. Every byte that could hold a price, tick, liquidity, reserve or
volume is listed in FORBIDDEN, and the server fails the test if a requested slice touches one.

Usage: python3 -B -I test_probe_011_p3.py
"""
import base64
import contextlib
import hashlib
import http.server
import importlib.util
import io
import json
import os
import struct
import tempfile
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location('p3', os.path.join(HERE, 'probe_jitosol_fees_011_p3.py'))
p3 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(p3)

checks = 0


def check(cond, what):
    global checks
    checks += 1
    assert cond, what


def unb58(s):
    n = 0
    for c in s:
        n = n * 58 + p3.B58.index(c)
    raw = n.to_bytes((n.bit_length() + 7) // 8, 'big')
    return b'\0' * (len(s) - len(s.lstrip('1'))) + raw


J, W = unb58(p3.JITOSOL), unb58(p3.WSOL)
CONFIG = p3.b58(bytes(range(1, 33)))
POISON = 0xEE
FORBIDDEN = {  # byte ranges [start, end) the probe must never request
    p3.ORCA: [(49, 101), (133, 181), (213, 653)],      # liquidity, sqrt_price, tick, fees owed; vault, fee growth; the rest
    p3.RAYDIUM: [(137, 1096), (1110, 1544)],           # vaults, liquidity, sqrt_price, tick, ...; tick reference, volatility
    p3.DAMM1: [(362, 1387)],                           # pool type, locked LP, bootstrapping, curve and depeg
    p3.DLMM: [(40, 80), (152, 904)],                   # variable parameters and active_id; reserves, protocol fees, ...
}


def build(size, name, fields):
    b = bytearray([POISON]) * size
    b[:8] = p3.disc(name)
    for off, raw in fields:
        b[off:off + len(raw)] = raw
    return bytes(b)


def orca(rate=100, spacing=1, tier=1, a=J, b=W):
    return p3.ORCA, build(653, 'Whirlpool', [(41, struct.pack('<HHH', spacing, tier, rate)), (101, a), (181, b)])


def raydium(control=0, a=J, b=W):
    return p3.RAYDIUM, build(1544, 'PoolState', [(9, unb58(CONFIG)), (73, a), (105, b), (1096, struct.pack('<HHHII', 0, 0, 0, control, 0))])


def config(rate=100):
    return p3.RAYDIUM, build(117, 'AmmConfig', [(43, struct.pack('<II', 120000, rate))])


def damm1(num=100, den=1000000, a=W, b=J):
    return p3.DAMM1, build(1387, 'Pool', [(40, a), (72, b), (330, struct.pack('<QQ', num, den))])


def dlmm(factor=10000, step=1, power=0, control=0, max_vol=0, a=J, b=W):
    return p3.DLMM, build(904, 'LbPair', [(8, struct.pack('<H', factor)), (16, struct.pack('<II', control, max_vol)), (34, bytes([power])),
                                          (80, struct.pack('<H', step)), (88, a), (120, b)])


class Handler(http.server.BaseHTTPRequestHandler):
    world, seen, fail_at, mode = {}, [], None, None

    def log_message(self, *a):
        pass

    def do_POST(self):
        req = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
        target, opt = req['params']
        self.seen.append((req['method'], target, opt, self.headers.get('User-Agent'), self.headers.get('Cookie')))
        o, n = opt['dataSlice']['offset'], opt['dataSlice']['length']

        def acc(k):
            if k not in self.world:
                return None
            owner, data = self.world[k]
            return {'owner': owner, 'space': len(data), 'lamports': 987654321, 'data': [base64.b64encode(data[o:o + n]).decode(), 'base64'],
                    'executable': False, 'rentEpoch': 0}

        value = [acc(k) for k in target] if isinstance(target, list) else acc(target)
        obj = {'jsonrpc': '2.0', 'id': 1, 'result': {'context': {'slot': 4242}, 'value': value}}
        status = 200
        if self.fail_at == len(self.seen):
            if self.mode == 'rpc_error':
                obj = {'jsonrpc': '2.0', 'id': 1, 'error': {'code': -32005, 'message': 'x'}}
            elif self.mode == 'redirect':
                self.send_response(302)
                self.send_header('Location', 'http://127.0.0.1:%d/elsewhere' % self.server.server_port)
                self.end_headers()
                return
            else:
                status = self.mode
        body = b'<html>' if self.fail_at == len(self.seen) and self.mode == 200 else json.dumps(obj).encode()
        self.send_response(status)
        self.end_headers()
        self.wfile.write(body)


srv = http.server.HTTPServer(('127.0.0.1', 0), Handler)
threading.Thread(target=srv.serve_forever, daemon=True).start()
p3.RPC = 'http://127.0.0.1:%d/' % srv.server_port
p3.SPACING_S = 0.0
tmp = tempfile.mkdtemp(prefix='probe-011-p3-test-')
runs = 0


def run(world, fail_at=None, mode=None):
    global runs
    runs += 1
    out = os.path.join(tmp, 'out-%d.json' % runs)
    Handler.world, Handler.fail_at, Handler.mode = world, fail_at, mode
    Handler.seen.clear()
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = p3.main(['x', out])
    raw = open(out, 'rb').read()
    r = json.loads(raw)
    check('record sha256 ' + hashlib.sha256(raw).hexdigest() in buf.getvalue(), 'printed sha256')
    check(rc == (3 if r['decision'] == 'INCOMPLETE' else 0), 'exit code')
    check('987654321' not in raw.decode(), 'lamports kept')
    check(len(Handler.seen) == len(r['requests']) <= p3.MAX_REQUESTS, 'request count')
    for method, target, opt, ua, cookie in Handler.seen:
        check(ua == p3.UA and cookie is None, 'headers')
        o = opt['dataSlice']['offset']
        e = o + opt['dataSlice']['length']
        if method == 'getAccountInfo' and target in world and target != CONFIG:
            check(all(e <= s or o >= t for s, t in FORBIDDEN.get(world[target][0], [])), 'forbidden bytes requested %s %s' % (target, opt))
    for q in r['requests']:
        for a in q.get('accounts', []):
            if q['tag'] != 'owners' and '_config' not in q['tag']:
                check(len(base64.b64decode(a['slice_base64'])) == q['params'][1]['dataSlice']['length'], 'slice length')
    if r['decision'] == 'INCOMPLETE':
        check(r['selected_pools'] is None and r['selected_fees_pct'] is None and r['problems'], 'INCOMPLETE selects nothing')
    return r


# candidates from the real, pinned P2 record
cands = p3.candidates()
O, M, R = [c['address'] for c in cands]
check([c['dex'] for c in cands] == ['orca', 'meteora', 'raydium-clmm'], 'candidate order')
check([c['fee_pct_from_name'] for c in cands] == [None, None, 0.01], 'name fees')
check(all(c['reserve_in_usd_now'] >= 1e6 and c['pool_created_at'] < '2026-06-01' for c in cands), 'P2 floors hold')

base = {O: orca(), M: damm1(), R: raydium(), CONFIG: config()}
r = run(base)
check(r['decision'] == 'SELECTED' and r['selected_pools'] == [O, M, R] and r['selected_fees_pct'] == [0.01, 0.01, 0.01], 'all eligible')
check([q['tag'] for q in r['requests']] == ['owners', 'pool1_slice1', 'pool1_slice2', 'pool1_slice3', 'pool2_slice1',
                                            'pool3_slice1', 'pool3_slice2', 'pool3_config'], 'request plan')

r = run({**base, O: orca(rate=500)})
check(r['selected_fees_pct'] == [0.05, 0.01, 0.01], 'exactly 0.05% is eligible')
r = run({**base, O: orca(rate=501)})
check(r['selected_pools'] == [M, R] and r['pools'][0]['ineligible_because'] == ['fee above 0.05%'], 'above 0.05%')
r = run({**base, O: orca(tier=1025)})
check(r['decision'] == 'SELECTED' and r['selected_pools'] == [M, R] and r['pools'][0]['ineligible_because'] == ['adaptive fee'], 'adaptive fee')
r = run({**base, O: orca(rate=3000), M: damm1(num=2500)})
check(r['decision'] == 'DATA_GATE' and r['selected_pools'] == [R], 'one pool is a data gate')
r = run({**base, R: raydium(control=5)})
check(r['decision'] == 'SELECTED' and r['selected_pools'] == [O, M] and r['pools'][2]['ineligible_because'] == ['dynamic fee'], 'raydium dynamic')

# DLMM: base 10000 * 1 * 10 = 1e5 / 1e9 = 0.01%; maximum variable 2e6 * (1e5)^2 / 1e11 = 2e5 / 1e9 = 0.02%
r = run({**base, M: dlmm()})
check(r['selected_fees_pct'] == [0.01, 0.01, 0.01], 'dlmm base fee')
r = run({**base, M: dlmm(control=2_000_000, max_vol=100_000)})
check(r['selected_fees_pct'] == [0.01, 0.03, 0.01], 'dlmm maximum fee')
r = run({**base, M: dlmm(control=2_000_001, max_vol=100_000)})
check(r['pools'][1]['fee_fields']['max_variable_fee_1e9'] == 200_001, 'dlmm variable fee rounds up')
r = run({**base, M: dlmm(control=40_000, max_vol=350_000, step=10, power=2)})
check(r['pools'][1]['fee_pct'] == 10.0 and r['selected_pools'] == [O, R], 'dlmm cap')

# anything unreadable selects nothing
for what, w in (('unknown program', {**base, M: ('1' * 32, b'\1' * 500)}), ('missing pool', {O: orca(), R: raydium(), CONFIG: config()}),
                ('wrong mint', {**base, O: orca(b=J)}), ('wrong account type', {**base, M: (p3.DAMM1, b'\7' * 1387)}),
                ('wrong size', {**base, O: (p3.ORCA, orca()[1] + b'\0')}), ('short account', {**base, M: (p3.DAMM1, damm1()[1][:361])}),
                ('zero denominator', {**base, M: damm1(den=0)}), ('missing config', {O: orca(), M: damm1(), R: raydium()}),
                ('name and chain differ', {**base, CONFIG: config(rate=200)})):
    check(run(w)['decision'] == 'INCOMPLETE', what)
for k in range(1, 9):
    for mode in (429, 500, 200, 'rpc_error', 'redirect'):
        r = run(base, k, mode)
        check(r['decision'] == 'INCOMPLETE', 'failure %s at request %d' % (mode, k))
        check(not any(q['tag'] == r['requests'][k - 1]['tag'] for q in r['requests'][k:]), 'retried')

# refusals
with contextlib.redirect_stdout(io.StringIO()):
    check(p3.main(['x', os.path.join(tmp, 'out-1.json')]) == 2, 'existing output')
p3.P2_SHA256 = '0' * 64
try:
    p3.candidates()
    check(False, 'a changed P2 record was accepted')
except SystemExit:
    check(True, '')
print('PROBE_P3_TESTS_OK %d checks, %d runs' % (checks, runs))
