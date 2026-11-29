#!/usr/bin/env python3
"""Protocol 008-O v1.2 (exploratory association screen): SOL 14-day return after phase-matched SOL-treasury Item 3.02 8-Ks.

v1.2 answers the independent review of 008-M v1.3 and 008-O v1.1 (autopilot/reviews/review-008M-v1.3-008O-v1.1-2026-11-21.md)
and moves to 008-M v1.4:
  F6  the capture record written by run_008m_v14.py must name the pinned 008-M v1.4 sha256 list and the frozen p008m.py,
      capture_008m.py and run_008m_v14.py, and must have stopped at the metadata step; the pinned list must pin the capture
      tool and the runner with their frozen sha256;
  F1  QUALIFICATION states that whether a primary is known depends on its own coverage, and so on later filings;
  F4  the fixtures replay the schedule, the forecast and every exclusion count independently (the engine is unchanged).
v1.1 answered the review of v1.0 (autopilot/reviews/review-008M-v1.2-008O-2026-11-21.md):
  R2  008-M counts and denominators come from the validator's own re-run, and the stored metadata must match its own canonical
      digest, so no stored field can be edited unnoticed;
  R7  an issuer is a connected component of filer CIKs over the whole accession table (co-registrants join their issuers), keyed
      by its smallest CIK; C1 and C9 are end-of-sample criteria, so this uses no future information for any trade;
  C   the capture record must exist and every file it lists must still match.

Outcome stage on top of the frozen metadata stage 008-M v1.4. The analysis engine is protocol 008's. That covers:
  - stage-A provenance before any value is parsed;
  - boundary-checked Coinbase BTC bodies;
  - the causal attempted schedule, with explicit UNRESOLVED trades;
  - the prior-matured expanding OLS benchmark;
  - tri-state criteria, the month-cluster bootstrap and the finite-cash replay.
What changes:
  - events and comparators come from 008-M v1.4. The frozen p008m.py is re-run on the captured runs and must reproduce the
    stored metadata outputs byte for byte;
  - primary = PHRASE_MATCHED_ITEM_3_02_8K with availability REGULAR_WINDOW_READING_ROBUST_ASSUMED_LAG, traded at its decision_utc;
  - comparator = COMPARATOR_SAME_ISSUER_CANDIDATE with asof_comparator ELIGIBLE_ASOF, deciding on a day with no resolved
    primary decision in the preceding 14 days (protocol 008 excluded only a same-day primary);
  - an issuer is a connected component of filer CIKs over the accession table, keyed by its smallest CIK (protocol 008 counted
    every filer CIK; 008-O v1.0 used the smallest CIK of each filing).
Public availability is an ASSUMED lag and financing is unverified, so this screens an association. It does not test
mandate-driven market buying.

Standard library only. Every reported number uses IEEE-754 + - * /, square root, comparisons and math.fsum (no log/exp/pow).

usage: python -B -I p008o.py --data-root DATA_ROOT --inputs protocol-008O-v1.2-inputs.json --out NEW_OUTPUT_DIR
"""
import datetime
import hashlib
import importlib.util
import json
import math
import os
import platform
import re
import sys

