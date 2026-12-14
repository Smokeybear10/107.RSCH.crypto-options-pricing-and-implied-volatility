"""Dry run 011-P4 for protocol 011 v1.1: only the fair-value requests of the frozen plan (13 Jito Kobe, 1 stake-pool account).

It sends no GeckoTerminal request and receives no DEX price. It loads the frozen capture_011.py and p011.py (list pinned below),
sends the first 14 requests of the frozen plan through the frozen run() (same spacing, retries and receipts) into its own new
folder, and puts the answers through the frozen gate B. It does not create or touch the capture folder.

Kobe's ratio and the account's rate are the stake pool's own value, not a market price. The raw answers stay in OUT_DIR. The
summary holds statuses, dates, the gate's result, the fit between Kobe and the chain, the size of the weekly rise, and the stake
pool's current fees (the study assumes 0.1% for unstaking and none for depositing SOL).

Result: READY      every answer arrived and the frozen fair-value checks all pass
        NOT_READY  anything else; the problems are listed
Usage: python3 -B -I dry_run_011_p4.py OUT_DIR        (Python 3.10+; attended, once; OUT_DIR must not exist)
"""
import base64
import contextlib
import hashlib
import importlib.util
import io
import json
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
FROZEN = os.path.join(HERE, '..', 'protocol-011-v1.1')
LIST_SHA256 = '7ba38b4fcf970e8808fed707138b8228223ee5896b8e230625bfe95810bb5c21'
HOSTS = {'kobe': 'https://kobe.mainnet.jito.network/', 'rpc': 'https://api.mainnet-beta.solana.com'}
POOL_ONLY = ('only 0 pools have a candle', 'a used pool traded in', 'at least 2 used pools traded in', 'the week from')


def load(name):
    spec = importlib.util.spec_from_file_location('frozen_' + name, os.path.join(FROZEN, name + '.py'))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def stake_pool_fees(raw):
    """Current fees of an SPL stake pool, from the published field order (borsh; optional fields have a one-byte tag)."""
    at = 330

    def fee():
        nonlocal at
        den, num = struct.unpack_from('<QQ', raw, at)
        at += 16
        return num / den if den else 0.0

    def optional(size):
        nonlocal at
        tag = raw[at]
        if tag > 2:
            raise ValueError('unexpected tag')
        at += 1 + (size if tag else 0)
    out = {'epoch_fee': fee()}
    optional(16)
    optional(32)
    optional(32)
    out['stake_deposit_fee'] = fee()
    out['stake_withdrawal_fee'] = fee()
    optional(16)
    at += 1
    optional(32)
    out['sol_deposit_fee'] = fee()
    at += 1
    optional(32)
    out['sol_withdrawal_fee'] = fee()
    return out


