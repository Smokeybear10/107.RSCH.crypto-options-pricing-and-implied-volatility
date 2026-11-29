#!/usr/bin/env python3
"""Protocol 008 (exploratory): SOL-treasury capital raises (EDGAR 8-K Item 3.02) -> mandate-driven SOL buying -> 14-day SOL return.

Frozen analysis code for root's native real-data run, built on the verified 007a v1.1 pipeline patterns (stage-A provenance
before any parse, boundary-checked Coinbase BTC bodies, causal attempted schedule with explicit UNRESOLVED trades, prior-
matured expanding OLS benchmark, tri-state criteria, month-cluster bootstrap, finite-cash replay). Standard library only;
every reported number uses IEEE-754 + - * /, square root, comparisons and math.fsum (no log/exp/pow).

Events: every EDGAR 8-K (form exactly '8-K') filed 2025-01-01..2026-10-29 with at least one document matching the frozen
full-text query '"Solana treasury" OR "SOL treasury"'. Primary = the filing lists Item 3.02 (unregistered sale of equity
securities); placebo = the same universe's other matching 8-Ks. A filing dated D (Eastern) is decided at T = D+1 00:00 UTC,
after any acceptance that could carry filing date D (EDGAR 5:30 p.m. ET cutoff).

usage: python -B -I p008.py --data-root DATA_ROOT --inputs protocol-008-inputs.json --out NEW_OUTPUT_DIR
"""
import datetime
import hashlib
import json
import math
import os
import platform
import re
import sys

VERSION = 'p008-1.0'
DAY, HOUR = 86400, 3600
UTC = datetime.timezone.utc


def k_of(y, m, d):
    return int(datetime.datetime(y, m, d, tzinfo=UTC).timestamp())


# ---------------- frozen design (see protocol-008.md) ----------------
J0 = k_of(2022, 5, 1)             # first table day (first BTC bucket of the 007a capture)
Z = k_of(2026, 11, 14)            # last table day: last full UTC day of the SOL capture and the BTC capture
NZ = (Z - J0) // DAY
WIN, HOLD, DELAY = 7, 14, 1
I_F0 = WIN + 1                    # first decision with both 7-day momentum features (2022-05-09)
FILE_MIN, FILE_MAX = '2025-01-01', '2026-10-29'
EV0 = k_of(2025, 1, 2)            # first evaluation decision (file date 2025-01-01 + 1 day)
I_E0 = (EV0 - J0) // DAY
I_L = NZ - (HOLD + DELAY)         # last decision whose delayed exit fix is day Z (2026-11-14 - 15 days = 2026-10-30)
QUERY = '"Solana treasury" OR "SOL treasury"'
PRIMARY_ITEM = re.compile(r'^(item\s*)?3\.02$', re.IGNORECASE)
GATE = {'sol_fix_coverage_min': 0.99, 'btc_coverage_min': 0.99, 'eval_valid_frac_min': 0.90}
MIN_OLS_ROWS = 300
PIVOT_REL_TOL = 1e-10
DRIFT_RESOLVED_MIN = 0.99
PLACEBO_MIN = 10
COST = {'S1': 0.0010, 'S3': 0.0062, 'kraken_book': 0.00021,
        'kraken_taker': [[0, 0.0080], [2500, 0.0060], [10000, 0.0038], [25000, 0.0035], [50000, 0.0030],
                         [100000, 0.0025], [250000, 0.0022], [500000, 0.0020], [1000000, 0.0018]]}
COST_GRID_BPS = [0, 5, 10, 20, 40, 62, 100]
ACCOUNTS = [1000, 10000]
BOOT_REPS, BOOT_SEED = 10000, 8008
C1_MIN_TRADES, C1_MIN_COMPANIES, C1_MIN_MONTHS, HALF_MIN, TOP_DROP, ISSUER_MIN_REST = 15, 5, 6, 5, 3, 5
SOL_HEADER = 'hour_start_unix,open,high,low,close,volume'
EDGAR_LIMITS = {'reads': 20, 'total_bytes': 5000000, 'body_bytes': 600000, 'seconds': 120.0, 'spacing_s': 1.1, 'page_size': 100}
EDGAR_REQUESTS_CANONICAL_SHA256 = '93175148d9231b8bdd1e19e9a98d2d67df6ca59b50529f38036509235df036ed'
BTC_LIMITS = {'reads': 6, 'total_bytes': 2000000, 'body_bytes': 400000, 'seconds': 120.0, 'spacing_s': 1.1}
BTC_REQUESTS_CANONICAL_SHA256 = 'f15a83a6ab1a89a24078ca5b6a4b0878a14e7dc6fb6edfa6d4b7946693194697'
CLOCK_TOL_S = 1.0
SUPPORTED = 'PROVISIONALLY SUPPORTED (EXPLORATORY; not alpha)'
QUALIFICATION = ('Exploratory test 008 of SOL-treasury capital-raise flow. Events are EDGAR filing metadata (point-in-time filing dates); the '
                 'treasury purpose is inferred from a frozen text query, not verified purchase records, and proceeds may buy locked or OTC SOL '
                 'with no market flow. SOL and BTC prices were exposed in protocols 001-007a and this is one of several screened hypotheses, '
                 'so any positive result is provisional and needs a separately frozen, genuinely unused later window with decision-time '
                 'evidence plus executable fee/fill/size/latency/adverse-selection checks before an edge can be claimed. Non-overlapping '
                 'trades are not proven independent; momentum controls do not prove reverse causality is absorbed; a positive arithmetic '
                 'mean does not guarantee compounded wealth growth. Closes are last-trade proxies.')


