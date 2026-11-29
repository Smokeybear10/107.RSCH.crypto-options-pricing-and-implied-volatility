#!/usr/bin/env python3
"""Protocol 007a v1.1 (exploratory): Solana's share of PROVIDER-ATTRIBUTED USDC circulation capacity -> SOL 7-day return.

Pre-outcome implementation / data-contract repair of v1 (protocol-007a/p007a.py, sha256 1e600436...). The economic
specification is unchanged. Changes:
  1. Coinbase boundary contract. Every BTC row is schema-checked. Rows before a request's declared start are documented
     pre-start extras: they are excluded from that request's included series (counted, ranged, hashed, compared with
     other requests) before cross-request uniqueness and joins. Rows after the declared end, malformed rows and duplicate
     buckets stop the run (MEASUREMENT GATE). Requested buckets without a row stay missing. Order is normalised by time.
  2. Causal attempted schedule. Entries depend only on decision-time signals and fixed one-position timing. A scheduled
     trade whose price fix is missing is UNRESOLVED; it is never skipped and its capital is never reallocated. Unresolved
     items stop every claim that needs them. The delayed-entry stress cannot select the primary sample.
  3. Benchmark coverage. Incremental criteria need a defined prior-matured OLS forecast for every scheduled primary
     trade; insufficient history and singular fits are reported as unresolved.
  4. Stricter BTC acceptance: STOPPED.json COMPLETED with 6 reads and no retry is required, and receipt send/receive
     times must be internally consistent (also applied to the provider receipts).

Standard library only. Every reported number uses IEEE-754 + - * /, square root, comparisons and math.fsum (no
log/exp/pow), so outputs and digests are reproducible across platforms and Python >= 3.10.

usage: python -B -I p007a_v1_1.py --data-root DATA_ROOT --inputs protocol-007a-v1.1-inputs.json --out NEW_OUTPUT_DIR
"""
import datetime
import hashlib
import json
import math
import os
import platform
import sys

VERSION = 'p007a-1.1'
DAY, HOUR = 86400, 3600
UTC = datetime.timezone.utc


def k_of(y, m, d):
    return int(datetime.datetime(y, m, d, tzinfo=UTC).timestamp())


# ---------------- frozen design (unchanged from v1; see protocol-007a-v1.1.md) ----------------
J0 = k_of(2022, 5, 12)
Z = k_of(2026, 11, 14)
NZ = (Z - J0) // DAY
LAG, WIN, HOLD, DELAY = 2, 7, 7, 1
LOOK = LAG + WIN
I_F0 = LOOK
I_TRAIN_END = I_F0 + 364
PURGE = 8
I_E0 = I_TRAIN_END + 1 + PURGE
I_L = NZ - (HOLD + DELAY)
I_H2 = I_E0 + (I_L - I_E0 + 1) // 2
TAIL_DAYS = 2
Q_TRIGGER = 0.90
BREAK_RATIO = 1.5
GATE = {'provider_coverage_min': 0.98, 'flat_max': 0.02, 'break_max': 0.02, 'sol_fix_coverage_min': 0.99,
        'btc_coverage_min': 0.99, 'train_valid_min': 300, 'eval_valid_frac_min': 0.90}
MIN_OLS_ROWS = 300
COST = {'S1': 0.0010, 'S3': 0.0062, 'kraken_book': 0.00021,
        'kraken_taker': [[0, 0.0080], [2500, 0.0060], [10000, 0.0038], [25000, 0.0035], [50000, 0.0030],
                         [100000, 0.0025], [250000, 0.0022], [500000, 0.0020], [1000000, 0.0018]]}
COST_GRID_BPS = [0, 5, 10, 20, 40, 62, 100]
ACCOUNTS = [1000, 10000]
BOOT_REPS, BOOT_SEED = 10000, 7007
C1_MIN_TRADES, C1_MIN_MONTHS, C5_MIN_HALF, C7_DROP = 30, 12, 5, 3
SOL_HEADER = 'hour_start_unix,open,high,low,close,volume'
# ---------------- v1.1 additions (pre-outcome repairs) ----------------
BTC_LIMITS = {'reads': 6, 'total_bytes': 2000000, 'body_bytes': 400000, 'seconds': 120.0, 'spacing_s': 1.1}
BTC_REQUESTS_CANONICAL_SHA256 = 'f15a83a6ab1a89a24078ca5b6a4b0878a14e7dc6fb6edfa6d4b7946693194697'   # the six v1 requests, unchanged
PROVIDER_LIMITS = {'seconds': 120.0, 'spacing_s': 1.1}
CLOCK_TOL_S = 1.0               # allowed disagreement between wall-clock and monotonic start gaps
PIVOT_REL_TOL = 1e-10           # OLS normal-equation pivot below this x largest |entry| => singular
DRIFT_RESOLVED_MIN = 0.99       # drift baseline needs labels on >= 99% of feature-valid evaluation days
SUPPORTED = 'PROVISIONALLY SUPPORTED (EXPLORATORY; not alpha)'
QUALIFICATION = ('Exploratory test 007a v1.1 of a provider-defined, current-vintage USDC circulation-capacity share (DefiLlama asset 2); '
                 'not point-in-time, not Circle issuance, buying or deployed capital; the 2-day availability lag is assumed. '
                 'SOL outcomes were exposed in protocols 001-006 and this is one of several screened hypotheses, so any positive '
                 'result is provisional and needs a separately frozen, genuinely unused later window with decision-time evidence plus '
                 'executable fee/fill/size/latency/adverse-selection checks before alpha can be claimed. Non-overlapping trades are '
                 'not proven independent events (supply regimes persist across months); momentum controls do not prove reverse '
                 'causality is absorbed; a positive arithmetic mean does not guarantee compounded wealth growth. Closes are proxies.')


def kday(i):
    return J0 + i * DAY


def iso_day(t):
    return datetime.datetime.fromtimestamp(t, UTC).strftime('%Y-%m-%d')


def iso_t(t):
    return datetime.datetime.fromtimestamp(t, UTC).strftime('%Y-%m-%dT%H:%M:%SZ')


def month_of(t):
    return datetime.datetime.fromtimestamp(t, UTC).strftime('%Y-%m')


def parse_utc(s):
    v = datetime.datetime.fromisoformat(str(s).replace('Z', '+00:00'))
    if v.tzinfo is None:
        raise ValueError('naive timestamp')
    return v.astimezone(UTC)


def sha_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def fnum(v):
    return '' if v is None else repr(float(v))