VERSION = 'p008o-1.2'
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
META_VERSION, META_PROTOCOL = 'p008m-1.4', '008M'
META_ACCEPTED = 'METADATA_ACCEPTED_ASSUMED_LAG_SCREEN_ONLY'
P008M_SHA256 = 'a77716f6ee404eeed70eca7469f2ee83d6be3aca176dbf9074e3ed390440879a'          # frozen 008-M v1.4 validator
PLAN_SHA256 = '136b5096d291a3ed85861a85533ac246d618287b68f2eb3a9695843de85f9b88'           # frozen 008-M v1.4 request plan
CAPTURE_SHA256 = '2758a57bbc94d32d0991fa7241b77ceee5568e3ba710ac49a95a5292b74bd23e'        # frozen 008-M v1.4 capture tool
RUNNER_NAME = 'run_008m_v14.py'
RUNNER_SHA256 = 'ee850132e5f437cbdd6f3080cb14a27ea132c3bf8601960dc0ca3207ef18ad4c'         # frozen 008-M v1.4 runner
META_RECORD = '008M v1.4'                                                                         # capture record 'protocol'
ROLE_P, ROLE_CS, ROLE_CO = 'PRIMARY_PROXY_3_02', 'COMPARATOR_SAME_ISSUER_CANDIDATE', 'COMPARATOR_NO_EARLIER_PRIMARY_UNTIMED'
A_REG, Q_ELIG = 'REGULAR_WINDOW_READING_ROBUST_ASSUMED_LAG', 'ELIGIBLE_ASOF'
META_CSV_COLS = ('adsh', 'role', 'event_label', 'event_class', 'financing', 'matched_current_index', 'ciks', 'fetch_cik', 'file_date',
                 'items', 'documents', 'doc_types', 'phrase_in_8k_body', 'submissions', 'filing_date_submissions', 'sources_consistent',
                 'acceptance_parseable', 'acceptance_raw', 'acceptance_utc_candidates', 'classes_by_reading', 'timing_basis', 'availability',
                 'public_availability', 'assumed_available_utc', 'decision_utc', 'entry_proxy_close_utc', 'asof_comparator',
                 'earlier_resolved_primaries', 'followup')
GATE = {'sol_fix_coverage_min': 0.99, 'btc_coverage_min': 0.99, 'eval_valid_frac_min': 0.90}
MIN_OLS_ROWS = 300
PIVOT_REL_TOL = 1e-10
DRIFT_RESOLVED_MIN = 0.99
COMPARATOR_MIN = 10
COST = {'S1': 0.0010, 'S3': 0.0062, 'kraken_book': 0.00021,
        'kraken_taker': [[0, 0.0080], [2500, 0.0060], [10000, 0.0038], [25000, 0.0035], [50000, 0.0030],
                         [100000, 0.0025], [250000, 0.0022], [500000, 0.0020], [1000000, 0.0018]]}
