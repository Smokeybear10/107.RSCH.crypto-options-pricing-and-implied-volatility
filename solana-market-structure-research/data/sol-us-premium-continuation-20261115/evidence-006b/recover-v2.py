#!/usr/bin/env python3
"""Single-use, byte-identical recovery of the frozen missing protocol006 inputs."""
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent
MAX_READS, MAX_BYTES, MAX_SECONDS, MIN_GAP = 76, 5_000_000, 300, 1.1
MIN_FREE = 5_000_000_000


def utc():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def sync_dir(path):
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def save_once(path, value):
    data = (json.dumps(value, indent=2, sort_keys=True) + '\n').encode()
    with path.open('xb') as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    sync_dir(path.parent)


def append_receipt(value):
    with (HERE / 'new-receipts.ndjson').open('ab') as f:
        f.write((json.dumps(value, sort_keys=True, separators=(',', ':')) + '\n').encode())
        f.flush()
        os.fsync(f.fileno())


    sync_dir(HERE)


def preflight():
    freeze = json.loads((HERE / 'freeze-v2.json').read_text())
    for name, expected in freeze['files'].items():
        if digest((HERE / name).read_bytes()) != expected:
            raise RuntimeError('FROZEN_FILE_MISMATCH: ' + name)
    manifest = json.loads((HERE / 'manifest.json').read_text())
    original = json.loads((SOURCE / 'protocol-006-manifest.json').read_text())
    if digest((SOURCE / 'protocol-006-manifest.json').read_bytes()) != manifest['original_manifest_sha256']:
        raise RuntimeError('ORIGINAL_MANIFEST_MISMATCH')
    receipt_bytes = (SOURCE / 'run/receipts-001.txt').read_bytes()
    if digest(receipt_bytes) != manifest['original_receipts_sha256']:
        raise RuntimeError('ORIGINAL_RECEIPTS_MISMATCH')
    old = {}
    for line in receipt_bytes.decode().splitlines():
        if not line or line.startswith('#'):
            continue
        i, status, count, sha, _ = line.split(' ', 4)
        old[int(i)] = (int(status), int(count), sha)
    selected = [i for i, r in enumerate(original['requests']) if r['series'] in ('B', 'X', 'U')]
    if len(selected) != MAX_READS or [r['original_index'] for r in manifest['requests']] != selected:
        raise RuntimeError('MEMBERSHIP_MISMATCH')
    for r in manifest['requests']:
        i = r['original_index']
        origin = original['requests'][i]
        if any(r[k] != origin[k] for k in ('id', 'source', 'series', 'url')):
            raise RuntimeError('REQUEST_IDENTITY_MISMATCH')
        if old[i] != (200, r['expected_bytes'], r['expected_sha256']):
            raise RuntimeError('EXPECTED_FINGERPRINT_MISMATCH')
        u = urllib.parse.urlsplit(r['url'])
        if u.scheme != 'https' or u.username or u.password or u.port not in (None, 443) or u.fragment:
            raise RuntimeError('BAD_URL')
        if r['series'] in ('B', 'X'):
            symbol = 'SOLUSDT' if r['series'] == 'B' else 'BTCUSDT'
            pattern = r'/data/spot/monthly/klines/' + symbol + r'/1h/' + symbol + r'-1h-(2025|2026)-\d{2}\.zip'
            if u.hostname != 'data.binance.vision' or not re.fullmatch(pattern, u.path) or u.query:
                raise RuntimeError('BINANCE_ALLOWLIST')
        elif u.hostname != 'api.exchange.coinbase.com' or u.path != '/products/USDT-USD/candles':
            raise RuntimeError('COINBASE_ALLOWLIST')
        elif set(urllib.parse.parse_qs(u.query)) != {'granularity', 'start', 'end'} or urllib.parse.parse_qs(u.query)['granularity'] != ['3600']:
            raise RuntimeError('COINBASE_QUERY_ALLOWLIST')
    if sum(r['expected_bytes'] for r in manifest['requests']) > MAX_BYTES:
        raise RuntimeError('EXPECTED_BYTE_CAP')
    if shutil.disk_usage(HERE).free < MIN_FREE:
        raise RuntimeError('DISK_GUARD')
    return manifest


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def worker():
    manifest = preflight()
    run = json.loads((HERE / 'RUN.json').read_text())
    if os.getppid() != run['supervisor_pid']:
        raise RuntimeError('WORKER_REQUIRES_OWN_SUPERVISOR')
    opener = urllib.request.build_opener(NoRedirect())
    reads = total = accepted = 0
    last_start = None
    reason, detail = 'COMPLETED', None
    for r in manifest['requests']:
        elapsed = max(time.monotonic() - run['start_mono'], time.time() - run['start_wall'])
        if elapsed >= MAX_SECONDS:
            reason = 'TIME_CAP'
            break
        if last_start is not None:
            time.sleep(max(0.0, last_start + MIN_GAP - time.monotonic()))
        elapsed = max(time.monotonic() - run['start_mono'], time.time() - run['start_wall'])
        if elapsed >= MAX_SECONDS or reads >= MAX_READS or total + r['expected_bytes'] > MAX_BYTES:
            reason = 'PRESEND_CAP'
            break
        if shutil.disk_usage(HERE).free < MIN_FREE:
            reason = 'DISK_GUARD'
            break
        name = '%03d-%s.body' % (r['original_index'], r['id'])
        rec = dict(r, body_file='raw/' + name, new_retrieval=True,
                   original_retrieval_timing_restored=False, send_utc=utc(),
                   send_mono=time.monotonic(), send_wall=time.time())
        save_once(HERE / 'intents' / ('%03d.json' % r['original_index']), rec)
        response = None
        body_hash = hashlib.sha256()
        rec.update(status=None, headers={}, bytes=0, eof=False, error=None)
        try:
            before = time.monotonic()
            if max(before - run['start_mono'], time.time() - run['start_wall']) >= MAX_SECONDS:
                reason = 'FINAL_PRESEND_TIME_CAP'
                break
            rec['send_mono'], rec['send_wall'], rec['send_utc'] = before, time.time(), utc()
            rec['gap_start_s'] = None if last_start is None else before - last_start
            last_start = before
            reads += 1
            request = urllib.request.Request(r['url'], method='GET', headers={
                'Accept': '*/*', 'Accept-Encoding': 'identity', 'User-Agent': 'protocol006-byte-recovery/1.0'})
            remaining = MAX_SECONDS - max(time.monotonic() - run['start_mono'], time.time() - run['start_wall'])
            try:
                response = opener.open(request, timeout=max(0.001, min(15.0, remaining)))
            except urllib.error.HTTPError as e:
                response = e
            rec['status'] = response.code
            rec['response_url'] = response.geturl()
            rec['headers'] = {k.lower(): v for k, v in response.headers.items()
                              if k.lower() not in ('set-cookie', 'authorization', 'proxy-authorization')}
            rec['redacted_header_names'] = [k.lower() for k in response.headers
                                             if k.lower() in ('set-cookie', 'authorization', 'proxy-authorization')]
            with (HERE / 'raw' / name).open('xb') as f:
                while True:
                    if max(time.monotonic() - run['start_mono'], time.time() - run['start_wall']) >= MAX_SECONDS:
                        raise RuntimeError('TIME_CAP_DURING_BODY')
                    limit = min(65_536, r['expected_bytes'] + 1 - rec['bytes'], MAX_BYTES - total)
                    if limit <= 0:
                        raise RuntimeError('BODY_BYTE_CAP')
                    chunk = response.read(limit)
                    if not chunk:
                        rec['eof'] = True
                        break
                    f.write(chunk)
                    f.flush()
                    os.fsync(f.fileno())
                    body_hash.update(chunk)
                    rec['bytes'] += len(chunk)
                    total += len(chunk)
                    if rec['bytes'] > r['expected_bytes']:
                        raise RuntimeError('ORIGINAL_LENGTH_EXCEEDED')
            sync_dir(HERE / 'raw')
        except Exception as e:
            rec['error'] = {'class': type(e).__name__, 'message': str(e)[:300]}
        finally:
            if response is not None:
                response.close()
            rec.update(recv_utc=utc(), recv_mono=time.monotonic(), actual_sha256=body_hash.hexdigest())
            rec['accepted'] = (rec['error'] is None and rec['status'] == 200 and rec['eof']
                               and rec['response_url'] == r['url'] and rec['bytes'] == r['expected_bytes']
                               and rec['actual_sha256'] == r['expected_sha256'])
            append_receipt(rec)
        print(json.dumps({'read': reads, 'original_index': r['original_index'], 'status': rec['status'],
                          'bytes': rec['bytes'], 'accepted': rec['accepted']}), flush=True)
        if not rec['accepted']:
            reason, detail = 'FIRST_RESPONSE_FAILURE', {'original_index': r['original_index'], 'error': rec['error'], 'status': rec['status']}
            break
        accepted += 1
    save_once(HERE / 'STOPPED.json', {'reason': reason, 'detail': detail, 'reads': reads,
              'bytes_received': total, 'accepted': accepted, 'end_utc': utc(),
              'elapsed_mono_s': time.monotonic() - run['start_mono'],
              'elapsed_wall_s': time.time() - run['start_wall'],
              'original_timing_restored': False, 'financial_outcomes_recomputed': False})


