#!/usr/bin/env python3
"""Attended capture for protocol 009. Public, keyless endpoints only: no account, key, cookie, login or personal data is sent.

usage: python -B -I capture_009.py --data-root DATA_ROOT
Run natively, attended, once. It first checks every file of the frozen list protocol-009.sha256, then:
  Phase 1  the 19 requests of capture-plan-009.json: 17 Jito JitoSOL/SOL ratio POSTs (quarterly ranges), the FRED DTB3 CSV,
           and the Coinbase Derivatives instrument list (one POST with an empty filter);
  plan2    the frozen rule p009.plan2() picks the nano SOL perp-style instrument and lists one funding-rate GET per trading
           session date (from max(first session, 2025-08-01) through 2026-11-01);
  Phase 2  those GETs.
Each request: spacing and caps from the plan, no redirect is followed, at most one retry after a 429, a 5xx or a network
error, within a total retry budget. Every response body is saved with a receipt. The capture record is written once on every
exit after Phase 1 starts (also after Ctrl-C), and its sha256 is printed for pinning in the chat. Exit 0: the primary inputs
were captured (every Jito ratio window; the T-bill CSV and the US venue may still be missing or partial); 1: a Jito ratio
window is missing; 2: refused before any request.
"""
import datetime
import hashlib
import importlib.util
import json
import os
import sys
import time
import urllib.error
import urllib.request

VERSION = 'capture-009-1.0'
STUDY = 'sol-staked-carry-20261126'
UA = 'sol-research-capture-009/1.0 (public market data; no account)'
LIST_NAME = 'protocol-009.sha256'
RECORD = 'capture-record-009.json'


def sha_bytes(b):
    return hashlib.sha256(b).hexdigest()


def sha_file(p):
    with open(p, 'rb') as f:
        return sha_bytes(f.read())


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _http(method, url, body, timeout, max_bytes):
    """One request. Returns (status or None, kept headers, body bytes, error text or None)."""
    hdr = {'User-Agent': UA, 'Accept': '*/*'}
    if body is not None:
        hdr['Content-Type'] = 'application/json'
    req = urllib.request.Request(url, data=body, method=method, headers=hdr)
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(req, timeout=timeout) as r:
            st, h, data = r.status, r.headers, r.read(max_bytes + 1)
    except urllib.error.HTTPError as e:
        st, h = e.code, e.headers
        try:
            data = e.read(max_bytes + 1)
        except Exception:
            data = b''
    except Exception as e:
        return None, {}, b'', '%s: %s' % (type(e).__name__, str(e)[:200])
    keep = {}
    for k, v in (h.items() if h is not None else []):
        if k.lower() in ('content-type', 'content-length', 'date', 'retry-after', 'location'):
            keep[k.lower()] = v
    if len(data) > max_bytes:
        return st, keep, data[:max_bytes], 'BODY_TOO_LARGE'
    return st, keep, data, None


HTTP = _http                 # tests replace these three
SLEEP = time.sleep
CLOCK = time.monotonic


def wall():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def check_list(pdir):
    p = os.path.join(pdir, LIST_NAME)
    if not os.path.isfile(p):
        return ['%s missing' % LIST_NAME]
    bad = []
    for ln in open(p, encoding='utf-8').read().split('\n'):
        if ln.strip():
            h, name = ln.split(None, 1)
            q = os.path.join(pdir, name.strip().lstrip('*'))
            if not os.path.isfile(q) or sha_file(q) != h:
                bad.append(name.strip())
    return bad


def run_phase(run_dir, reqs, lim, body_of):
    os.makedirs(os.path.join(run_dir, 'raw'))
    rp = open(os.path.join(run_dir, 'receipts.ndjson'), 'x')
    t0, last, total, retries, consec, n, reason = CLOCK(), None, 0, 0, 0, 0, 'COMPLETED'
    try:
        for i, rq in enumerate(reqs):
            if CLOCK() - t0 > lim['seconds']:
                reason = 'TIME_CAP'
                break
            b = body_of(rq)
            attempts = []
            while True:
                if last is not None:
                    w = lim['spacing_s'] - (CLOCK() - last)
                    if w > 0:
                        SLEEP(w)
                last = CLOCK()
                started = wall()
                st, hd, data, err = HTTP(rq['method'], rq['url'], b, lim['timeout_s'], lim['body_bytes'])
                attempts.append({'status': st, 'error': err, 'started_utc': started})
                retryable = (st is None or st == 429 or 500 <= st <= 599) and err != 'BODY_TOO_LARGE'
                if retryable and len(attempts) == 1 and retries < lim['retries_total']:
                    retries += 1
                    SLEEP(lim['retry_wait_s'])
                    continue
                break
            fn = '%03d.body' % i
            with open(os.path.join(run_dir, 'raw', fn), 'xb') as f:
                f.write(data)
            ok = st == 200 and err is None
            rec = {'index': i, 'id': rq['id'], 'method': rq['method'], 'url': rq['url'],
                   'request_body_sha256': sha_bytes(b) if b is not None else None, 'status': st, 'error': err,
                   'headers': hd, 'file': fn, 'bytes': len(data), 'sha256': sha_bytes(data), 'attempts': attempts,
                   'finished_utc': wall()}
            rp.write(json.dumps(rec, sort_keys=True) + '\n')
            rp.flush()
            n += 1
            total += len(data)
            consec = 0 if ok else consec + 1
            if total > lim['total_bytes']:
                reason = 'BYTE_CAP'
                break
            if consec >= lim['consecutive_failures_stop']:
                reason = 'CONSECUTIVE_FAILURES'
                break
    except BaseException:
        reason = 'INTERRUPTED'
        raise
    finally:
        rp.close()
        with open(os.path.join(run_dir, 'STOPPED.json'), 'x') as f:
            f.write(json.dumps({'reason': reason, 'reads': n, 'bytes': total, 'retries': retries,
                                'elapsed_s': round(CLOCK() - t0, 6), 'tool': VERSION}, sort_keys=True) + '\n')
    return {'reason': reason, 'reads': n, 'bytes': total, 'retries': retries}