COST_GRID_BPS = [0, 5, 10, 20, 40, 62, 100]
ACCOUNTS = [1000, 10000]
BOOT_REPS, BOOT_SEED = 10000, 8008
C1_MIN_TRADES, C1_MIN_COMPANIES, C1_MIN_MONTHS, HALF_MIN, TOP_DROP, ISSUER_MIN_REST = 15, 5, 6, 5, 3, 5
SOL_HEADER = 'hour_start_unix,open,high,low,close,volume'
BTC_LIMITS = {'reads': 6, 'total_bytes': 2000000, 'body_bytes': 400000, 'seconds': 120.0, 'spacing_s': 1.1}
BTC_REQUESTS_CANONICAL_SHA256 = 'f15a83a6ab1a89a24078ca5b6a4b0878a14e7dc6fb6edfa6d4b7946693194697'
CLOCK_TOL_S = 1.0
SUPPORTED = 'PROVISIONALLY SUPPORTED (EXPLORATORY ASSOCIATION SCREEN; assumed lag; not alpha)'
QUALIFICATION = ('Exploratory association screen 008-O. Events are phrase-matched Item 3.02 8-Ks in the current EDGAR full-text index. Each was '
                 'accepted in the regular window under every candidate reading of acceptanceDateTime (008-M v1.4). Public availability is '
                 'ASSUMED at the latest candidate acceptance + 90 min: no per-accession dissemination time exists. Item 3.02 can report '
                 'a conditional agreement, and the phrase may be unrelated to the issuance. Closing, cash proceeds, SOL allocation, '
                 'purchases, venue and size are unverified, so this is not a test of mandate-driven market buying. Comparators are '
                 'as-of same-issuer non-3.02 phrase-matched 8-Ks on days with no resolved primary in the preceding 14 days. That '
                 'confines them to quiet periods, so C5 is a weaker control for attention if attention clusters around raises; their '
                 'holds can still overlap later primaries, and unresolved primaries never block a comparator day. C5 compares raw '
                 '14-day returns, not momentum-adjusted excess. Comparators cannot separate attention from capital. Reading-dependent, '
                 'adjusted, late, missing and out-of-coverage filings are excluded. Their counts are reported, and they may differ '
                 'systematically. The traded set is not an as-of sample: the EFTS index, item lists and filing dates are current-vintage, '
                 'and whether a filing lies inside one recent-submissions response depends on how many filings its issuer made later. '
                 'The same coverage decides whether a primary is known, so later filings can remove the timing sources or the '
                 'same-issuer roles of other rows; 008-M v1.4 gates the whole stage when co-registrant bodies disagree, so that '
                 'can only fail closed, and a primary outside its own coverage is never traded and blocks no comparator day. '
                 'SOL and BTC prices were exposed in protocols 001-007a, and this is one of several screened '
                 'hypotheses. Any positive result is therefore provisional: it needs a separately frozen, genuinely unused later '
                 'window with decision-time evidence, plus executable fee, fill, size, latency and adverse-selection checks, before '
                 'an edge can be claimed. Non-overlapping trades are not proven independent. Momentum controls do not prove reverse '
                 'causality is absorbed. A positive arithmetic mean does not guarantee compounded wealth growth. Closes are '
                 'last-trade proxies.')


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
    # A2 008-M v1.4 metadata stage: frozen code and plan pinned through its sha256 list; outputs and capture record must exist
    p, md = [], cfg['metadata']
    lp = os.path.join(root, md['sha256_list_path'])
    if not os.path.isfile(lp):
        p.append('008-M v1.4 sha256 list missing')
    else:
        h = sha_file(lp)
        digests[md['sha256_list_path']] = h
        if h != md['sha256_list_sha256']:
            p.append('008-M v1.4 sha256 list differs from the pin')
        else:
            listed = {}
            for ln in open(lp).read().splitlines():
                parts = ln.split('  ', 1)
                if len(parts) == 2:
                    listed[parts[1]] = parts[0]
            vdir = os.path.dirname(md['sha256_list_path'])
            iname = os.path.basename(md['inputs_path'])
            if os.path.dirname(md['inputs_path']) != vdir or listed.get(iname) != md['inputs_sha256']:
                p.append('008-M v1.4 inputs pin is not the inputs entry of the pinned sha256 list')
            for nm, fixed in (('p008m.py', P008M_SHA256), (md['plan_name'], PLAN_SHA256), (iname, md['inputs_sha256']),
                              ('capture_008m.py', CAPTURE_SHA256), (RUNNER_NAME, RUNNER_SHA256)):
                fp = os.path.join(root, vdir, nm)
                if not os.path.isfile(fp) or sha_file(fp) != listed.get(nm) or listed.get(nm) != fixed:
                    p.append('008-M v1.4 %s missing or differs from its frozen sha256' % nm)
                else:
                    digests[vdir + '/' + nm] = fixed
        for nm in ('metadata-008M.json', 'accessions-008M.csv'):
            fp = os.path.join(root, md['metadata_dir'], nm)
            if not os.path.isfile(fp):
                p.append('008-M v1.4 output %s missing: the metadata stage has not produced accepted outputs' % nm)
            else:
                digests[md['metadata_dir'] + '/' + nm] = sha_file(fp)
        cr = os.path.join(root, md['capture_record_path'])
        if not os.path.isfile(cr):
            p.append('008-M v1.4 capture record missing: the stage was not captured by run_008m_v14.py')
        else:
            digests[md['capture_record_path']] = sha_file(cr)
    g['A2_metadata_008M'] = {'pass': not p, 'problems': p}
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