def main(argv):
    if len(argv) != 2:
        print(__doc__)
        return 2
    out = argv[1]
    if sys.version_info < (3, 10) or os.path.exists(out):
        print('refusing: Python 3.10 or later is needed and %s must not exist' % out)
        return 2
    sys.dont_write_bytecode = True
    pm, cap = load('p011'), load('capture_011')
    with open(os.path.join(FROZEN, cap.LIST_NAME), 'rb') as f:
        if hashlib.sha256(f.read()).hexdigest() != LIST_SHA256 or cap.check_list(FROZEN, cap.read_list(FROZEN)):
            print('refusing: the frozen v1.1 folder does not match its pin')
            return 2
    inputs = json.load(open(os.path.join(FROZEN, pm.INPUTS_NAME)))
    plan = pm.make_plan(inputs['pools'])
    reqs = [q for q in plan['requests'] if q['host'] in HOSTS]
    assert len(reqs) == 14 and reqs == plan['requests'][:14] and all(q['url'].startswith(HOSTS[q['host']]) for q in reqs)
    plan = dict(plan, requests=reqs)
    pf = {h: cap.PREFLIGHT(h) for h in plan['preflight_hosts'] if 'geckoterminal' not in h}
    if any(pf.values()):
        print(json.dumps({'refused': 'TLS preflight failed; nothing was sent', 'hosts': pf}))
        return 2
    os.makedirs(out)
    with contextlib.redirect_stdout(io.StringIO()):
        st = cap.run(os.path.join(out, 'answers'), plan, pm.body_bytes)
    bodies, times, rows = {}, {}, []
    for r in (json.loads(x) for x in open(os.path.join(out, 'answers', 'receipts.ndjson')) if x.strip()):
        body = open(os.path.join(out, 'answers', 'raw', r['file']), 'rb').read()
        row = {'id': r['id'], 'status': r['status'], 'error': r['error'], 'attempts': len(r['attempts']), 'bytes': r['bytes'],
               'sha256': r['sha256'], 'finished_utc': r['finished_utc'], 'server_date': r['headers'].get('date')}
        if r['status'] == 200 and not r['error']:
            bodies[r['id']], times[r['id']] = body, pm.parse_iso(r['finished_utc'])
            if r['id'].startswith('kobe'):
                got = pm.parse_kobe([(r['id'], body)], [])
                row.update(snapshots=len(got), first=pm.iso_t(got[0][0]) if got else None, last=pm.iso_t(got[-1][0]) if got else None)
        rows.append(row)
    gate, _, fair, _, _ = pm.gate_b(bodies, inputs['pools'], inputs['fees'], plan, times)
    problems = [p for p in gate['problems'] if not p.startswith(POOL_ONLY)]
    if gate['n_problems'] > len(gate['problems']):
        problems.append('more problems than the gate lists')
    if fair.lo(pm.T0) is None or fair.hi(pm.T1) is None:
        problems.append('benchmark ratio r_hi(T1)/r_lo(T0) unavailable')
    read = times.get(pm.CHAIN_ID)
    gaps = [[pm.iso_t(a), pm.iso_t(b)] for a, b in zip(fair.t, fair.t[1:]) if b - a > 30 * pm.HOUR]
    fees = None
    if pm.CHAIN_ID in bodies and pm.parse_chain(bodies[pm.CHAIN_ID], []) is not None:
        try:
            fees = stake_pool_fees(base64.b64decode(json.loads(bodies[pm.CHAIN_ID])['result']['value']['data'][0]))
        except (ValueError, IndexError, struct.error):
            fees = 'unreadable'
    level = gate['stats']['fair_value_level']
    res = {'probe': '011-P4', 'protocol': pm.PROTOCOL, 'frozen_list_sha256': LIST_SHA256, 'result': 'NOT_READY' if problems else 'READY',
           'what': 'dry run of the 13 Kobe requests and the stake-pool read; no GeckoTerminal request, no DEX price',
           'problems': problems, 'run': st, 'requests': rows, 'preflight': pf, 'python': sys.version.split()[0],
           'kobe_snapshots': gate['stats']['kobe_snapshots'], 'gaps_over_30_h': gaps,
           'last_snapshot_age_h': round((read - fair.t[-1]) / 3600.0, 2) if read and fair.t else None,
           'chain_over_last_kobe_minus_1': level['chain_over_last_kobe_minus_1'], 'kobe_rise_7d': level['kobe_rise_7d'],
           'kobe_rise_spans': level['kobe_rise_spans'], 'stake_pool_fees': fees,
           'assumed_fees': {'stake_withdrawal_fee': pm.WITHDRAW_FEE, 'sol_deposit_fee': pm.DEPOSIT_FEE}}
    cap.write_atomic(os.path.join(out, 'dry-run-011-P4.json'), json.dumps(res, indent=1, sort_keys=True) + '\n')
    for r in rows:
        print('%-17s HTTP %s  tries %d  %s' % (r['id'], r['status'], r['attempts'], '%s snapshots %s .. %s' % (r['snapshots'], r['first'], r['last']) if 'snapshots' in r else r['error'] or ''))
    print(json.dumps({k: res[k] for k in ('kobe_snapshots', 'gaps_over_30_h', 'last_snapshot_age_h', 'chain_over_last_kobe_minus_1', 'kobe_rise_7d',
                                          'kobe_rise_spans', 'stake_pool_fees', 'assumed_fees', 'problems')}, indent=1))
    print('result %s, record sha256 %s' % (res['result'], cap.sha_file(os.path.join(out, 'dry-run-011-P4.json'))))
    return 0 if res['result'] == 'READY' else 3


if __name__ == '__main__':
    sys.exit(main(sys.argv))