def clean(o):
    if isinstance(o, float):
        return o if math.isfinite(o) else None
    if isinstance(o, dict):
        return {k: clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    return o


def canonical(o):
    return json.dumps(clean(o), sort_keys=True, separators=(',', ':'), allow_nan=False, ensure_ascii=True)


def sha_text(s):
    return hashlib.sha256(s.encode()).hexdigest()


def mean(vals):
    return math.fsum(vals) / len(vals) if vals else None


def nr_quantile(vals, q):
    v = sorted(vals)
    return v[max(0, math.ceil(q * len(v)) - 1)] if v else None


def mulberry32(seed):
    state = [seed & 0xFFFFFFFF]
    M = 0xFFFFFFFF

    def rnd():
        state[0] = (state[0] + 0x6D2B79F5) & M
        a = state[0]
        t = ((a ^ (a >> 15)) * (1 | a)) & M
        t = ((t + (((t ^ (t >> 7)) * (61 | t)) & M)) & M) ^ t
        return ((t ^ (t >> 14)) & M) / 4294967296.0
    return rnd


def _reject_constant(name):
    raise ValueError('non-finite JSON constant ' + name)


def _num_token(s):
    return bool(s) and all(ch in '0123456789.-+eE' for ch in s)


def _is_num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


# ---------------- stage A: provenance (no values parsed) ----------------
def read_ndjson(path):
    with open(path, 'rb') as f:
        return [json.loads(line) for line in f.read().decode('utf-8').splitlines() if line.strip()]


def check_receipt(rec, index, rid, url, run_dir, problems, tag):
    """Returns (sha256, size) of the saved body or None. Never parses the body."""
    def bad(msg):
        problems.append('%s: %s' % (tag, msg))
    want = {'index': index, 'id': rid, 'url': url, 'status': 200, 'response_url': url, 'eof': True, 'error': None,
            'json_parse_success': True, 'body_file': 'raw/%02d.body' % index}
    for key, val in want.items():
        if key not in rec or rec[key] != val:
            bad('receipt field %s != %r' % (key, val))
    if rec.get('method', 'GET') != 'GET':
        bad('method')
    path = os.path.join(run_dir, 'raw', '%02d.body' % index)
    if not os.path.isfile(path):
        bad('body file missing')
        return None
    size, sha = os.path.getsize(path), sha_file(path)
    if not (rec.get('bytes') == rec.get('saved_bytes') == size):
        bad('bytes/saved_bytes/file size disagree')
    if rec.get('raw_response_sha256') != sha:
        bad('body sha256 != receipt raw_response_sha256')
    return sha, size


def check_times(recs, problems, tag, spacing, seconds):
    """Internal consistency of one sequential retrieval: send <= receive, strictly sequential requests,
    gap_start_s = monotonic send difference >= spacing and consistent with wall clock, total within the time cap."""
    prev, first = None, None
    for rec in recs:
        try:
            ts, tr = parse_utc(rec.get('send_utc')), parse_utc(rec.get('recv_utc'))
            sm, rm = rec.get('send_mono'), rec.get('recv_mono')
            if not (_is_num(sm) and _is_num(rm)):
                raise ValueError('monotonic times missing')
        except (TypeError, ValueError) as err:
            problems.append('%s %s: times unusable (%s)' % (tag, rec.get('id'), err))
            return
        if not (ts <= tr and sm <= rm):
            problems.append('%s %s: receive before send' % (tag, rec.get('id')))
        gap = rec.get('gap_start_s')
        if prev is None:
            first = (ts, sm)
            if gap is not None:
                problems.append('%s %s: first request has a start gap' % (tag, rec.get('id')))
        else:
            pts, ptr, psm, prm = prev
            if not _is_num(gap):
                problems.append('%s %s: gap_start_s missing' % (tag, rec.get('id')))
            else:
                if not gap >= spacing - 1e-9:
                    problems.append('%s %s: start spacing %.4f s < %.1f s' % (tag, rec.get('id'), gap, spacing))
                if abs((sm - psm) - gap) > 1e-6:
                    problems.append('%s %s: gap_start_s differs from the monotonic send difference' % (tag, rec.get('id')))
                if abs((ts - pts).total_seconds() - gap) > CLOCK_TOL_S:
                    problems.append('%s %s: wall-clock start gap inconsistent with monotonic gap' % (tag, rec.get('id')))
            if sm < prm:
                problems.append('%s %s: request started before the previous response was received' % (tag, rec.get('id')))
        prev = (ts, tr, sm, rm)
    if prev is not None and prev[3] - first[1] > seconds:
        problems.append('%s: retrieval longer than %.0f s' % (tag, seconds))


def stage_a(root, cfg):
    g, digests, info = {}, {}, {}
    p = []
    for ev in cfg['evidence']:
        path = os.path.join(root, ev['path'])
        if not os.path.isfile(path):
            p.append('missing ' + ev['path'])
            continue
        h = sha_file(path)
        digests[ev['path']] = h
        if h != ev['sha256']:
            p.append('sha256 mismatch ' + ev['path'])
    g['A1_source_contract_evidence'] = {'pass': not p, 'problems': p}
    # A2 provider receipts and bodies
    p, prov = [], cfg['provider']
    rpath = os.path.join(root, prov['receipts']['path'])
    run_dir = os.path.dirname(rpath)
    sends = []
    if not os.path.isfile(rpath):
        p.append('provider receipts missing')
    else:
        h = sha_file(rpath)
        digests[prov['receipts']['path']] = h
        if h != prov['receipts']['sha256']:
            p.append('provider receipts sha256 mismatch')
        try:
            recs = read_ndjson(rpath)
        except (ValueError, UnicodeDecodeError) as err:
            recs = []
            p.append('provider receipts unreadable: %s' % err)
        if len(recs) != len(prov['series']):
            p.append('provider receipt count %d != %d' % (len(recs), len(prov['series'])))
        for s in prov['series']:
            rec = next((r for r in recs if r.get('index') == s['index']), None)
            if rec is None:
                p.append('%s: receipt missing' % s['name'])
                continue
            got = check_receipt(rec, s['index'], s['id'], s['url'], run_dir, p, 'provider ' + s['name'])
            if got is not None:
                digests[s['path']] = got[0]
                if got != (s['sha256'], s['bytes']):
                    p.append('%s: body differs from the frozen pin' % s['name'])
            try:
                sends.append(parse_utc(rec.get('send_utc')))
            except (TypeError, ValueError):
                p.append('%s: send_utc unparseable' % s['name'])
        check_times(sorted(recs, key=lambda r: r.get('index', -1)), p, 'provider', PROVIDER_LIMITS['spacing_s'], PROVIDER_LIMITS['seconds'])
    g['A2_provider_receipts_bodies'] = {'pass': not p, 'problems': p}
    if sends:
        first = min(sends)
        day0 = int(datetime.datetime(first.year, first.month, first.day, tzinfo=UTC).timestamp())
        info['provider_first_send_utc'] = first.isoformat()
        info['provider_unsettled_from_key'] = day0 - TAIL_DAYS * DAY
    # A3 SOL hourly capture
    p, sol = [], cfg['sol']
    spath = os.path.join(root, sol['path'])
    if not os.path.isfile(spath):
        p.append('SOL capture missing')
    else:
        h = sha_file(spath)
        digests[sol['path']] = h
        if h != sol['sha256']:
            p.append('SOL capture sha256 mismatch')
        with open(spath, 'rb') as f:
            head = f.readline().decode('ascii', 'replace').rstrip('\r\n')
        if head != SOL_HEADER:
            p.append('SOL header mismatch')
    g['A3_sol_capture'] = {'pass': not p, 'problems': p}
    # A4 BTC manifest + root's native retrieval run
    p, btc = [], cfg['btc']
    mpath = os.path.join(root, btc['manifest_path'])
    manifest = None
    if not os.path.isfile(mpath):
        p.append('BTC manifest missing')
    else:
        h = sha_file(mpath)
        digests[btc['manifest_path']] = h
        if h != btc['manifest_sha256']:
            p.append('BTC manifest sha256 mismatch')
        else:
            manifest = json.load(open(mpath))
            if sha_text(canonical(manifest['requests'])) != BTC_REQUESTS_CANONICAL_SHA256 or len(manifest['requests']) != BTC_LIMITS['reads']:
                p.append('BTC manifest requests differ from the six frozen requests')
                manifest = None
            elif any(manifest['limits'].get(k) != v for k, v in BTC_LIMITS.items()):
                p.append('BTC manifest limits differ from the frozen caps')
                manifest = None
    bdir = os.path.join(root, btc['run_dir'])
    brec_path = os.path.join(bdir, 'receipts.ndjson')
    reqs = []
    if manifest is not None:
        if not os.path.isfile(brec_path):
            p.append('BTC retrieval not present (expected %s/receipts.ndjson): root retrieval phase not run' % btc['run_dir'])
        else:
            digests[btc['run_dir'] + '/receipts.ndjson'] = sha_file(brec_path)
            try:
                recs = read_ndjson(brec_path)
            except (ValueError, UnicodeDecodeError) as err:
                recs = []
                p.append('BTC receipts unreadable: %s' % err)
            if len(recs) != BTC_LIMITS['reads']:
                p.append('BTC receipt count %d != %d' % (len(recs), BTC_LIMITS['reads']))
            total = 0
            for n, rq in enumerate(manifest['requests']):
                if n >= len(recs):
                    continue
                got = check_receipt(recs[n], n, rq['id'], rq['url'], bdir, p, 'btc ' + rq['id'])
                if got is not None:
                    digests['%s/raw/%02d.body' % (btc['run_dir'], n)] = got[0]
                    total += got[1]
                    if got[1] > BTC_LIMITS['body_bytes']:
                        p.append('btc %s: body over byte cap' % rq['id'])
            if total > BTC_LIMITS['total_bytes']:
                p.append('BTC total bytes over cap')
            check_times(recs, p, 'btc', BTC_LIMITS['spacing_s'], BTC_LIMITS['seconds'])
            st = os.path.join(bdir, 'STOPPED.json')
            if not os.path.isfile(st):
                p.append('BTC STOPPED.json missing (terminal status required)')
            else:
                digests[btc['run_dir'] + '/STOPPED.json'] = sha_file(st)
                try:
                    sj = json.load(open(st))
                except ValueError:
                    sj = {}
                if not (sj.get('reason') == 'COMPLETED' and sj.get('reads') == BTC_LIMITS['reads'] and sj.get('no_retry') is True
                        and sj.get('bytes') == total and _is_num(sj.get('elapsed_s')) and sj['elapsed_s'] <= BTC_LIMITS['seconds']):
                    p.append('BTC STOPPED.json is not COMPLETED / 6 reads / no_retry / matching bytes / within time cap')
            reqs = manifest['requests']
    g['A4_btc_manifest_retrieval'] = {'pass': not p, 'problems': p}
    g['pass'] = all(v['pass'] for v in g.values() if isinstance(v, dict))
    info['btc_requests'] = reqs
    return g, digests, info


# ---------------- stage B: parse + measurement gates ----------------
def parse_provider(path, problems, tag):
    try:
        data = json.loads(open(path, 'rb').read().decode('utf-8'), parse_constant=_reject_constant)
    except ValueError as err:
        problems.append('%s: JSON %s' % (tag, err))
        return {}
    if not isinstance(data, list):
        problems.append('%s: top level is not an array' % tag)
        return {}
    out, prev, nbad = {}, None, 0
    for row in data:
        ok = isinstance(row, dict)
        d = row.get('date') if ok else None
        if isinstance(d, str) and d.isascii() and d.isdigit():
            key = int(d)
        elif isinstance(d, int) and not isinstance(d, bool):
            key = d
        else:
            nbad += 1
            continue
        tc = row.get('totalCirculating')
        v = tc.get('peggedUSD') if isinstance(tc, dict) else None
        if not _is_num(v):
            nbad += 1
            continue
        try:
            v = float(v)
        except OverflowError:
            nbad += 1
            continue
        if key % DAY:
            problems.append('%s: key %d is not a UTC day' % (tag, key))
            continue
        if prev is not None and key <= prev:
            problems.append('%s: keys not strictly increasing at %d' % (tag, key))
        prev = key
        if key in out:
            problems.append('%s: duplicate key %d' % (tag, key))
            continue
        out[key] = v
    if nbad:
        problems.append('%s: %d rows without a numeric totalCirculating.peggedUSD or a valid date' % (tag, nbad))
    return out


def parse_sol(path, problems):
    try:
        with open(path, 'rb') as f:
            lines = f.read().decode('ascii').split('\n')
    except UnicodeDecodeError:
        problems.append('SOL capture: not ASCII')
        return {}, 0
    if lines and lines[-1] == '':
        lines.pop()
    close, nbad, ndup = {}, 0, 0
    for ln in lines[1:]:
        parts = ln.rstrip('\r').split(',')
        if len(parts) != 6 or not parts[0].isdigit() or not all(_num_token(x) for x in parts[1:]):
            nbad += 1
            continue
        t, c = int(parts[0]), float(parts[4])
        if t % HOUR or not (math.isfinite(c) and c > 0):
            nbad += 1
            continue
        if t in close:
            ndup += 1
            continue
        close[t] = c
    if nbad or ndup:
        problems.append('SOL capture: %d malformed rows, %d duplicate hours' % (nbad, ndup))
    return close, len(lines) - 1


def btc_row_ok(row):
    """[time, low, high, open, close, volume]: six numbers, integer time on a UTC day, finite, 0 < low <= open, close <= high, volume >= 0."""
    if not (isinstance(row, list) and len(row) == 6 and all(_is_num(x) for x in row) and isinstance(row[0], int)):
        return False
    if row[0] % DAY:
        return False
    try:
        lo, hi, op, cl, vol = (float(x) for x in row[1:])
    except OverflowError:
        return False
    if not all(math.isfinite(v) for v in (lo, hi, op, cl, vol)):
        return False
    return 0 < lo <= min(op, cl) and max(op, cl) <= hi and vol >= 0


def parse_btc(root, run_dir, reqs, problems):
    """Boundary contract (frozen before any GET): see module docstring, change 1."""
    per, report = [], []
    for n, rq in enumerate(reqs):
        ws, we = rq['window_start_unix'], rq['window_end_unix']
        rec = {'index': n, 'id': rq['id'], 'window': [iso_day(ws), iso_day(we)], 'requested_buckets': (we - ws) // DAY + 1}
        try:
            data = json.loads(open(os.path.join(root, run_dir, 'raw', '%02d.body' % n), 'rb').read().decode('utf-8'), parse_constant=_reject_constant)
        except (ValueError, UnicodeDecodeError) as err:
            problems.append('btc body %d: JSON %s' % (n, str(err)[:120]))
            per.append(({}, []))
            report.append(rec)
            continue
        if not isinstance(data, list):
            problems.append('btc body %d: not an array' % n)
            per.append(({}, []))
            report.append(rec)
            continue
        inc, extra, seen, times = {}, [], set(), []
        bad = dup = after = 0
        for row in data:
            if not btc_row_ok(row):
                bad += 1
                continue
            t = row[0]
            if t in seen:
                dup += 1
                continue
            seen.add(t)
            times.append(t)
            if t < ws:
                extra.append(row)
            elif t > we:
                after += 1
            else:
                inc[t] = row
        if bad or dup or after:
            problems.append('btc body %d: %d malformed rows, %d duplicate-bucket rows, %d rows after the declared end' % (n, bad, dup, after))
        extra.sort(key=lambda r: r[0])
        absent = [t for t in range(ws, we + 1, DAY) if t not in inc]
        rec.update({'rows_in_body': len(data), 'malformed_rows': bad, 'duplicate_bucket_rows': dup, 'after_end_rows': after,
                    'raw_order': ('descending' if times == sorted(times, reverse=True) else 'ascending' if times == sorted(times) else 'unordered'),
                    'included_rows': len(inc), 'included_rows_sha256': sha_text(canonical([inc[t] for t in sorted(inc)])),
                    'absent_requested_buckets': len(absent), 'absent_days': [iso_day(t) for t in absent],
                    'pre_start_extra_rows': len(extra), 'pre_start_extra_range': [iso_day(extra[0][0]), iso_day(extra[-1][0])] if extra else None,
                    'pre_start_extra_sha256': sha_text(canonical(extra))})
        per.append((inc, extra))
        report.append(rec)
    close, included = {}, {}
    for n, (inc, _) in enumerate(per):
        for t in sorted(inc):
            if t in included:
                problems.append('btc: bucket %s included by two requests' % iso_day(t))
                continue
            included[t] = inc[t]
            close[t] = float(inc[t][4])
    for rec, (_, extra) in zip(report, per):        # report only: do the excluded extras agree with included rows elsewhere?
        rec['pre_start_extras_equal_to_included_row'] = sum(1 for r in extra if r[0] in included and canonical(included[r[0]]) == canonical(r))
        rec['pre_start_extras_differing_from_included_row'] = sum(1 for r in extra if r[0] in included and canonical(included[r[0]]) != canonical(r))
        rec['pre_start_extras_outside_every_window'] = sum(1 for r in extra if r[0] not in included)
    return close, report


def build_table(sol_p, all_p, unsettled_from, sol_close, btc_close):
    """Complete aligned daily table on J0..Z. No value is filled, interpolated or carried forward."""
    n = NZ + 1
    T = {k: [None] * n for k in ('sol', 'all', 'q', 'E', 'F', 'B')}
    for k in ('sol_present', 'all_present', 'settled', 'flat_sol', 'flat_all', 'share_valid', 'brk'):
        T[k] = [0] * n
    for i in range(n):
        key = kday(i)
        T['sol_present'][i] = int(key in sol_p)
        T['all_present'][i] = int(key in all_p)
        T['settled'][i] = int(key < unsettled_from)
        if T['settled'][i]:
            T['sol'][i], T['all'][i] = sol_p.get(key), all_p.get(key)
            for ser, name in ((sol_p, 'flat_sol'), (all_p, 'flat_all')):
                if key in ser and key - DAY in ser and ser[key] == ser[key - DAY]:
                    T[name][i] = 1
            s, a = T['sol'][i], T['all'][i]
            if s is not None and a is not None and math.isfinite(s) and math.isfinite(a) and a > 0 and s >= 0:
                T['q'][i] = s / a
                T['share_valid'][i] = int(0 < T['q'][i] <= 1)
        T['E'][i] = sol_close.get(key)
        T['F'][i] = sol_close.get(key + 23 * HOUR)
        T['B'][i] = btc_close.get(key)
    for i in range(1, n):
        if T['share_valid'][i] and T['share_valid'][i - 1]:
            a, b = T['q'][i], T['q'][i - 1]
            T['brk'][i] = int(a > BREAK_RATIO * b or BREAK_RATIO * a < b)
    return T


def measurement_gates(T, unsettled_from):
    g = {}
    end = min(NZ, (unsettled_from - J0) // DAY - 1)
    idx = range(0, end + 1)
    ndays = len(idx)
    bad_vals = 0
    for i in idx:
        for v in (T['sol'][i], T['all'][i]):
            if v is not None and not (math.isfinite(v) and v >= 0):
                bad_vals += 1
        a = T['all'][i]
        if a is not None and math.isfinite(a) and a <= 0:
            bad_vals += 1
        if T['q'][i] is not None and T['q'][i] > 1:
            bad_vals += 1
    g['B2_finite_nonnegative_positive_denominator_share_le_1'] = {'pass': bad_vals == 0, 'violations': bad_vals, 'settled_days': ndays}
    cov = sum(T['share_valid'][i] for i in idx)
    g['B3_exact_daily_join_coverage'] = {'pass': ndays > 0 and cov >= GATE['provider_coverage_min'] * ndays, 'valid_share_days': cov, 'days': ndays}
    fs, fa = sum(T['flat_sol'][i] for i in idx), sum(T['flat_all'][i] for i in idx)
    g['B4_flat_provider_days'] = {'pass': fs <= GATE['flat_max'] * ndays and fa <= GATE['flat_max'] * ndays, 'flat_solana': fs, 'flat_global': fa, 'days': ndays}
    nb = sum(T['brk'][i] for i in idx)
    g['B5_share_breaks'] = {'pass': nb <= GATE['break_max'] * ndays, 'break_days': nb, 'days': ndays}
    n = NZ + 1
    ce, cf, cb = sum(1 for v in T['E'] if v is not None), sum(1 for v in T['F'] if v is not None), sum(1 for v in T['B'] if v is not None)
    g['B6_sol_fix_coverage'] = {'pass': ce >= GATE['sol_fix_coverage_min'] * n and cf >= GATE['sol_fix_coverage_min'] * n, 'entry_fix_days': ce, 'feature_fix_days': cf, 'days': n}
    g['B7_btc_close_coverage'] = {'pass': cb >= GATE['btc_coverage_min'] * n, 'days_with_close': cb, 'days': n}
    return g, end


# ---------------- stage C: features (decision-time information only) ----------------
def features(T):
    n = NZ + 1
    D = {k: [None] * n for k in ('s', 'm', 'b', 'r', 'rd')}
    for k in ('pv', 'vf', 'vl', 'vd'):
        D[k] = [0] * n
    for i in range(I_F0, I_L + 1):
        w = range(i - LOOK, i - LAG + 1)
        pv = (all(T['share_valid'][j] for j in w) and not any(T['brk'][j] for j in range(i - LOOK + 1, i - LAG + 1))
              and not any(T['flat_sol'][j] or T['flat_all'][j] for j in (i - LOOK, i - LAG)))
        D['pv'][i] = int(pv)
        if pv:
            D['s'][i] = T['q'][i - LAG] / T['q'][i - LOOK] - 1.0
        f1, f8, b1, b8 = T['F'][i - 1], T['F'][i - 1 - WIN], T['B'][i - 1], T['B'][i - 1 - WIN]
        if f1 is not None and f8 is not None:
            D['m'][i] = f1 / f8 - 1.0
        if b1 is not None and b8 is not None:
            D['b'][i] = b1 / b8 - 1.0
        D['vf'][i] = int(pv and D['m'][i] is not None and D['b'][i] is not None)
    return D


def labels(T, D):
    for i in range(I_F0, I_L + 1):
        e0, e7, e1, e8 = T['E'][i], T['E'][i + HOLD], T['E'][i + DELAY], T['E'][i + DELAY + HOLD]
        if e0 is not None and e7 is not None:
            D['r'][i], D['vl'][i] = e7 / e0 - 1.0, 1
        if e1 is not None and e8 is not None:
            D['rd'][i], D['vd'][i] = e8 / e1 - 1.0, 1


def solve3(A, b):
    A = [row[:] for row in A]
    b = b[:]
    tol = PIVOT_REL_TOL * max(abs(v) for row in A for v in row)
    for c in range(3):
        p = max(range(c, 3), key=lambda r: abs(A[r][c]))
        if not abs(A[p][c]) > tol:
            return None
        A[c], A[p] = A[p], A[c]
        b[c], b[p] = b[p], b[c]
        for r in range(c + 1, 3):
            f = A[r][c] / A[c][c]
            for k in range(c, 3):
                A[r][k] -= f * A[c][k]
            b[r] -= f * b[c]
    x = [0.0] * 3
    for r in range(2, -1, -1):
        s = b[r]
        for k in range(r + 1, 3):
            s -= A[r][k] * x[k]
        x[r] = s / A[r][r]
    return x


def benchmark(D):
    """Expanding OLS of r on [1, m, b], refitted at every evaluation decision on labels matured before it (rows j <= T-8)."""
    yhat, nrows, beta_at, why = {}, {}, {}, {}
    cols = {k: [] for k in ('m', 'b', 'mm', 'mb', 'bb', 'y', 'my', 'by')}
    nxt = I_F0
    for i in range(I_E0, I_L + 1):
        while nxt <= i - (HOLD + 1):
            j = nxt
            if not kday(j + HOLD) + HOUR < kday(i):
                raise RuntimeError('label maturity violated')
            if D['vf'][j] and D['vl'][j]:
                m, b, y = D['m'][j], D['b'][j], D['r'][j]
                for k, v in (('m', m), ('b', b), ('mm', m * m), ('mb', m * b), ('bb', b * b), ('y', y), ('my', m * y), ('by', b * y)):
                    cols[k].append(v)
            nxt += 1
        n = len(cols['y'])
        nrows[i] = n
        if not D['vf'][i]:
            why[i] = 'not_feature_valid'
            continue
        if n < MIN_OLS_ROWS:
            why[i] = 'insufficient_history'
            continue
        S = {k: math.fsum(v) for k, v in cols.items()}
        beta = solve3([[float(n), S['m'], S['b']], [S['m'], S['mm'], S['mb']], [S['b'], S['mb'], S['bb']]], [S['y'], S['my'], S['by']])
        if beta is None:
            why[i] = 'singular'
            continue
        beta_at[i] = beta
        yhat[i] = beta[0] + beta[1] * D['m'][i] + beta[2] * D['b'][i]
    return yhat, nrows, beta_at, why


def schedule(sig):
    """Causal attempted schedule: decision-time signal plus fixed one-position timing (next decision T+7).
    No label, future fix or delayed-entry availability is consulted."""
    sched, nxt, sigdays = [], I_E0, 0
    for i in range(I_E0, I_L + 1):
        if sig[i]:
            sigdays += 1
            if i >= nxt:
                sched.append(i)
                nxt = i + HOLD
    return {'scheduled': sched, 'signal_days': sigdays}


def missing_fixes(T, i, off_in, off_out):
    return [nm for nm, d in (('entry', i + off_in), ('exit', i + off_out)) if T['E'][d] is None]


def net(r, c):
    return (1.0 - c) * (1.0 - c) * (1.0 + r) - 1.0


def kraken_fee(hist, t):
    v = math.fsum(n for tf, n in hist if t - 30 * DAY < tf < t)
    fee = COST['kraken_taker'][0][1]
    for th, f in COST['kraken_taker']:
        if v >= th:
            fee = f
    return fee + COST['kraken_book']


def cash_sim(T, legs, start_cash, cost_fn):
    """legs: (entry index, exit index) on the 01:00 UTC fixes, all resolved; all-in, long/cash, one position."""
    E = float(start_cash)
    hist, costs, notional = [], [], []
    eq = [None] * (NZ + 1)
    for d in range(I_E0, NZ + 1):
        eq[d] = E
    peak_t, mdd_t = E, 0.0
    for a, z in legs:
        t_in, t_out = kday(a) + HOUR, kday(z) + HOUR
        c_in = cost_fn(hist, t_in)
        hist.append((t_in, E))
        notional.append(E)
        costs.append(c_in)
        pos, p0 = E * (1.0 - c_in), T['E'][a]
        for d in range(a, z):
            eq[d] = None if T['E'][d] is None else pos * (T['E'][d] / p0)
        V = pos * (T['E'][z] / p0)
        c_out = cost_fn(hist, t_out)
        hist.append((t_out, V))
        notional.append(V)
        costs.append(c_out)
        E = V * (1.0 - c_out)
        for d in range(z, NZ + 1):
            eq[d] = E
        peak_t = max(peak_t, E)
        mdd_t = min(mdd_t, E / peak_t - 1.0)
    peak, mdd = float(start_cash), 0.0
    for d in range(I_E0, NZ + 1):
        if eq[d] is not None:
            peak = max(peak, eq[d])
            mdd = min(mdd, eq[d] / peak - 1.0)
    held = sum(z - a for a, z in legs)
    return ({'final': E, 'total_return': E / start_cash - 1.0, 'max_drawdown_daily_marks': mdd, 'max_drawdown_trade_closes': mdd_t,
             'round_trips': len(legs), 'traded_notional': math.fsum(notional), 'mean_cost_per_side_bps': mean(costs) * 1e4 if costs else None,
             'exposure_fraction': held / (NZ - I_E0)}, eq)


def boot_ci(trades_months, values, months, draws):
    M = len(months)
    pos = {m: n for n, m in enumerate(months)}
    per = [[] for _ in range(M)]
    for mo, v in zip(trades_months, values):
        per[pos[mo]].append(v)
    sums, cnts = [math.fsum(x) for x in per], [len(x) for x in per]
    reps, dropped = [], 0
    for r in range(BOOT_REPS):
        s, c = 0.0, 0
        for k in range(M):
            m = draws[r * M + k]
            s += sums[m]
            c += cnts[m]
        if c == 0:
            dropped += 1
        else:
            reps.append(s / c)
    reps.sort()
    q = (lambda p: reps[int(math.floor(p * (len(reps) - 1) + 0.5))]) if reps else (lambda p: None)
    return {'lo95': q(0.025), 'hi95': q(0.975), 'kept': len(reps), 'dropped_no_trade': dropped}


def evaluate(S, ok):
    """Tri-state criteria: True / False / None (unresolved: a required trade, forecast or label is missing)."""
    def tri(flag, cond):
        return bool(cond()) if flag else None
    base = lambda: [v for v in ([S['drift']['mean_r'], 0.0] + [S['baseline_' + nm]['mean_r'] for nm in ('solmom', 'btcmom') if S['baseline_' + nm]['n_scheduled']])]
    C = {'C1_minimum_events': S['n_scheduled'] >= C1_MIN_TRADES and S['n_entry_months'] >= C1_MIN_MONTHS,
         'C2_incremental_excess': tri(ok['benchmark'], lambda: S['mean_e'] > 0 and S['ci_e']['lo95'] > 0),
         'C3_economic_S1': tri(ok['primary'], lambda: S['mean_net_S1'] > 0 and S['ci_net_S1']['lo95'] > 0),
         'C4_beats_drift_and_momentum_rules': tri(ok['primary'] and ok['drift'] and ok['baselines'], lambda: all(S['mean_r'] > v for v in base())),
         'C5_both_halves': tri(ok['benchmark'], lambda: S['n_half1'] >= C5_MIN_HALF and S['n_half2'] >= C5_MIN_HALF and S['mean_e_half1'] > 0 and S['mean_e_half2'] > 0),
         'C6_delayed_entry_net_S1': tri(ok['delay'], lambda: S['delay_mean_net_S1'] > 0),
         'C7_not_top3_driven': tri(ok['benchmark'], lambda: S['mean_e_without_top3'] is not None and S['mean_e_without_top3'] > 0)}
    unresolved = [k for k, v in C.items() if v is None]
    if not C['C1_minimum_events']:
        decision = 'INCOMPLETE (minimum event count not met)'
    elif any(v is False for v in C.values()):
        decision = 'NOT SUPPORTED'                      # a resolved failure cannot be rescued by an unresolved item
    elif unresolved:
        decision = 'INCOMPLETE (unresolved: %s)' % ', '.join(unresolved)
    else:
        decision = SUPPORTED
    return C, decision


def analyze(T, D):
    R = {}
    tr = [i for i in range(I_F0, I_TRAIN_END + 1) if D['vf'][i]]
    tau_s = nr_quantile([D['s'][i] for i in tr], Q_TRIGGER)
    tau_m = nr_quantile([D['m'][i] for i in tr], Q_TRIGGER)
    tau_b = nr_quantile([D['b'][i] for i in tr], Q_TRIGGER)
    R['training'] = {'decision_days': I_TRAIN_END - I_F0 + 1, 'valid_days': len(tr), 'quantile': Q_TRIGGER,
                     'tau_s': tau_s, 'tau_sol_mom7': tau_m, 'tau_btc_mom7': tau_b,
                     'train_fire_rate_s': sum(1 for i in tr if D['s'][i] >= tau_s) / len(tr)}
    n = NZ + 1
    sig = {'primary': [0] * n, 'solmom': [0] * n, 'btcmom': [0] * n}
    for i in range(I_F0, I_L + 1):
        if D['vf'][i]:
            sig['primary'][i] = int(D['s'][i] >= tau_s)
            sig['solmom'][i] = int(D['m'][i] >= tau_m)
            sig['btcmom'][i] = int(D['b'][i] >= tau_b)
    rules = {name: schedule(sig[name]) for name in ('primary', 'solmom', 'btcmom')}   # fixed before any label exists
    labels(T, D)                                                                         # outcomes only from here on
    yhat, nrows, beta_at, why = benchmark(D)
    months, mo = [], month_of(kday(I_E0))
    while mo <= month_of(kday(I_L)):
        months.append(mo)
        y, m = int(mo[:4]), int(mo[5:])
        mo = '%04d-%02d' % (y + (m == 12), 1 if m == 12 else m + 1)
    rnd = mulberry32(BOOT_SEED)
    draws = [int(rnd() * len(months)) for _ in range(BOOT_REPS * len(months))]
    P = rules['primary']['scheduled']
    pm = [month_of(kday(i)) for i in P]
    un_p = [{'decision_day': iso_day(kday(i)), 'missing': mf} for i in P for mf in [missing_fixes(T, i, 0, HOLD)] if mf]
    un_d = [{'decision_day': iso_day(kday(i)), 'missing': mf} for i in P for mf in [missing_fixes(T, i, DELAY, DELAY + HOLD)] if mf]
    no_f = [{'decision_day': iso_day(kday(i)), 'reason': why.get(i, 'undefined')} for i in P if i not in yhat]
    ok = {'primary': bool(P) and not un_p, 'delay': bool(P) and not un_d}
    ok['benchmark'] = ok['primary'] and not no_f
    epis, prev = 0, None
    for i in P:
        if prev is None or i != prev + HOLD:
            epis += 1
        prev = i
    S = {'n_scheduled': len(P), 'n_entry_months': len(set(pm)), 'n_episodes': epis, 'signal_days_eval': rules['primary']['signal_days'],
         'eval_decision_days': I_L - I_E0 + 1, 'scheduled_per_year': len(P) / ((I_L - I_E0 + 1) / 365.25),
         'attrition': {'scheduled': len(P), 'primary_unresolved': len(un_p), 'delayed_unresolved': len(un_d), 'forecast_undefined': len(no_f),
                       'primary_unresolved_list': un_p, 'delayed_unresolved_list': un_d, 'forecast_undefined_list': no_f},
         'events_note': 'non-overlapping scheduled trades; not proven independent (supply regimes persist across months)'}
    if ok['primary']:
        r = [D['r'][i] for i in P]
        mr = mean(r)
        n1 = [net(v, COST['S1']) for v in r]
        S.update({'mean_r': mr, 'mean_net_S1': mean(n1), 'mean_net_S3': mean([net(v, COST['S3']) for v in r]),
                  'sd_r': (math.sqrt(math.fsum((v - mr) * (v - mr) for v in r) / (len(r) - 1)) if len(r) > 1 else None),
                  'ci_net_S1': boot_ci(pm, n1, months, draws), 'ci_r': boot_ci(pm, r, months, draws),
                  'cost_grid_mean_net': {str(c): mean([net(v, c / 1e4) for v in r]) for c in COST_GRID_BPS},
                  'breakeven_cost_per_side': (1.0 - math.sqrt(1.0 / (1.0 + mr))) if 1.0 + mr > 0 else None})
    if ok['benchmark']:
        e = [D['r'][i] - yhat[i] for i in P]
        h1 = [v for i, v in zip(P, e) if i < I_H2]
        h2 = [v for i, v in zip(P, e) if i >= I_H2]
        e_desc = sorted(e, reverse=True)
        S.update({'mean_e': mean(e), 'ci_e': boot_ci(pm, e, months, draws), 'n_half1': len(h1), 'mean_e_half1': mean(h1),
                  'n_half2': len(h2), 'mean_e_half2': mean(h2), 'mean_e_without_top3': mean(e_desc[C7_DROP:]) if len(e_desc) > C7_DROP else None})
    if ok['delay']:
        S.update({'delay_mean_r': mean([D['rd'][i] for i in P]), 'delay_mean_net_S1': mean([net(D['rd'][i], COST['S1']) for i in P])})
    ev = [i for i in range(I_E0, I_L + 1) if D['vf'][i]]
    res = [i for i in ev if D['vl'][i]]
    ok['drift'] = bool(ev) and len(res) >= DRIFT_RESOLVED_MIN * len(ev)
    S['drift'] = {'feature_valid_eval_days': len(ev), 'labelled_days': len(res), 'unlabelled_days': len(ev) - len(res),
                  'mean_r': mean([D['r'][i] for i in res]) if ok['drift'] else None, 'rule': 'mean r over labelled feature-valid evaluation days if >= 99% are labelled'}
    ok['baselines'] = True
    for name in ('solmom', 'btcmom'):
        B = rules[name]['scheduled']
        un = [{'decision_day': iso_day(kday(i)), 'missing': mf} for i in B for mf in [missing_fixes(T, i, 0, HOLD)] if mf]
        ok['baselines'] = ok['baselines'] and not un
        S['baseline_' + name] = {'n_scheduled': len(B), 'unresolved': un, 'signal_days_eval': rules[name]['signal_days'],
                                 'mean_r': mean([D['r'][i] for i in B]) if B and not un else None,
                                 'mean_e': mean([D['r'][i] - yhat[i] for i in B]) if B and not un and all(i in yhat for i in B) else None}
    R['stats'] = S
    R['resolution'] = ok
    R['bootstrap'] = {'unit': 'calendar month of the decision day', 'months': months, 'reps': BOOT_REPS, 'seed': BOOT_SEED,
                      'prng': 'mulberry32', 'interval': 'sorted[floor(q*(R-1)+0.5)], q = 0.025, 0.975', 'same_draws_every_statistic': True,
                      'limitation': 'clusters are calendar months; dependence across months is not captured'}
    fb = sorted(beta_at)
    R['benchmark'] = {'regressors': ['const', 'sol_mom7', 'btc_mom7'], 'refit': 'every evaluation decision, rows j <= T-8 (labels matured before T)',
                      'min_rows': MIN_OLS_ROWS, 'pivot_rel_tol': PIVOT_REL_TOL, 'eval_days_with_yhat': len(yhat),
                      'eval_days_undefined_by_reason': {k: sum(1 for v in why.values() if v == k) for k in ('not_feature_valid', 'insufficient_history', 'singular')},
                      'rows_first_eval': nrows.get(I_E0), 'rows_last_eval': nrows.get(I_L),
                      'beta_first': beta_at[fb[0]] if fb else None, 'beta_last': beta_at[fb[-1]] if fb else None}
    C, decision = evaluate(S, ok)
    R['criteria'] = C
    R['decision'] = decision
    legs = {'primary': ([(i, i + HOLD) for i in P], not un_p),
            'primary_delay': ([(i + DELAY, i + DELAY + HOLD) for i in P], not un_d),
            'solmom': ([(i, i + HOLD) for i in rules['solmom']['scheduled']], not S['baseline_solmom']['unresolved']),
            'btcmom': ([(i, i + HOLD) for i in rules['btcmom']['scheduled']], not S['baseline_btcmom']['unresolved']),
            'buyhold': ([(I_E0, I_L + HOLD)], T['E'][I_E0] is not None and T['E'][I_L + HOLD] is not None)}
    flat = lambda c: (lambda hist, t: c)
    scen = {'S0': flat(0.0), 'S1': flat(COST['S1']), 'S2_kraken_dynamic': kraken_fee, 'S3': flat(COST['S3'])}
    cash, eqcols = {}, {}
    for strat, (lg, resolved) in legs.items():
        if not resolved:
            cash[strat] = {'unresolved': 'a scheduled leg lacks a price fix; compounded cash is not computed'}
            continue
        cash[strat] = {}
        for sname, fn in scen.items():
            cash[strat][sname] = {}
            for acct in ACCOUNTS:
                res, eq = cash_sim(T, lg, acct, fn)
                res['round_trips_per_year'] = len(lg) / ((I_L - I_E0 + 1) / 365.25)
                cash[strat][sname]['usd_%d' % acct] = res
                eqcols['%s.%s.%d' % (strat, sname, acct)] = eq
        cash[strat]['grid_final_usd_1000'] = {str(c): cash_sim(T, lg, 1000, flat(c / 1e4))[0]['final'] for c in COST_GRID_BPS}
    R['cash'] = cash
    rows = {'sig': sig, 'yhat': yhat, 'why': why, 'nrows': nrows, 'rules': rules}
    return R, rows, eqcols


# ---------------- outputs ----------------
def write(path, text):
    with open(path, 'x', newline='\n') as f:
        f.write(text)
    return sha_file(path)


def table_csv(T):
    cols = ['day', 'key', 'sol_totalCirculating_peggedUSD', 'all_totalCirculating_peggedUSD', 'share_q', 'sol_present', 'all_present',
            'settled', 'flat_sol', 'flat_all', 'share_valid', 'break', 'sol_E_close_0000', 'sol_F_close_2300', 'btc_close_day']
    out = [','.join(cols)]
    for i in range(NZ + 1):
        out.append(','.join([iso_day(kday(i)), str(kday(i)), fnum(T['sol'][i]), fnum(T['all'][i]), fnum(T['q'][i]),
                             str(T['sol_present'][i]), str(T['all_present'][i]), str(T['settled'][i]), str(T['flat_sol'][i]),
                             str(T['flat_all'][i]), str(T['share_valid'][i]), str(T['brk'][i]), fnum(T['E'][i]), fnum(T['F'][i]), fnum(T['B'][i])]))
    return '\n'.join(out) + '\n'


def decisions_csv(D, rows):
    cols = ['day', 'phase', 'decision_utc', 'provider_keys_utc', 'feature_obs_utc', 'provider_valid', 's', 'sol_mom7', 'btc_mom7',
            'feature_valid', 'sig_primary', 'sig_solmom', 'sig_btcmom', 'sched_primary', 'sched_solmom', 'sched_btcmom',
            'entry_utc', 'exit_utc', 'label_mature_utc', 'r7', 'delay_entry_utc', 'delay_exit_utc', 'r7_delay', 'ols_rows', 'yhat_status', 'yhat', 'e']
    sch = {nm: set(rows['rules'][nm]['scheduled']) for nm in ('primary', 'solmom', 'btcmom')}
    out = [','.join(cols)]
    for i in range(I_F0, I_L + 1):
        ph = 'train' if i <= I_TRAIN_END else ('purge' if i < I_E0 else 'eval')
        y = rows['yhat'].get(i)
        e = None if (y is None or D['r'][i] is None) else D['r'][i] - y
        st = '' if ph != 'eval' else ('defined' if y is not None else rows['why'].get(i, 'undefined'))
        out.append(','.join([iso_day(kday(i)), ph, iso_t(kday(i)), '%s..%s' % (iso_day(kday(i - LOOK)), iso_day(kday(i - LAG))),
                             '%s/%s' % (iso_t(kday(i - WIN)), iso_t(kday(i))), str(D['pv'][i]), fnum(D['s'][i]), fnum(D['m'][i]),
                             fnum(D['b'][i]), str(D['vf'][i]), str(rows['sig']['primary'][i]), str(rows['sig']['solmom'][i]),
                             str(rows['sig']['btcmom'][i]), str(int(i in sch['primary'])), str(int(i in sch['solmom'])), str(int(i in sch['btcmom'])),
                             iso_t(kday(i) + HOUR), iso_t(kday(i + HOLD) + HOUR), iso_t(kday(i + HOLD) + HOUR),
                             fnum(D['r'][i]), iso_t(kday(i + DELAY) + HOUR), iso_t(kday(i + DELAY + HOLD) + HOUR), fnum(D['rd'][i]),
                             '' if i not in rows['nrows'] else str(rows['nrows'][i]), st, fnum(y), fnum(e)]))
    return '\n'.join(out) + '\n'


def trades_csv(T, D, rows):
    cols = ['strategy', 'decision_day', 'status', 'delay_status', 'entry_utc', 'entry_price', 'exit_utc', 'exit_price', 'r7', 'yhat', 'e',
            'month', 'half', 'delay_entry_utc', 'delay_entry_price', 'delay_exit_utc', 'delay_exit_price', 'r7_delay']
    out = [','.join(cols)]
    for name in ('primary', 'solmom', 'btcmom'):
        for i in rows['rules'][name]['scheduled']:
            y = rows['yhat'].get(i)
            mp, md = missing_fixes(T, i, 0, HOLD), missing_fixes(T, i, DELAY, DELAY + HOLD)
            out.append(','.join([name, iso_day(kday(i)), 'resolved' if not mp else 'unresolved:missing_' + '+'.join(mp),
                                 'resolved' if not md else 'unresolved:missing_' + '+'.join(md),
                                 iso_t(kday(i) + HOUR), fnum(T['E'][i]), iso_t(kday(i + HOLD) + HOUR), fnum(T['E'][i + HOLD]),
                                 fnum(D['r'][i]), fnum(y), fnum(None if (y is None or D['r'][i] is None) else D['r'][i] - y), month_of(kday(i)),
                                 '1' if i < I_H2 else '2', iso_t(kday(i + DELAY) + HOUR), fnum(T['E'][i + DELAY]),
                                 iso_t(kday(i + DELAY + HOLD) + HOUR), fnum(T['E'][i + DELAY + HOLD]), fnum(D['rd'][i])]))
    return '\n'.join(out) + '\n'


def equity_csv(eqcols):
    names = sorted(eqcols)
    out = [','.join(['day'] + names)]
    for d in range(I_E0, NZ + 1):
        out.append(','.join([iso_day(kday(d))] + [fnum(eqcols[nm][d]) for nm in names]))
    return '\n'.join(out) + '\n'


def calendar():
    return {'J0_table_first_day': iso_day(J0), 'Z_table_last_day': iso_day(Z), 'first_decision': iso_day(kday(I_F0)),
            'train_decisions': [iso_day(kday(I_F0)), iso_day(kday(I_TRAIN_END))], 'purge': [iso_day(kday(I_TRAIN_END + 1)), iso_day(kday(I_E0 - 1))],
            'eval_decisions': [iso_day(kday(I_E0)), iso_day(kday(I_L))], 'eval_half2_first_decision': iso_day(kday(I_H2)),
            'decision_instant': 'T 00:00:00 UTC', 'provider_keys': 'T-9 .. T-2 (2-day lag ASSUMED, not evidenced)',
            'features_observed': 'SOL close of candle T-1 23:00 and T-8 23:00; BTC daily close of days T-1 and T-8 (observed at T 00:00 and T-7 00:00)',
            'entry': 'close of SOL candle T 00:00 (observed T 01:00)', 'exit': 'close of SOL candle T+7 00:00 (observed T+7 01:00) = label maturity',
            'delayed_entry': 'entry T+1 01:00, exit T+8 01:00 (same scheduled decisions; cannot select the primary sample)',
            'schedule': 'when flat and signalled at T, a trade is scheduled; next decision T+7 whether or not its prices exist'}


def main():
    a = sys.argv[1:]
    if len(a) != 6 or a[0] != '--data-root' or a[2] != '--inputs' or a[4] != '--out':
        raise SystemExit(__doc__)
    root, cfg_path, out = a[1], a[3], a[5]
    os.makedirs(out, exist_ok=False)
    started = datetime.datetime.now(UTC).isoformat()
    cfg = json.load(open(cfg_path))
    res = {'protocol': '007a', 'version': VERSION, 'code_sha256': sha_file(os.path.abspath(__file__)), 'inputs_config_sha256': sha_file(cfg_path),
           'calendar': calendar(), 'qualification': QUALIFICATION,
           'measure': 'q = Solana.totalCirculating.peggedUSD / all.totalCirculating.peggedUSD on exact day keys (provider-attributed circulation capacity share; not Circle issuance, buying or deployed capital)'}
    gates, digests, info = stage_a(root, cfg)
    res['gates'] = {'A': gates}
    res['inputs_sha256'] = digests
    outs = {}

    def finish(decision):
        res['decision'] = decision
        res['outputs_sha256'] = outs
        res['results_canonical_sha256'] = sha_text(canonical(dict(res)))
        write(os.path.join(out, 'results.json'), json.dumps(clean(res), indent=1, sort_keys=True, allow_nan=False) + '\n')
        write(os.path.join(out, 'run-info.json'), json.dumps({'started_utc': started, 'finished_utc': datetime.datetime.now(UTC).isoformat(),
                                                              'python': sys.version, 'platform': platform.platform(), 'machine': platform.machine(),
                                                              'implementation': platform.python_implementation(), 'argv': sys.argv,
                                                              'excluded_from_digests': True}, indent=1) + '\n')
        print(json.dumps({'decision': decision, 'results_canonical_sha256': res['results_canonical_sha256'], 'outputs_sha256': outs}, sort_keys=True))

    if not gates['pass']:
        return finish('DATA GATE')
    prob = []
    ser = {s['name']: s for s in cfg['provider']['series']}
    sol_p = parse_provider(os.path.join(root, ser['solana']['path']), prob, 'solana')
    all_p = parse_provider(os.path.join(root, ser['global']['path']), prob, 'global')
    sol_close, sol_rows = parse_sol(os.path.join(root, cfg['sol']['path']), prob)
    btc_close, btc_report = parse_btc(root, cfg['btc']['run_dir'], info['btc_requests'], prob)
    unsettled = info['provider_unsettled_from_key']
    gB = {'B1_schema_parse': {'pass': not prob, 'problems': prob[:50], 'n_problems': len(prob), 'solana_keys': len(sol_p), 'global_keys': len(all_p),
                              'sol_hours': len(sol_close), 'sol_rows': sol_rows, 'btc_included_days': len(btc_close)},
          'btc_boundary_report': btc_report,
          'provider_tail': {'first_send_utc': info['provider_first_send_utc'], 'unsettled_from_day': iso_day(unsettled),
                            'rule': 'keys >= UTC day of first provider send - 2 days are excluded'}}
    T = build_table(sol_p, all_p, unsettled, sol_close, btc_close)
    gm, settled_end = measurement_gates(T, unsettled)
    gB.update(gm)
    gB['provider_tail']['last_settled_day'] = iso_day(kday(settled_end))
    res['gates']['B'] = gB
    if not prob:
        outs['aligned_daily_table.csv'] = write(os.path.join(out, 'aligned_daily_table.csv'), table_csv(T))
    if not all(v['pass'] for k, v in gB.items() if k[0] == 'B' and k[1].isdigit()):
        return finish('MEASUREMENT GATE')
    D = features(T)
    ntr = sum(D['vf'][i] for i in range(I_F0, I_TRAIN_END + 1))
    nev = sum(D['vf'][i] for i in range(I_E0, I_L + 1))
    gC = {'C_train_valid': {'pass': ntr >= GATE['train_valid_min'], 'valid': ntr, 'days': I_TRAIN_END - I_F0 + 1},
          'C_eval_valid': {'pass': nev >= GATE['eval_valid_frac_min'] * (I_L - I_E0 + 1), 'valid': nev, 'days': I_L - I_E0 + 1},
          'provider_window_invalid_days': sum(1 for i in range(I_F0, I_L + 1) if not D['pv'][i])}
    res['gates']['C'] = gC
    if not (gC['C_train_valid']['pass'] and gC['C_eval_valid']['pass']):
        return finish('MEASUREMENT GATE')
    R, rows, eqcols = analyze(T, D)
    res.update(R)
    outs['decisions.csv'] = write(os.path.join(out, 'decisions.csv'), decisions_csv(D, rows))
    outs['trades.csv'] = write(os.path.join(out, 'trades.csv'), trades_csv(T, D, rows))
    outs['equity_daily.csv'] = write(os.path.join(out, 'equity_daily.csv'), equity_csv(eqcols))
    return finish(R['decision'])


if __name__ == '__main__':
    main()