def metadata_events(root, cfg, out_dir, problems, gate):
    """Re-run the frozen 008-M v1.4 validator on the captured runs. Its outputs must reproduce the stored ones exactly, the stored
    metadata must match its own canonical digest, and every file in the capture record must still match. Then take primaries and
    comparators from its accession table. Every exclusion is counted (no outcome is involved)."""
    md = cfg['metadata']
    mdir = os.path.join(root, md['metadata_dir'])
    try:
        stored = json.load(open(os.path.join(mdir, 'metadata-008M.json')))
    except ValueError as err:
        problems.append('stored metadata JSON unreadable: %s' % err)
        return None
    if not isinstance(stored, dict) or stored.get('protocol') != META_PROTOCOL or stored.get('version') != META_VERSION \
            or stored.get('command') != 'metadata':
        problems.append('stored metadata is not a p008m-1.4 metadata output')
        return None
    body = {k: v for k, v in stored.items() if k not in ('runtime', 'results_canonical_sha256')}
    if sha_text(canonical(body)) != stored.get('results_canonical_sha256'):
        problems.append('stored metadata does not match its own canonical digest: a field was edited after it was written')
        return None
    try:
        rec = json.load(open(os.path.join(root, md['capture_record_path'])))
        listed = rec['files_sha256']
        tools = {'p008m.py': P008M_SHA256, 'capture_008m.py': CAPTURE_SHA256, RUNNER_NAME: RUNNER_SHA256}
        if rec.get('protocol') != META_RECORD or rec.get('stopped_at') != 'metadata' or rec.get('tools_sha256') != tools \
                or rec.get('sha256_list') != md['sha256_list_sha256']:
            problems.append('capture record does not name the pinned 008-M v1.4 list and the frozen tools, or did not stop at the metadata step')
            return None
        bad = sorted(rel for rel, h in listed.items() if not os.path.isfile(os.path.join(root, rel)) or sha_file(os.path.join(root, rel)) != h)
        need = [md['metadata_dir'] + '/metadata-008M.json', md['metadata_dir'] + '/accessions-008M.csv']
        if bad or any(n not in listed for n in need) or rec.get('metadata_results_canonical_sha256') != stored.get('results_canonical_sha256'):
            problems.append('capture record does not match the current files (%d differ or are missing)' % len(bad))
            return None
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as err:
        problems.append('capture record unreadable: %s: %s' % (type(err).__name__, str(err)[:120]))
        return None
    if stored.get('inputs_sha256') != md['inputs_sha256']:
        problems.append('stored metadata was produced from a different inputs file')
        return None
    if stored.get('status') != META_ACCEPTED:
        gate.append('008-M v1.4 metadata status is %s, not %s: no tradable event set' % (stored.get('status'), META_ACCEPTED))
        return None
    vdir = os.path.dirname(md['sha256_list_path'])
    rd = os.path.join(out_dir, 'metadata-recheck')
    cfg11_path = os.path.join(root, md['inputs_path'])
    try:
        sys.dont_write_bytecode = True                 # never write a cache into the frozen 008-M directory
        spec = importlib.util.spec_from_file_location('p008m_frozen_v14', os.path.join(root, vdir, 'p008m.py'))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        os.makedirs(rd)
        st = mod.cmd_metadata(root, json.load(open(cfg11_path)), cfg11_path, rd)
    except Exception as err:                           # the frozen validator itself failed: nothing is trusted
        problems.append('frozen 008-M v1.4 validator failed on the captured runs: %s: %s' % (type(err).__name__, str(err)[:200]))
        return None
    stored_csv_path, again_csv_path = os.path.join(mdir, 'accessions-008M.csv'), os.path.join(rd, 'accessions-008M.csv')
    csv_stored = open(stored_csv_path, 'rb').read()
    csv_again = open(again_csv_path, 'rb').read() if os.path.isfile(again_csv_path) else None
    if st.get('status') != stored['status'] or st.get('results_canonical_sha256') != stored.get('results_canonical_sha256') \
            or csv_again != csv_stored:
        problems.append('stored 008-M metadata outputs are not reproduced by the frozen validator on the captured runs')
        return None
    try:
        lines = csv_stored.decode('utf-8').split('\n')
    except UnicodeDecodeError:
        problems.append('accession table is not UTF-8')
        return None
    if lines[-1] != '' or tuple(lines[0].split(',')) != META_CSV_COLS:
        problems.append('accession table header or line ending differs from the frozen 008-M v1.4 format')
        return None
    prim, comp = [], []
    excl = {'primary_not_traded_by_availability': {}, 'comparator_same_issuer_not_eligible': {}, 'comparator_other_issuer_untimed': 0}
    parent = {}

    def find(c):
        while parent.setdefault(c, c) != c:
            parent[c] = parent[parent[c]]
            c = parent[c]
        return c
    for ln in lines[1:-1]:                              # issuers: connected components of filer CIKs over the whole table
        parts = ln.split(',')
        if len(parts) == len(META_CSV_COLS):
            cs = [c for c in dict(zip(META_CSV_COLS, parts))['ciks'].split(';') if c]
            for c in cs[1:]:
                a_, b_ = find(cs[0]), find(c)
                if a_ != b_:
                    parent[max(a_, b_)] = min(a_, b_)
    for ln in lines[1:-1]:
        parts = ln.split(',')
        if len(parts) != len(META_CSV_COLS):
            problems.append('accession table row with %d fields (expected %d)' % (len(parts), len(META_CSV_COLS)))
            continue
        r = dict(zip(META_CSV_COLS, parts))
        if r['role'] == ROLE_P:
            if r['availability'] != A_REG:
                k = r['availability']
                excl['primary_not_traded_by_availability'][k] = excl['primary_not_traded_by_availability'].get(k, 0) + 1
                continue
            dst = prim
        elif r['role'] == ROLE_CS:
            if r['asof_comparator'] != Q_ELIG:
                k = r['asof_comparator'] or r['availability']
                excl['comparator_same_issuer_not_eligible'][k] = excl['comparator_same_issuer_not_eligible'].get(k, 0) + 1
                continue
            dst = comp
        elif r['role'] == ROLE_CO:
            excl['comparator_other_issuer_untimed'] += 1
            continue
        else:
            problems.append('accession %s: unknown role %r' % (r['adsh'], r['role']))
            continue
        dd = r['decision_utc']
        try:
            ok_dec = (re.fullmatch(r'\d{4}-\d{2}-\d{2}T00:00:00Z', dd) is not None and day_key(dd[:10]) == day_key(r['file_date']) + DAY
                      and r['entry_proxy_close_utc'] == dd[:10] + 'T01:00:00Z' and r['availability'] == A_REG
                      and r['public_availability'] == 'ASSUMED_LAG_UNVERIFIED')
        except ValueError:
            ok_dec = False
        if not ok_dec:
            problems.append('accession %s: decision_utc / entry proxy / availability are not the 008-M v1.4 regular-window mapping' % r['adsh'])
            continue
        if not EV0 <= day_key(dd[:10]) <= kday(I_L):
            problems.append('accession %s: decision day outside the evaluation window' % r['adsh'])
            continue
        ciks = tuple(r['ciks'].split(';'))
        if not ciks or any(re.fullmatch(r'\d{10}', c) is None for c in ciks) or list(ciks) != sorted(set(ciks)):
            problems.append('accession %s: filer CIKs are not sorted 10-digit identifiers' % r['adsh'])
            continue
        if not r['documents'].isdigit():
            problems.append('accession %s: matched-document count is not an integer' % r['adsh'])
            continue
        dst.append({'adsh': r['adsh'], 'file_date': r['file_date'], 'decision_day': dd[:10], 'ciks': ciks, 'issuer': find(ciks[0]),
                    'items': tuple(r['items'].split(';')), 'documents': int(r['documents']), 'primary': dst is prim})
    return {'primary': prim, 'comparator': comp, 'excluded': excl, 'stored_status': stored['status'],
            'stored_results_canonical_sha256': stored['results_canonical_sha256'], 'denominators': st.get('denominators'),
            'counts': st.get('counts'),
            'capture_record': {'utc': rec.get('utc'), 'sha256': sha_file(os.path.join(root, md['capture_record_path'])), 'files': len(listed),
                               'stopped_at': rec.get('stopped_at'), 'sha256_list': rec.get('sha256_list')}}