def main(argv):
    a = argv[1:]
    if len(a) != 2 or a[0] != '--data-root':
        sys.stderr.write(__doc__)
        return 2
    root = a[1]
    pdir = os.path.join(root, STUDY, 'protocol-009')
    bad = check_list(pdir)
    if bad:
        print(json.dumps({'refused': 'the frozen list does not match', 'files': bad[:10]}))
        return 2
    plan = json.load(open(os.path.join(pdir, 'capture-plan-009.json')))
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location('p009_frozen_for_capture', os.path.join(pdir, 'p009.py'))
    pm = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pm)
    cap = os.path.join(root, STUDY, 'capture-009')
    if os.path.exists(cap):
        print(json.dumps({'refused': 'capture-009 already exists; a capture is never repeated or overwritten'}))
        return 2
    os.makedirs(cap)
    st = {'stopped_at': 'phase1', 'phase1_status': None, 'plan2_status': None, 'phase2_status': None}
    p1 = os.path.join(cap, 'phase1-run-001')
    try:
        s1 = run_phase(p1, plan['phase1']['requests'], plan['phase1']['limits'], pm.body_bytes)
        print(json.dumps(dict(s1, phase='phase1'), sort_keys=True))
        recs = [json.loads(ln) for ln in open(os.path.join(p1, 'receipts.ndjson'), encoding='utf-8') if ln.strip()]
        okids = set(r['id'] for r in recs if r['status'] == 200 and not r['error'])
        prim = set(q['id'] for q in plan['phase1']['requests'] if q['id'].startswith('kobe-'))
        st['phase1_status'] = 'PRIMARY_COMPLETE' if prim <= okids else 'PRIMARY_INCOMPLETE'
        if st['phase1_status'] != 'PRIMARY_COMPLETE':
            return 1
        pl = pm.plan2(p1, plan)
        os.makedirs(os.path.join(cap, 'plan2-001'))
        with open(os.path.join(cap, 'plan2-001', 'phase2-request-plan-009.json'), 'x') as f:
            f.write(json.dumps(pl, indent=1, sort_keys=True) + '\n')
        st['stopped_at'], st['plan2_status'] = 'plan2', pl['status']
        print(json.dumps({'phase': 'plan2', 'status': pl['status'], 'requests': len(pl['requests']),
                          'selected': (pl.get('selected') or {}).get('symbol')}, sort_keys=True))
        if pl['status'] != 'PHASE2_PLAN_READY':
            return 0
        s2 = run_phase(os.path.join(cap, 'phase2-run-001'), pl['requests'], plan['phase2']['limits'], pm.body_bytes)
        st['stopped_at'], st['phase2_status'] = 'phase2', s2['reason']
        print(json.dumps(dict(s2, phase='phase2'), sort_keys=True))
        return 0
    finally:
        files = {}
        for r_, ds, fs in os.walk(cap):
            for fn in fs:
                rel = os.path.relpath(os.path.join(r_, fn), cap)
                if rel != RECORD:
                    files[rel] = sha_file(os.path.join(r_, fn))
        rec = dict(st, protocol='009', tool=VERSION, utc=wall(),
                   what='capture record written once by capture_009.py after the last step that ran',
                   tools_sha256={'capture_009.py': sha_file(os.path.abspath(__file__)), 'p009.py': sha_file(os.path.join(pdir, 'p009.py'))},
                   sha256_list=sha_file(os.path.join(pdir, LIST_NAME)), files_sha256=files)
        rp = os.path.join(cap, RECORD)
        with open(rp, 'x') as f:
            f.write(json.dumps(rec, indent=1, sort_keys=True) + '\n')
        print(json.dumps({'capture_record': os.path.relpath(rp, root), 'capture_record_sha256': sha_file(rp),
                          'stopped_at': st['stopped_at'], 'phase1_status': st['phase1_status'], 'plan2_status': st['plan2_status'],
                          'phase2_status': st['phase2_status'], 'files': len(files),
                          'pin': 'send this capture_record_sha256 in the chat so that it is pinned outside the operator folder'}, indent=1))


if __name__ == '__main__':
    sys.exit(main(sys.argv))