def main():
    if sys.argv[1:] == ['--worker']:
        worker()
        return
    if sys.argv[1:]:
        raise RuntimeError('NO_ARGUMENTS_PERMITTED')
    preflight()
    (HERE / 'raw').mkdir()
    (HERE / 'intents').mkdir()
    run = {'start_utc': utc(), 'start_wall': time.time(),
           'start_mono': time.monotonic(), 'supervisor_pid': os.getpid(), 'external_timeout_s': MAX_SECONDS,
           'free_bytes_at_start': shutil.disk_usage(HERE).free}
    save_once(HERE / 'RUN.json', run)
    child = subprocess.Popen([sys.executable, '-B', '-I', str(Path(__file__).resolve()), '--worker'])
    try:
        remaining = MAX_SECONDS - max(time.monotonic() - run['start_mono'], time.time() - run['start_wall'])
        code = child.wait(timeout=max(0.0, remaining))
        if code != 0 and not (HERE / 'STOPPED.json').exists():
            save_once(HERE / 'CHILD_EXIT.json', {'returncode': code, 'utc': utc(), 'no_retry': True})
    except subprocess.TimeoutExpired:
        child.kill()
        child.wait()
        bodies = {p.name: {'bytes': p.stat().st_size, 'sha256': digest(p.read_bytes())}
                  for p in (HERE / 'raw').iterdir()}
        save_once(HERE / 'EXTERNAL_TIMEOUT.json', {'timeout_s': MAX_SECONDS, 'utc': utc(),
                  'child_pid': child.pid, 'bodies_preserved': bodies, 'no_retry': True})
    print('RECOVERY_TERMINAL; inspect evidence-006b; no retry/resume/replacement', flush=True)


if __name__ == '__main__':
    main()
