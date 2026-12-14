"""Offline test of dry run 011-P4. The frozen test_p011.py supplies the synthetic answers; no request leaves this process.

Usage: python3 -B -I test_dry_run_011_p4.py
"""
import contextlib
import datetime
import hashlib
import importlib.util
import io
import json
import os
import struct
import sys
import tempfile
import urllib.parse

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))


def mod(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


p4 = mod(os.path.join(HERE, 'dry_run_011_p4.py'), 'p4')
tp = mod(os.path.join(p4.FROZEN, 'test_p011.py'), 'tp')
pools = json.load(open(os.path.join(p4.FROZEN, 'protocol-011-v1.1-inputs.json')))['pools']
real_load, checks, n = p4.load, 0, 0
CAPTURE = os.path.join(HERE, '..', 'capture-011-v1.1')


def check(cond, what):
    global checks
    checks += 1
    assert cond, what


def fees_account(rate, prefs=False, **fee):
    """A stake-pool account written field by field in the published order."""
    raw = bytearray(tp.base64.b64decode(json.loads(tp.chain_answer(rate))['result']['value']['data'][0])[:330])
    F = lambda k, num, den=1000: struct.pack('<QQ', *((fee[k][1], fee[k][0]) if k in fee else (den, num)))
    opt = (b'\1' + b'\5' * 32) if prefs else b'\0'
    raw += F('epoch', 40) + (b'\1' + struct.pack('<QQ', 100, 5) if prefs else b'\0') + opt + opt + F('stake_dep', 0) + F('stake_wd', 1)
    raw += b'\0' + b'\x32' + opt + F('sol_dep', 0) + b'\0' + opt + F('sol_wd', 3) + b'\0' + struct.pack('<QQ', 7, 8)
    raw += bytes(611 - len(raw))
    d = json.loads(tp.chain_answer(rate))
    d['result']['value']['data'][0] = tp.base64.b64encode(bytes(raw)).decode()
    return json.dumps(d).encode()


def run(world, answer=None, preflight=None):
    global n
    n += 1
    seen, clock = [], {'t': 0.0}
    out = os.path.join(tmp, 'run-%d' % n)

    def load(name):
        m = real_load(name)
        if name == 'capture_011':
            def http(method, url, body, timeout, max_bytes):
                seen.append(url)
                clock['t'] += 0.2
                r = answer(len(seen), url) if answer else None
                st, b = r or world.http(method, url, body, len(seen))
                return st, {'date': 'x'}, b, None if st is not None else 'URLError: fake'
            m.HTTP, m.SLEEP, m.CLOCK = http, lambda s: clock.__setitem__('t', clock['t'] + s), lambda: clock['t']
            m.WALL = lambda: datetime.datetime.fromtimestamp(tp.CAP_T + clock['t'], datetime.timezone.utc)
            m.PREFLIGHT = preflight or (lambda h: None)
        return m
    p4.load = load
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = p4.main(['x', out])
    hosts = {urllib.parse.urlsplit(u).netloc for u in seen}
    check(hosts <= {'kobe.mainnet.jito.network', 'api.mainnet-beta.solana.com'}, 'only the two fair-value hosts %s' % hosts)
    check(not os.path.exists(CAPTURE), 'the capture folder is not created')
    f = os.path.join(out, 'dry-run-011-P4.json')
    if not os.path.exists(f):
        return rc, None, buf.getvalue(), seen
    raw = open(f, 'rb').read()
    check(hashlib.sha256(raw).hexdigest() in buf.getvalue(), 'printed sha256')
    r = json.loads(raw)
    check(rc == (0 if r['result'] == 'READY' else 3), 'exit code')
    return rc, r, buf.getvalue(), seen


with tempfile.TemporaryDirectory() as tmp:
    W = lambda **kw: tp.World(name='p4', pools=pools, seed=70, **kw)
    rc, r, txt, seen = run(W())
    check(r['result'] == 'READY' and not r['problems'] and len(seen) == 14 and len(r['requests']) == 14, 'a healthy feed is READY %s' % r['problems'])
    check(r['requests'][12]['snapshots'] == 0 and r['requests'][11]['snapshots'] > 0, 'the future window is empty and fine')
    check(abs(r['chain_over_last_kobe_minus_1']) < 7e-4 and r['kobe_rise_spans'] > 160 and r['gaps_over_30_h'] == [], 'figures')
    check(0 < r['last_snapshot_age_h'] < 24, 'age of the last snapshot')
    for prefs in (False, True):
        w = W()
        rc, r, txt, seen = run(w, lambda k, u: (200, fees_account(w.chain_rate(), prefs)) if 'solana' in u else None)
        f = r['stake_pool_fees']
        check(r['result'] == 'READY' and (f['epoch_fee'], f['stake_deposit_fee'], f['stake_withdrawal_fee'], f['sol_deposit_fee'], f['sol_withdrawal_fee']) == (0.04, 0.0, 0.001, 0.0, 0.003), 'fees %s' % f)
    for what, kw, needle in (('Kobe 20 bp low', {'kobe_fn': lambda t, v: v * 0.998}, 'the stake pool rate differs'), ('Kobe stuck', {'kobe_fn': lambda t, v: 1.285, 'chain': {'vs_last': 0.0}}, 'kobe: the rise'),
                             ('another account', {'chain': {'mint': tp.W}}, 'not the JitoSOL stake pool'), ('null account', {'chain': {'null': True}}, 'no readable account'),
                             ('three days missing', {'kobe_gap': (tp.T0 + 50 * tp.DAY, tp.T0 + 53 * tp.DAY)}, 'fair value missing'), ('a drop', {'kobe_drop': tp.T0 + 70 * tp.DAY}, 'ratio falls')):
        rc, r, txt, seen = run(W(**kw))
        check(r['result'] == 'NOT_READY' and any(needle in p for p in r['problems']), '%s is NOT_READY %s' % (what, r['problems'][:2]))
        check(not any(p.startswith(p4.POOL_ONLY) for p in r['problems']), 'no pool message in the problems')
    rc, r, txt, seen = run(W(kobe_gap=(tp.T0 + 50 * tp.DAY, tp.T0 + 53 * tp.DAY)))
    check(len(r['gaps_over_30_h']) == 1, 'the gap is listed')
    for what, ans, tries in (('HTTP 400 for the future window', (400, b''), 1), ('null ratios', (200, b'{"ratios": null}'), 1), ('an HTML page', (200, b'<html>'), 1), ('network errors', (None, b''), 4)):
        rc, r, txt, seen = run(W(), lambda k, u, a=ans: a if k >= 13 and 'kobe' in u else None)
        check(r['result'] == 'NOT_READY' and r['requests'][12]['attempts'] == tries, '%s is NOT_READY %s' % (what, r['problems'][:2]))
    rc, r, txt, seen = run(W(), preflight=lambda h: 'refused')
    check(rc == 2 and r is None and not seen, 'a failed preflight sends nothing')
    os.makedirs(os.path.join(tmp, 'there'))
    with contextlib.redirect_stdout(io.StringIO()):
        check(p4.main(['x', os.path.join(tmp, 'there')]) == 2, 'an existing folder is refused')
        p4.LIST_SHA256 = '0' * 64
        check(p4.main(['x', os.path.join(tmp, 'new')]) == 2 and not os.path.exists(os.path.join(tmp, 'new')), 'another frozen list is refused')
print('DRY_RUN_P4_TESTS_OK %d checks, %d runs' % (checks, n))