def build_table(sol_close, btc_close, events):
    n = NZ + 1
    T = {'E': [None] * n, 'F': [None] * n, 'B': [None] * n, 'prim': [[] for _ in range(n)], 'plac': [[] for _ in range(n)]}
    for i in range(n):
        key = kday(i)
        T['E'][i] = sol_close.get(key)
        T['F'][i] = sol_close.get(key + 23 * HOUR)
        T['B'][i] = btc_close.get(key)
    for f in sorted(events['primary'] + events['comparator'], key=lambda x: x['adsh']):
        i = (day_key(f['decision_day']) - J0) // DAY               # decision_utc from 008-M v1.4 (00:00 UTC)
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
    """Month-cluster bootstrap of mean(primary) - mean(comparator) with the same month draws; replicates lacking either side are dropped."""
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
         'C5_beats_asof_same_issuer_comparator': tri(ok['primary'] and ok['comparator'], lambda: S['minus_comparator'] > 0 and S['ci_minus_comparator']['lo95'] is not None and S['ci_minus_comparator']['lo95'] > 0),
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
    sig = {'primary': [0] * n, 'comparator': [0] * n}
    for i in range(I_E0, I_L + 1):
        if D['vf'][i]:
            sig['primary'][i] = int(bool(T['prim'][i]))
            # comparator days: an eligible comparator decides at T and no resolved primary decided in (T - 14 days, T]
            sig['comparator'][i] = int(bool(T['plac'][i]) and not any(T['prim'][j] for j in range(i - HOLD + 1, i + 1)))
    rules = {name: schedule(sig[name]) for name in ('primary', 'comparator')}  # fixed before any label exists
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
    comp = {i: sorted({f['issuer'] for f in T['prim'][i]}) for i in P}         # issuer = CIK component, keyed by its smallest CIK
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
         'events_note': 'non-overlapping scheduled trades; not proven independent (filings cluster in time and by issuer)'}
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
    Q = rules['comparator']['scheduled']
    un_q = [{'decision_day': iso_day(kday(i)), 'missing': mf} for i in Q for mf in [missing_fixes(T, i, 0, HOLD)] if mf]
    ok['comparator'] = len(Q) >= COMPARATOR_MIN and not un_q  # fewer than 10 comparator trades (or any unresolved) leaves C5 unresolved
    S['comparator'] = {'n_scheduled': len(Q), 'unresolved': un_q, 'signal_days_eval': rules['comparator']['signal_days'],
                       'mean_r': mean([D['r'][i] for i in Q]) if Q and not un_q else None,
                       'mean_e': mean([D['r'][i] - yhat[i] for i in Q]) if Q and not un_q and all(i in yhat for i in Q) else None,
                       'rule': ('008-M v1.4 ELIGIBLE_ASOF same-issuer non-3.02 phrase-matched 8-Ks deciding on days with no resolved '
                                'primary decision in the preceding 14 days (that day included); C5 needs >= 10 scheduled, all resolved; '
                                'cannot separate attention from capital; no unresolved primary (reading-dependent, adjusted, late, '
                                'outside hours, missing, outside coverage, not found, not fetched, conflict) blocks a comparator day, and a '
                                'comparator hold can overlap later primaries; C5 compares raw 14-day r')}
    if ok['primary'] and ok['comparator']:
        qv = [D['r'][i] for i in Q]
        S['minus_comparator'] = S['mean_r'] - mean(qv)
        S['ci_minus_comparator'] = boot_diff(pm, [D['r'][i] for i in P], [month_of(kday(i)) for i in Q], qv, months, draws)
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
            'comparator': ([(i, i + HOLD) for i in Q], not un_q),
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