def kday(i):
    return J0 + i * DAY


def iso_day(t):
    return datetime.datetime.fromtimestamp(t, UTC).strftime('%Y-%m-%d')


def iso_t(t):
    return datetime.datetime.fromtimestamp(t, UTC).strftime('%Y-%m-%dT%H:%M:%SZ')


def month_of(t):
    return datetime.datetime.fromtimestamp(t, UTC).strftime('%Y-%m')


def day_key(s):
    if not (isinstance(s, str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}', s)):
        raise ValueError('bad date')
    return int(datetime.datetime.strptime(s, '%Y-%m-%d').replace(tzinfo=UTC).timestamp())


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


def check_stopped(path, reads, total, seconds, problems, tag):
    if not os.path.isfile(path):
        problems.append('%s STOPPED.json missing (terminal status required)' % tag)
        return
    try:
        sj = json.load(open(path))
    except ValueError:
        sj = {}
    if not (sj.get('reason') == 'COMPLETED' and sj.get('reads') == reads and sj.get('no_retry') is True and sj.get('bytes') == total
            and _is_num(sj.get('elapsed_s')) and sj['elapsed_s'] <= seconds):
        problems.append('%s STOPPED.json is not COMPLETED / matching reads / no_retry / matching bytes / within time cap' % tag)


def run_receipts(root, run_dir, reqs, nmin, nmax, limits, problems, tag, digests):
    """Receipts for a prefix of reqs (between nmin and nmax reads). Returns the number of reads or None."""
    bdir = os.path.join(root, run_dir)
    rp = os.path.join(bdir, 'receipts.ndjson')
    if not os.path.isfile(rp):
        problems.append('%s retrieval not present (expected %s/receipts.ndjson): root retrieval phase not run' % (tag, run_dir))
        return None
    digests[run_dir + '/receipts.ndjson'] = sha_file(rp)
    try:
        recs = read_ndjson(rp)
    except (ValueError, UnicodeDecodeError) as err:
        problems.append('%s receipts unreadable: %s' % (tag, err))
        return None
    if not nmin <= len(recs) <= nmax:
        problems.append('%s receipt count %d outside %d..%d' % (tag, len(recs), nmin, nmax))
        return None
    total = 0
    for n, rec in enumerate(recs):
        got = check_receipt(rec, n, reqs[n]['id'], reqs[n]['url'], bdir, problems, '%s %s' % (tag, reqs[n]['id']))
        if got is not None:
            digests['%s/raw/%02d.body' % (run_dir, n)] = got[0]
            total += got[1]
            if got[1] > limits['body_bytes']:
                problems.append('%s %s: body over byte cap' % (tag, reqs[n]['id']))
    if total > limits['total_bytes']:
        problems.append('%s total bytes over cap' % tag)
    check_times(recs, problems, tag, limits['spacing_s'], limits['seconds'])
    st = os.path.join(bdir, 'STOPPED.json')
    if os.path.isfile(st):
        digests[run_dir + '/STOPPED.json'] = sha_file(st)
    check_stopped(st, len(recs), total, limits['seconds'], problems, tag)
    return len(recs)


def load_manifest(root, path, pin, canon, nreq, problems, tag, digests):
    mp = os.path.join(root, path)
    if not os.path.isfile(mp):
        problems.append('%s manifest missing' % tag)
        return None
    h = sha_file(mp)
    digests[path] = h
    if h != pin:
        problems.append('%s manifest sha256 mismatch' % tag)
        return None
    man = json.load(open(mp))
    if sha_text(canonical(man['requests'])) != canon or len(man['requests']) != nreq:
        problems.append('%s manifest requests differ from the frozen requests' % tag)
        return None
    return man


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
    g['A1_evidence'] = {'pass': not p, 'problems': p}
    # A2 EDGAR full-text-search retrieval (root-owned, separate phase)
    p, ed = [], cfg['edgar']
    man = load_manifest(root, ed['manifest_path'], ed['manifest_sha256'], EDGAR_REQUESTS_CANONICAL_SHA256, EDGAR_LIMITS['reads'], p, 'EDGAR', digests)
    if man is not None:
        if any(man['limits'].get(k) != v for k, v in EDGAR_LIMITS.items() if k != 'page_size'):
            p.append('EDGAR manifest limits differ from the frozen caps')
        else:
            info['edgar_reads'] = run_receipts(root, ed['run_dir'], man['requests'], 1, EDGAR_LIMITS['reads'], EDGAR_LIMITS, p, 'EDGAR', digests)
            info['edgar_requests'] = man['requests']
    g['A2_edgar_retrieval'] = {'pass': not p, 'problems': p}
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
    # A4 BTC daily capture (root's accepted 007a v1.1 retrieval; every file pinned)
    p, btc = [], cfg['btc']
    man = load_manifest(root, btc['manifest_path'], btc['manifest_sha256'], BTC_REQUESTS_CANONICAL_SHA256, BTC_LIMITS['reads'], p, 'BTC', digests)
    if man is not None:
        n = run_receipts(root, btc['run_dir'], man['requests'], BTC_LIMITS['reads'], BTC_LIMITS['reads'], BTC_LIMITS, p, 'BTC', digests)
        for rel, pin in btc['pins'].items():
            if digests.get(btc['run_dir'] + '/' + rel) != pin:
                p.append('BTC %s differs from the frozen pin' % rel)
        info['btc_requests'] = man['requests'] if n == BTC_LIMITS['reads'] else []
    g['A4_btc_capture'] = {'pass': not p, 'problems': p}
    g['pass'] = all(v['pass'] for v in g.values() if isinstance(v, dict))
    return g, digests, info


# ---------------- stage B: parse + enumeration / measurement gates ----------------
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
    """Coinbase boundary contract frozen in 007a v1.1: pre-start extras excluded and reported; after-end, duplicate and
    malformed rows stop the run; absent buckets stay missing; order normalised by time."""
    per, report = [], []
    for n, rq in enumerate(reqs):
        ws, we = rq['window_start_unix'], rq['window_end_unix']
        rec = {'index': n, 'id': rq['id'], 'window': [iso_day(ws), iso_day(we)]}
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
        inc, extra, seen = {}, [], set()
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
        rec.update({'included_rows': len(inc), 'absent_requested_buckets': len(absent), 'absent_days': [iso_day(t) for t in absent],
                    'pre_start_extra_rows': len(extra), 'pre_start_extra_sha256': sha_text(canonical(extra))})
        per.append((inc, extra))
        report.append(rec)
    close = {}
    for inc, _ in per:
        for t in sorted(inc):
            if t in close:
                problems.append('btc: bucket %s included by two requests' % iso_day(t))
                continue
            close[t] = float(inc[t][4])
    return close, report


def parse_edgar(root, run_dir, reqs, nreads, problems, enum):
    """Schema problems -> problems (MEASUREMENT GATE); incomplete enumeration -> enum (DATA GATE)."""
    totals, ids, hits_all, page_sizes = [], [], [], []
    for n in range(nreads):
        try:
            data = json.loads(open(os.path.join(root, run_dir, 'raw', '%02d.body' % n), 'rb').read().decode('utf-8'), parse_constant=_reject_constant)
            tot = data['hits']['total']
            hits = data['hits']['hits']
            if not (isinstance(tot, dict) and isinstance(tot.get('value'), int) and not isinstance(tot.get('value'), bool) and isinstance(hits, list)):
                raise ValueError('hits.total/hits.hits shape')
        except (ValueError, KeyError, TypeError, UnicodeDecodeError) as err:
            problems.append('edgar page %d: %s' % (n, str(err)[:120]))
            return [], None
        if tot.get('relation') != 'eq':
            enum.append('edgar page %d: hits.total.relation is %r, not an exact count' % (n, tot.get('relation')))
        totals.append(tot['value'])
        page_sizes.append(len(hits))
        for h in hits:
            if not (isinstance(h, dict) and isinstance(h.get('_id'), str) and isinstance(h.get('_source'), dict)):
                problems.append('edgar page %d: malformed hit' % n)
                continue
            ids.append(h['_id'])
            hits_all.append(h)
    total = totals[0] if totals else None
    if len(set(totals)) > 1:
        enum.append('hits.total.value changed across pages: %s' % sorted(set(totals)))
    if total is not None:
        size = EDGAR_LIMITS['page_size']
        need = max(1, -(-total // size))
        if total > size * EDGAR_LIMITS['reads']:
            enum.append('%d matching documents exceed the %d-page budget' % (total, EDGAR_LIMITS['reads']))
        if not (nreads == need or (nreads == need + 1 and page_sizes[-1] == 0)):
            enum.append('pages fetched %d but %d needed for %d documents' % (nreads, need, total))
        if any(s != size for s in page_sizes[:need - 1]):
            enum.append('a page before the last holds fewer than %d hits' % size)
        if len(set(ids)) != len(ids):
            enum.append('%d duplicate document _id values across pages' % (len(ids) - len(set(ids))))
        if len(set(ids)) != total:
            enum.append('unique documents %d != hits.total.value %d' % (len(set(ids)), total))
    return hits_all, total


def classify_filings(hits, problems):
    """Group documents into filings (adsh); keep form exactly 8-K inside the frozen file-date window."""
    filings, counts, tokens = {}, {'documents': len(hits), 'other_form_documents': 0, 'outside_window_documents': 0}, {}
    for h in hits:
        s = h['_source']
        form, fd, adsh, ciks, items = s.get('form'), s.get('file_date'), s.get('adsh'), s.get('ciks'), s.get('items')
        ok = (isinstance(form, str) and isinstance(adsh, str) and re.fullmatch(r'\d{10}-\d{2}-\d{6}', adsh)
              and isinstance(ciks, list) and ciks and all(isinstance(c, str) and c.isdigit() for c in ciks)
              and isinstance(items, list) and all(isinstance(x, str) for x in items))
        try:
            day_key(fd)
        except ValueError:
            ok = False
        if not ok:
            problems.append('edgar hit %s: malformed _source' % h.get('_id'))
            continue
        if form != '8-K':
            counts['other_form_documents'] += 1
            continue
        if not FILE_MIN <= fd <= FILE_MAX:
            counts['outside_window_documents'] += 1
            continue
        norm = tuple(sorted(x.strip() for x in items))
        for x in norm:
            tokens[x] = tokens.get(x, 0) + 1
        key = (fd, tuple(sorted(ciks)), norm)
        names = s.get('display_names') if isinstance(s.get('display_names'), list) else []
        f = filings.get(adsh)
        if f is None:
            filings[adsh] = {'adsh': adsh, 'file_date': fd, 'ciks': key[1], 'items': norm, 'documents': 1, 'names': sorted(str(x) for x in names)}
        elif (f['file_date'], f['ciks'], f['items']) != key:
            problems.append('edgar filing %s: documents disagree on file date, filer or items' % adsh)
        else:
            f['documents'] += 1
    for f in filings.values():
        f['primary'] = any(PRIMARY_ITEM.match(x) for x in f['items'])
    counts['filings_in_window'] = len(filings)
    counts['primary_filings'] = sum(1 for f in filings.values() if f['primary'])
    counts['placebo_filings'] = len(filings) - counts['primary_filings']
    counts['item_tokens_seen'] = dict(sorted(tokens.items()))
    return filings, counts


def build_table(sol_close, btc_close, filings):
    n = NZ + 1
    T = {'E': [None] * n, 'F': [None] * n, 'B': [None] * n, 'prim': [[] for _ in range(n)], 'plac': [[] for _ in range(n)]}
    for i in range(n):
        key = kday(i)
        T['E'][i] = sol_close.get(key)
        T['F'][i] = sol_close.get(key + 23 * HOUR)
        T['B'][i] = btc_close.get(key)
    for f in sorted(filings.values(), key=lambda x: x['adsh']):
        i = (day_key(f['file_date']) + DAY - J0) // DAY            # decision day T = file date + 1, 00:00 UTC
        (T['prim'] if f['primary'] else T['plac'])[i].append(f)
    return T


def coverage_gates(T):
    n = NZ + 1
    ce, cf, cb = sum(1 for v in T['E'] if v is not None), sum(1 for v in T['F'] if v is not None), sum(1 for v in T['B'] if v is not None)
    return {'B6_sol_fix_coverage': {'pass': ce >= GATE['sol_fix_coverage_min'] * n and cf >= GATE['sol_fix_coverage_min'] * n, 'entry_fix_days': ce, 'feature_fix_days': cf, 'days': n},
            'B7_btc_close_coverage': {'pass': cb >= GATE['btc_coverage_min'] * n, 'days_with_close': cb, 'days': n}}


# ---------------- stage C/D: features, schedule, outcomes ----------------
def features(T):
    n = NZ + 1
    D = {k: [None] * n for k in ('m', 'b', 'r', 'rd')}
    for k in ('vf', 'vl', 'vd'):
        D[k] = [0] * n
    for i in range(I_F0, I_L + 1):
        f1, f8, b1, b8 = T['F'][i - 1], T['F'][i - 1 - WIN], T['B'][i - 1], T['B'][i - 1 - WIN]
        if f1 is not None and f8 is not None:
            D['m'][i] = f1 / f8 - 1.0
        if b1 is not None and b8 is not None:
            D['b'][i] = b1 / b8 - 1.0
        D['vf'][i] = int(D['m'][i] is not None and D['b'][i] is not None)
    return D


def labels(T, D):
    for i in range(I_F0, I_L + 1):
        e0, eh, e1, eh1 = T['E'][i], T['E'][i + HOLD], T['E'][i + DELAY], T['E'][i + DELAY + HOLD]
        if e0 is not None and eh is not None:
            D['r'][i], D['vl'][i] = eh / e0 - 1.0, 1
        if e1 is not None and eh1 is not None:
            D['rd'][i], D['vd'][i] = eh1 / e1 - 1.0, 1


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
    """Expanding OLS of the 14-day return on [1, m, b], refitted at every evaluation decision on rows j <= T-15
    (labels matured at j+14 01:00 UTC, before T 00:00 UTC)."""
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
    """Causal attempted schedule: decision-time event signal and fixed one-position timing (next decision T+14)."""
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


def boot_diff(pm, pv, qm, qv, months, draws):
    """Month-cluster bootstrap of mean(primary) - mean(placebo) with the same month draws; replicates lacking either side are dropped."""
    M = len(months)
    pos = {m: n for n, m in enumerate(months)}
    sp, cp, sq, cq = [[] for _ in range(M)], [0] * M, [[] for _ in range(M)], [0] * M
    for mo, v in zip(pm, pv):
        sp[pos[mo]].append(v)
        cp[pos[mo]] += 1
    for mo, v in zip(qm, qv):
        sq[pos[mo]].append(v)
        cq[pos[mo]] += 1
    sp, sq = [math.fsum(x) for x in sp], [math.fsum(x) for x in sq]
    reps, dropped = [], 0
    for r in range(BOOT_REPS):
        a = b = 0.0
        na = nb = 0
        for k in range(M):
            m = draws[r * M + k]
            a += sp[m]
            na += cp[m]
            b += sq[m]
            nb += cq[m]
        if na == 0 or nb == 0:
            dropped += 1
        else:
            reps.append(a / na - b / nb)
    reps.sort()
    q = (lambda p: reps[int(math.floor(p * (len(reps) - 1) + 0.5))]) if reps else (lambda p: None)
    return {'lo95': q(0.025), 'hi95': q(0.975), 'kept': len(reps), 'dropped_missing_side': dropped}


def evaluate(S, ok):
    """Tri-state criteria: True / False / None (unresolved: a required trade, forecast or label is missing)."""
    def tri(flag, cond):
        return bool(cond()) if flag else None
    C = {'C1_minimum_events': S['n_scheduled'] >= C1_MIN_TRADES and S['n_companies'] >= C1_MIN_COMPANIES and S['n_entry_months'] >= C1_MIN_MONTHS,
         'C2_incremental_excess': tri(ok['benchmark'], lambda: S['mean_e'] > 0 and S['ci_e']['lo95'] > 0),
         'C3_economic_S1': tri(ok['primary'], lambda: S['mean_net_S1'] > 0 and S['ci_net_S1']['lo95'] > 0),
         'C4_beats_drift': tri(ok['primary'] and ok['drift'], lambda: S['mean_r'] > max(0.0, S['drift']['mean_r'])),
         'C5_beats_placebo_filings': tri(ok['primary'] and ok['placebo'], lambda: S['minus_placebo'] > 0 and S['ci_minus_placebo']['lo95'] is not None and S['ci_minus_placebo']['lo95'] > 0),
         'C6_both_halves': tri(ok['benchmark'], lambda: S['n_half1'] >= HALF_MIN and S['n_half2'] >= HALF_MIN and S['mean_e_half1'] > 0 and S['mean_e_half2'] > 0),
         'C7_delayed_entry_net_S1': tri(ok['delay'], lambda: S['delay_mean_net_S1'] > 0),
         'C8_not_top3_driven': tri(ok['benchmark'], lambda: S['mean_e_without_top3'] is not None and S['mean_e_without_top3'] > 0),
         'C9_not_one_issuer': tri(ok['benchmark'], lambda: S['mean_e_without_top_issuer'] is not None and S['mean_e_without_top_issuer'] > 0
                                  and S['ci_e_without_top_issuer']['lo95'] is not None and S['ci_e_without_top_issuer']['lo95'] > 0)}
    unresolved = [k for k, v in C.items() if v is None]
    if not C['C1_minimum_events']:
        decision = 'INCOMPLETE (minimum event count not met)'
    elif any(v is False for v in C.values()):
        decision = 'NOT SUPPORTED'
    elif unresolved:
        decision = 'INCOMPLETE (unresolved: %s)' % ', '.join(unresolved)
    else:
        decision = SUPPORTED
    return C, decision


def analyze(T, D):
    R = {}
    n = NZ + 1
    sig = {'primary': [0] * n, 'placebo': [0] * n}
    for i in range(I_E0, I_L + 1):
        if D['vf'][i]:
            sig['primary'][i] = int(bool(T['prim'][i]))
            sig['placebo'][i] = int(bool(T['plac'][i]) and not T['prim'][i])
    rules = {name: schedule(sig[name]) for name in ('primary', 'placebo')}     # fixed before any label exists
    labels(T, D)                                                                # outcomes only from here on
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
    comp = {i: sorted({c for f in T['prim'][i] for c in f['ciks']}) for i in P}
    un_p = [{'decision_day': iso_day(kday(i)), 'missing': mf} for i in P for mf in [missing_fixes(T, i, 0, HOLD)] if mf]
    un_d = [{'decision_day': iso_day(kday(i)), 'missing': mf} for i in P for mf in [missing_fixes(T, i, DELAY, DELAY + HOLD)] if mf]
    no_f = [{'decision_day': iso_day(kday(i)), 'reason': why.get(i, 'undefined')} for i in P if i not in yhat]
    ok = {'primary': bool(P) and not un_p, 'delay': bool(P) and not un_d}
    ok['benchmark'] = ok['primary'] and not no_f
    S = {'n_scheduled': len(P), 'n_entry_months': len(set(pm)), 'n_companies': len({c for i in P for c in comp[i]}),
         'signal_days_eval': rules['primary']['signal_days'], 'eval_decision_days': I_L - I_E0 + 1,
         'scheduled_per_year': len(P) / ((I_L - I_E0 + 1) / 365.25),
         'attrition': {'scheduled': len(P), 'primary_unresolved': len(un_p), 'delayed_unresolved': len(un_d), 'forecast_undefined': len(no_f),
                       'primary_unresolved_list': un_p, 'delayed_unresolved_list': un_d, 'forecast_undefined_list': no_f},
         'events_note': 'non-overlapping scheduled trades; not proven independent (raises cluster in time and by issuer)'}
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
        h = len(P) // 2
        e_desc = sorted(e, reverse=True)
        contrib = {}
        for i, v in zip(P, e):
            for c in comp[i]:
                contrib[c] = contrib.get(c, []) + [v]
        top = max(sorted(contrib), key=lambda c: math.fsum(contrib[c])) if contrib else None
        keep = [(mo, v) for i, mo, v in zip(P, pm, e) if top not in comp[i]]
        S.update({'mean_e': mean(e), 'ci_e': boot_ci(pm, e, months, draws), 'n_half1': h, 'mean_e_half1': mean(e[:h]),
                  'n_half2': len(e) - h, 'mean_e_half2': mean(e[h:]), 'mean_e_without_top3': mean(e_desc[TOP_DROP:]) if len(e_desc) > TOP_DROP else None,
                  'top_issuer_cik': top, 'top_issuer_trades': len(P) - len(keep),
                  'mean_e_without_top_issuer': mean([v for _, v in keep]) if len(keep) >= ISSUER_MIN_REST else None,
                  'ci_e_without_top_issuer': boot_ci([mo for mo, _ in keep], [v for _, v in keep], months, draws) if len(keep) >= ISSUER_MIN_REST else {'lo95': None, 'hi95': None}})
    if ok['delay']:
        S.update({'delay_mean_r': mean([D['rd'][i] for i in P]), 'delay_mean_net_S1': mean([net(D['rd'][i], COST['S1']) for i in P])})
    ev = [i for i in range(I_E0, I_L + 1) if D['vf'][i]]
    res = [i for i in ev if D['vl'][i]]
    ok['drift'] = bool(ev) and len(res) >= DRIFT_RESOLVED_MIN * len(ev)
    S['drift'] = {'feature_valid_eval_days': len(ev), 'labelled_days': len(res), 'unlabelled_days': len(ev) - len(res),
                  'mean_r': mean([D['r'][i] for i in res]) if ok['drift'] else None,
                  'rule': 'mean 14-day r over labelled feature-valid evaluation days if >= 99% are labelled'}
    Q = rules['placebo']['scheduled']
    un_q = [{'decision_day': iso_day(kday(i)), 'missing': mf} for i in Q for mf in [missing_fixes(T, i, 0, HOLD)] if mf]
    ok['placebo'] = len(Q) >= PLACEBO_MIN and not un_q        # fewer than 10 placebo trades (or any unresolved) leaves C5 unresolved
    S['placebo'] = {'n_scheduled': len(Q), 'unresolved': un_q, 'signal_days_eval': rules['placebo']['signal_days'],
                    'mean_r': mean([D['r'][i] for i in Q]) if Q and not un_q else None,
                    'mean_e': mean([D['r'][i] - yhat[i] for i in Q]) if Q and not un_q and all(i in yhat for i in Q) else None,
                    'rule': 'same-universe matching 8-Ks without Item 3.02 on days without a primary filing; C5 needs >= 10 scheduled, all resolved'}
    if ok['primary'] and ok['placebo']:
        qv = [D['r'][i] for i in Q]
        S['minus_placebo'] = S['mean_r'] - mean(qv)
        S['ci_minus_placebo'] = boot_diff(pm, [D['r'][i] for i in P], [month_of(kday(i)) for i in Q], qv, months, draws)
    R['stats'] = S
    R['resolution'] = ok
    R['bootstrap'] = {'unit': 'calendar month of the decision day', 'months': months, 'reps': BOOT_REPS, 'seed': BOOT_SEED, 'prng': 'mulberry32',
                      'interval': 'sorted[floor(q*(R-1)+0.5)], q = 0.025, 0.975', 'same_draws_every_statistic': True,
                      'limitation': 'clusters are calendar months; dependence across months and issuers is not captured'}
    fb = sorted(beta_at)
    R['benchmark'] = {'regressors': ['const', 'sol_mom7', 'btc_mom7'], 'label': '14-day SOL return', 'refit': 'every evaluation decision, rows j <= T-15',
                      'min_rows': MIN_OLS_ROWS, 'pivot_rel_tol': PIVOT_REL_TOL, 'eval_days_with_yhat': len(yhat),
                      'eval_days_undefined_by_reason': {k: sum(1 for v in why.values() if v == k) for k in ('not_feature_valid', 'insufficient_history', 'singular')},
                      'rows_first_eval': nrows.get(I_E0), 'rows_last_eval': nrows.get(I_L),
                      'beta_first': beta_at[fb[0]] if fb else None, 'beta_last': beta_at[fb[-1]] if fb else None}
    C, decision = evaluate(S, ok)
    R['criteria'] = C
    R['decision'] = decision
    legs = {'primary': ([(i, i + HOLD) for i in P], not un_p), 'primary_delay': ([(i + DELAY, i + DELAY + HOLD) for i in P], not un_d),
            'placebo': ([(i, i + HOLD) for i in Q], not un_q),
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
    rows = {'sig': sig, 'yhat': yhat, 'why': why, 'nrows': nrows, 'rules': rules, 'comp': comp}
    return R, rows, eqcols


# ---------------- outputs ----------------
def write(path, text):
    with open(path, 'x', newline='\n') as f:
        f.write(text)
    return sha_file(path)


def events_csv(filings):
    cols = ['adsh', 'file_date', 'decision_day', 'class', 'ciks', 'items', 'documents_matched', 'display_names']
    out = [','.join(cols)]
    for f in sorted(filings.values(), key=lambda x: (x['file_date'], x['adsh'])):
        dd = iso_day(day_key(f['file_date']) + DAY)
        nm = '|'.join(f['names']).replace(',', ' ').replace('"', '')
        out.append(','.join([f['adsh'], f['file_date'], dd, 'primary' if f['primary'] else 'placebo', '|'.join(f['ciks']), '|'.join(f['items']),
                             str(f['documents']), nm]))
    return '\n'.join(out) + '\n'


def table_csv(T):
    cols = ['day', 'key', 'sol_E_close_0000', 'sol_F_close_2300', 'btc_close_day', 'primary_filings_deciding_today', 'placebo_filings_deciding_today']
    out = [','.join(cols)]
    for i in range(NZ + 1):
        out.append(','.join([iso_day(kday(i)), str(kday(i)), fnum(T['E'][i]), fnum(T['F'][i]), fnum(T['B'][i]),
                             '|'.join(f['adsh'] for f in T['prim'][i]), '|'.join(f['adsh'] for f in T['plac'][i])]))
    return '\n'.join(out) + '\n'


def decisions_csv(D, rows):
    cols = ['day', 'phase', 'decision_utc', 'feature_obs_utc', 'sol_mom7', 'btc_mom7', 'feature_valid', 'sig_primary', 'sig_placebo',
            'sched_primary', 'sched_placebo', 'entry_utc', 'exit_utc', 'label_mature_utc', 'r14', 'delay_entry_utc', 'delay_exit_utc', 'r14_delay',
            'ols_rows', 'yhat_status', 'yhat', 'e']
    sch = {nm: set(rows['rules'][nm]['scheduled']) for nm in ('primary', 'placebo')}
    out = [','.join(cols)]
    for i in range(I_F0, I_L + 1):
        ph = 'eval' if i >= I_E0 else 'history'
        y = rows['yhat'].get(i)
        e = None if (y is None or D['r'][i] is None) else D['r'][i] - y
        st = '' if ph != 'eval' else ('defined' if y is not None else rows['why'].get(i, 'undefined'))
        out.append(','.join([iso_day(kday(i)), ph, iso_t(kday(i)), '%s/%s' % (iso_t(kday(i - WIN)), iso_t(kday(i))), fnum(D['m'][i]), fnum(D['b'][i]),
                             str(D['vf'][i]), str(rows['sig']['primary'][i]), str(rows['sig']['placebo'][i]),
                             str(int(i in sch['primary'])), str(int(i in sch['placebo'])),
                             iso_t(kday(i) + HOUR), iso_t(kday(i + HOLD) + HOUR), iso_t(kday(i + HOLD) + HOUR), fnum(D['r'][i]),
                             iso_t(kday(i + DELAY) + HOUR), iso_t(kday(i + DELAY + HOLD) + HOUR), fnum(D['rd'][i]),
                             '' if i not in rows['nrows'] else str(rows['nrows'][i]), st, fnum(y), fnum(e)]))
    return '\n'.join(out) + '\n'


def trades_csv(T, D, rows):
    cols = ['strategy', 'decision_day', 'status', 'delay_status', 'trigger_ciks', 'trigger_adsh', 'entry_utc', 'entry_price', 'exit_utc', 'exit_price',
            'r14', 'yhat', 'e', 'month', 'delay_entry_price', 'delay_exit_price', 'r14_delay']
    out = [','.join(cols)]
    for name, src in (('primary', 'prim'), ('placebo', 'plac')):
        for i in rows['rules'][name]['scheduled']:
            y = rows['yhat'].get(i)
            mp, md = missing_fixes(T, i, 0, HOLD), missing_fixes(T, i, DELAY, DELAY + HOLD)
            out.append(','.join([name, iso_day(kday(i)), 'resolved' if not mp else 'unresolved:missing_' + '+'.join(mp),
                                 'resolved' if not md else 'unresolved:missing_' + '+'.join(md),
                                 '|'.join(sorted({c for f in T[src][i] for c in f['ciks']})), '|'.join(f['adsh'] for f in T[src][i]),
                                 iso_t(kday(i) + HOUR), fnum(T['E'][i]), iso_t(kday(i + HOLD) + HOUR), fnum(T['E'][i + HOLD]),
                                 fnum(D['r'][i]), fnum(y), fnum(None if (y is None or D['r'][i] is None) else D['r'][i] - y), month_of(kday(i)),
                                 fnum(T['E'][i + DELAY]), fnum(T['E'][i + DELAY + HOLD]), fnum(D['rd'][i])]))
    return '\n'.join(out) + '\n'


def equity_csv(eqcols):
    names = sorted(eqcols)
    out = [','.join(['day'] + names)]
    for d in range(I_E0, NZ + 1):
        out.append(','.join([iso_day(kday(d))] + [fnum(eqcols[nm][d]) for nm in names]))
    return '\n'.join(out) + '\n'


def calendar():
    return {'table': [iso_day(J0), iso_day(Z)], 'first_feature_decision': iso_day(kday(I_F0)),
            'eval_decisions': [iso_day(kday(I_E0)), iso_day(kday(I_L))], 'edgar_file_dates': [FILE_MIN, FILE_MAX],
            'decision_instant': 'T = EDGAR filing date D + 1 day, 00:00:00 UTC (after any acceptance that can carry filing date D: 5:30 p.m. ET cutoff)',
            'features_observed': 'SOL close of candle T-1 23:00 and T-8 23:00; BTC daily close of days T-1 and T-8 (observed by T 00:00)',
            'entry': 'close of SOL candle T 00:00 (observed T 01:00)', 'exit': 'close of SOL candle T+14 00:00 (observed T+14 01:00) = label maturity',
            'delayed_entry': 'entry T+1 01:00, exit T+15 01:00 (same scheduled decisions)',
            'schedule': 'when flat and a primary filing decides at T, a trade is scheduled; next decision T+14 whether or not its prices exist'}


def main():
    a = sys.argv[1:]
    if len(a) != 6 or a[0] != '--data-root' or a[2] != '--inputs' or a[4] != '--out':
        raise SystemExit(__doc__)
    root, cfg_path, out = a[1], a[3], a[5]
    os.makedirs(out, exist_ok=False)
    started = datetime.datetime.now(UTC).isoformat()
    cfg = json.load(open(cfg_path))
    res = {'protocol': '008', 'version': VERSION, 'code_sha256': sha_file(os.path.abspath(__file__)), 'inputs_config_sha256': sha_file(cfg_path),
           'calendar': calendar(), 'qualification': QUALIFICATION, 'query': QUERY,
           'event_rule': 'primary = form exactly 8-K with Item 3.02 among its items; placebo = other matching 8-Ks; decided at file date + 1 day'}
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
    prob, enum = [], []
    hits, total = parse_edgar(root, cfg['edgar']['run_dir'], info['edgar_requests'], info['edgar_reads'], prob, enum)
    filings, counts = classify_filings(hits, prob)
    sol_close, sol_rows = parse_sol(os.path.join(root, cfg['sol']['path']), prob)
    btc_close, btc_report = parse_btc(root, cfg['btc']['run_dir'], info['btc_requests'], prob)
    gB = {'B0_edgar_enumeration_complete': {'pass': not enum, 'problems': enum, 'documents_total': total, 'pages': info['edgar_reads']},
          'B1_schema_parse': {'pass': not prob, 'problems': prob[:50], 'n_problems': len(prob), 'sol_hours': len(sol_close), 'sol_rows': sol_rows,
                              'btc_included_days': len(btc_close)},
          'edgar_counts': counts, 'btc_boundary_report': btc_report}
    res['gates']['B'] = gB
    if enum:
        return finish('DATA GATE')
    if prob:
        return finish('MEASUREMENT GATE')
    outs['events.csv'] = write(os.path.join(out, 'events.csv'), events_csv(filings))
    T = build_table(sol_close, btc_close, filings)
    gB.update(coverage_gates(T))
    outs['aligned_daily_table.csv'] = write(os.path.join(out, 'aligned_daily_table.csv'), table_csv(T))
    if not (gB['B6_sol_fix_coverage']['pass'] and gB['B7_btc_close_coverage']['pass']):
        return finish('MEASUREMENT GATE')
    D = features(T)
    nev = sum(D['vf'][i] for i in range(I_E0, I_L + 1))
    res['gates']['C'] = {'C_eval_valid': {'pass': nev >= GATE['eval_valid_frac_min'] * (I_L - I_E0 + 1), 'valid': nev, 'days': I_L - I_E0 + 1}}
    if not res['gates']['C']['C_eval_valid']['pass']:
        return finish('MEASUREMENT GATE')
    R, rows, eqcols = analyze(T, D)
    res.update(R)
    outs['decisions.csv'] = write(os.path.join(out, 'decisions.csv'), decisions_csv(D, rows))
    outs['trades.csv'] = write(os.path.join(out, 'trades.csv'), trades_csv(T, D, rows))
    outs['equity_daily.csv'] = write(os.path.join(out, 'equity_daily.csv'), equity_csv(eqcols))
    return finish(R['decision'])


if __name__ == '__main__':
    main()