def events_csv(events):
    cols = ['adsh', 'file_date', 'decision_day', 'class', 'ciks', 'issuer', 'items', 'documents_matched']
    out = [','.join(cols)]
    for f in sorted(events['primary'] + events['comparator'], key=lambda x: (x['decision_day'], x['adsh'])):
        out.append(','.join([f['adsh'], f['file_date'], f['decision_day'], 'primary' if f['primary'] else 'comparator', '|'.join(f['ciks']),
                             f['issuer'], '|'.join(f['items']), str(f['documents'])]))
    return '\n'.join(out) + '\n'


def table_csv(T):
    cols = ['day', 'key', 'sol_E_close_0000', 'sol_F_close_2300', 'btc_close_day', 'primary_filings_deciding_today', 'comparator_filings_deciding_today']
    out = [','.join(cols)]
    for i in range(NZ + 1):
        out.append(','.join([iso_day(kday(i)), str(kday(i)), fnum(T['E'][i]), fnum(T['F'][i]), fnum(T['B'][i]),
                             '|'.join(f['adsh'] for f in T['prim'][i]), '|'.join(f['adsh'] for f in T['plac'][i])]))
    return '\n'.join(out) + '\n'


def decisions_csv(D, rows):
    cols = ['day', 'phase', 'decision_utc', 'feature_obs_utc', 'sol_mom7', 'btc_mom7', 'feature_valid', 'sig_primary', 'sig_comparator',
            'sched_primary', 'sched_comparator', 'entry_utc', 'exit_utc', 'label_mature_utc', 'r14', 'delay_entry_utc', 'delay_exit_utc', 'r14_delay',
            'ols_rows', 'yhat_status', 'yhat', 'e']
    sch = {nm: set(rows['rules'][nm]['scheduled']) for nm in ('primary', 'comparator')}
    out = [','.join(cols)]
    for i in range(I_F0, I_L + 1):
        ph = 'eval' if i >= I_E0 else 'history'
        y = rows['yhat'].get(i)
        e = None if (y is None or D['r'][i] is None) else D['r'][i] - y
        st = '' if ph != 'eval' else ('defined' if y is not None else rows['why'].get(i, 'undefined'))
        out.append(','.join([iso_day(kday(i)), ph, iso_t(kday(i)), '%s/%s' % (iso_t(kday(i - WIN)), iso_t(kday(i))), fnum(D['m'][i]), fnum(D['b'][i]),
                             str(D['vf'][i]), str(rows['sig']['primary'][i]), str(rows['sig']['comparator'][i]),
                             str(int(i in sch['primary'])), str(int(i in sch['comparator'])),
                             iso_t(kday(i) + HOUR), iso_t(kday(i + HOLD) + HOUR), iso_t(kday(i + HOLD) + HOUR), fnum(D['r'][i]),
                             iso_t(kday(i + DELAY) + HOUR), iso_t(kday(i + DELAY + HOLD) + HOUR), fnum(D['rd'][i]),
                             '' if i not in rows['nrows'] else str(rows['nrows'][i]), st, fnum(y), fnum(e)]))
    return '\n'.join(out) + '\n'


def trades_csv(T, D, rows):
    cols = ['strategy', 'decision_day', 'status', 'delay_status', 'trigger_ciks', 'trigger_adsh', 'entry_utc', 'entry_price', 'exit_utc', 'exit_price',
            'r14', 'yhat', 'e', 'month', 'delay_entry_price', 'delay_exit_price', 'r14_delay']
    out = [','.join(cols)]
    for name, src in (('primary', 'prim'), ('comparator', 'plac')):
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
            'decision_instant': ('T = decision_utc from 008-M v1.4: 00:00:00 UTC on the acceptance date + 1 for reading-robust regular-window '
                                 'acceptances; ASSUMED public availability = latest candidate acceptance + 90 min, at or before T (unverified)'),
            'features_observed': 'SOL close of candle T-1 23:00 and T-8 23:00; BTC daily close of days T-1 and T-8 (observed by T 00:00)',
            'entry': 'close of SOL candle T 00:00 (observed T 01:00)', 'exit': 'close of SOL candle T+14 00:00 (observed T+14 01:00) = label maturity',
            'delayed_entry': 'entry T+1 01:00, exit T+15 01:00 (same scheduled decisions)',
            'schedule': 'when flat and a primary filing decides at T, a trade is scheduled; next decision T+14 whether or not its prices exist',
            'comparator_days': 'an ELIGIBLE_ASOF comparator decides at T and no resolved primary decided in (T-14 days, T]; scheduled like primaries'}


def main():
    a = sys.argv[1:]
    if len(a) != 6 or a[0] != '--data-root' or a[2] != '--inputs' or a[4] != '--out':
        raise SystemExit(__doc__)
    root, cfg_path, out = a[1], a[3], a[5]
    os.makedirs(out, exist_ok=False)
    started = datetime.datetime.now(UTC).isoformat()
    cfg = json.load(open(cfg_path))
    res = {'protocol': '008O v1.2', 'version': VERSION, 'code_sha256': sha_file(os.path.abspath(__file__)), 'inputs_config_sha256': sha_file(cfg_path),
           'calendar': calendar(), 'qualification': QUALIFICATION, 'query': QUERY,
           'event_rule': ('primary = 008-M v1.4 PRIMARY_PROXY_3_02 with availability REGULAR_WINDOW_READING_ROBUST_ASSUMED_LAG; comparator = '
                          'COMPARATOR_SAME_ISSUER_CANDIDATE with asof ELIGIBLE_ASOF; both decided at their decision_utc')}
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
                                                              'implementation': platform.python_implementation(),
                                                              'argv': [os.path.basename(x) for x in sys.argv],
                                                              'excluded_from_digests': True}, indent=1) + '\n')
        print(json.dumps({'decision': decision, 'results_canonical_sha256': res['results_canonical_sha256'], 'outputs_sha256': outs}, sort_keys=True))

    if not gates['pass']:
        return finish('DATA GATE')
    mprob, gate, prob = [], [], []
    events = metadata_events(root, cfg, out, mprob, gate)
    gB = {'B0_metadata_reproduced_and_accepted': {'pass': not gate and not mprob and events is not None, 'data_gate': gate,
                                                  'problems': mprob[:50], 'n_problems': len(mprob)}}
    res['gates']['B'] = gB
    if gate:
        return finish('DATA GATE')
    if mprob or events is None:
        return finish('MEASUREMENT GATE')
    sol_close, sol_rows = parse_sol(os.path.join(root, cfg['sol']['path']), prob)
    btc_close, btc_report = parse_btc(root, cfg['btc']['run_dir'], info['btc_requests'], prob)
    gB.update({'B1_schema_parse': {'pass': not prob, 'problems': prob[:50], 'n_problems': len(prob), 'sol_hours': len(sol_close),
                                   'sol_rows': sol_rows, 'btc_included_days': len(btc_close)},
               'btc_boundary_report': btc_report})
    gB['event_counts'] = {'primary_candidates': len(events['primary']), 'primary_issuers': len({f['issuer'] for f in events['primary']}),
                          'comparator_candidates': len(events['comparator']), 'excluded': events['excluded'],
                          'metadata_status': events['stored_status'], 'metadata_results_canonical_sha256': events['stored_results_canonical_sha256'],
                          'metadata_counts': events['counts'], 'metadata_denominators': events['denominators'],
                          'capture_record': events['capture_record']}
    if prob:
        return finish('MEASUREMENT GATE')
    outs['events.csv'] = write(os.path.join(out, 'events.csv'), events_csv(events))
    T = build_table(sol_close, btc_close, events)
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
