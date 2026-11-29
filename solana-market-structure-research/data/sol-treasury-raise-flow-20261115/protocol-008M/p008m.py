#!/usr/bin/env python3
"""Protocol 008-M: metadata-only source/measurement repair of protocol 008 (SOL-treasury Item 3.02 8-K filings).

Reads no price and computes no feature, threshold, coefficient, return or PnL. It validates root's bounded EDGAR metadata
capture and writes either an exact Phase-2 request plan, a per-accession metadata table with explicit availability classes,
or a precise DATA GATE.

  Phase 1  EDGAR full-text search (efts.sec.gov, the observed public backend of the EDGAR full-text search page; not a
           documented API): the 20 frozen protocol-008 page requests for '"Solana treasury" OR "SOL treasury"',
           forms=8-K, 2025-01-01..2026-10-29. Search health (timed_out, shards) is checked before any total is accepted.
  Phase 2  data.sec.gov submissions JSON (documented SEC API): one GET per distinct primary CIK, derived deterministically
           from the accepted Phase-1 bodies. Phase 1 + Phase 2 together: <= 20 GETs, 5 MB, 120 s, >= 1.1 s between starts,
           no retries or redirects.

Acceptance time is evidence that a filing existed in EDGAR; it is not a dissemination time. No source used here gives a
per-accession public-dissemination time, so verified point-in-time availability stays DATA GATED. Rows accepted 06:00-17:30 ET
on an EDGAR business day with a consistent filing date get an ASSUMED (unverified) lag; every other row is UNRESOLVED.

usage:
  python -B -I p008m.py plan2          --data-root DATA_ROOT --inputs protocol-008M-inputs.json --out NEW_DIR
  python -B -I p008m.py metadata       --data-root DATA_ROOT --inputs protocol-008M-inputs.json --out NEW_DIR
  python -B -I p008m.py calendar-check --out NEW_DIR
"""
import datetime
import hashlib
import json
import os
import platform
import re
import sys

VERSION = 'p008m-1.0'
PROTOCOL = '008M'
UTC = datetime.timezone.utc
TD = datetime.timedelta

# ---------------- frozen design (protocol-008M.md) ----------------
QUERY = '"Solana treasury" OR "SOL treasury"'
FILE_MIN, FILE_MAX = '2025-01-01', '2026-10-29'
PRIMARY_ITEM = re.compile(r'^(item\s*)?3\.02$', re.IGNORECASE)
PAGE_SIZE, PHASE1_PAGES = 100, 20
PHASE1_STOP_TOTAL = 1900            # a page-0 total above this needs >= 20 pages: Phase 1 alone would exhaust the combined budget
PHASE1_REQUESTS_CANONICAL_SHA256 = '93175148d9231b8bdd1e19e9a98d2d67df6ca59b50529f38036509235df036ed'   # the 20 requests of 008
BUDGET = {'reads': 20, 'total_bytes': 5000000, 'body_bytes': 600000, 'seconds': 120.0, 'spacing_s': 1.1}
CLOCK_TOL_S = 1.0
EFTS_URL_PREFIX = 'https://efts.sec.gov/LATEST/search-index?'
SUBM_URL = 'https://data.sec.gov/submissions/CIK%s.json'
SUBM_URL_RE = re.compile(r'^https://data\.sec\.gov/submissions/CIK(\d{10})\.json$')
DOC_URL_RULE = 'https://www.sec.gov/Archives/edgar/data/{int(cik)}/{adsh without dashes}/{document name after the colon in the EFTS _id}'
FILES_NAME_RE = re.compile(r'^CIK\d{10}-submissions-\d{3}\.json$')
CUTOFF = datetime.time(17, 30, 0)                       # Reg S-T Rule 13(a)(2): transmission COMMENCING on or before 5:30 p.m. ET
OPEN_T, CLOSE_T = datetime.time(6, 0, 0), datetime.time(22, 0, 59, 999999)   # EDGAR acceptance hours 6 a.m.-10 p.m. ET (+59 s)
ASSUMED_LAG_S = 5400                                    # ASSUMED dissemination lag after acceptance (unverified)
ENTRY_PROXY_S = 3600                                    # fill proxy: close of the 00:00-01:00 UTC candle, 1 h after the decision
TZ_TEST = {'since': '2024-01-01', 'until': '2026-12-31', 'min_rows': 50, 'inside_min_pct': 99, 'margin_rows': 5,
           'margin_pct': 2, 'consistency_rows': 20, 'consistency_min_pct': 98}      # integer percentages: exact comparisons
CAL_FORMS = frozenset(['8-K', '8-K/A', '10-K', '10-K/A', '10-Q', '10-Q/A', '3', '4', '5', '3/A', '4/A', '5/A', 'S-1', 'S-1/A',
                       'S-3', 'S-3/A', 'S-8', '424B1', '424B2', '424B3', '424B4', '424B5', '424B7', 'DEF 14A', 'DEFA14A',
                       'PRE 14A', 'SC 13D', 'SC 13D/A', 'SC 13G', 'SC 13G/A', 'SCHEDULE 13D', 'SCHEDULE 13D/A', 'SCHEDULE 13G',
                       'SCHEDULE 13G/A', '6-K', '20-F', '40-F', '144'])
FEDERAL_HOLIDAYS = ('2024-01-01', '2024-01-15', '2024-02-19', '2024-05-27', '2024-06-19', '2024-07-04', '2024-09-02', '2024-10-14',
                    '2024-11-11', '2024-11-28', '2024-12-25',
                    '2025-01-01', '2025-01-20', '2025-02-17', '2025-05-26', '2025-06-19', '2025-07-04', '2025-09-01', '2025-10-13',
                    '2025-11-11', '2025-11-27', '2025-12-25',
                    '2026-01-01', '2026-01-19', '2026-02-16', '2026-05-25', '2026-06-19', '2026-07-03', '2026-09-07', '2026-10-12',
                    '2026-11-11', '2026-11-26', '2026-12-25')
EDGAR_CLOSURES = ('2025-01-09', '2025-12-24', '2025-12-26')   # SEC notices: EDGAR closed, no filings accepted
NON_BUSINESS = frozenset(FEDERAL_HOLIDAYS + EDGAR_CLOSURES)

ROLE_P, ROLE_CS, ROLE_CO = 'PRIMARY_PROXY_3_02', 'COMPARATOR_SAME_ISSUER_CANDIDATE', 'COMPARATOR_OTHER_ISSUER_UNTIMED'
LABEL_P, LABEL_C = 'PHRASE_MATCHED_ITEM_3_02_8K', 'PHRASE_MATCHED_NON_3_02_8K'
EVENT_CLASS = 'UNVERIFIED_DATA_GATED'
A_REG = 'REGULAR_WINDOW_ASSUMED_LAG'
A_LATE = 'UNRESOLVED_AFTER_1730_DISSEMINATION_AMBIGUOUS'
A_ADJ = 'UNRESOLVED_FILING_DATE_ADJUSTED_OR_INCONSISTENT'
A_HOURS = 'UNRESOLVED_OUTSIDE_EDGAR_HOURS'
A_MISS = 'UNRESOLVED_MISSING_ACCEPTANCE'
A_OLD = 'UNRESOLVED_NOT_IN_RECENT'
A_NF = 'UNRESOLVED_NOT_FOUND'
A_NFETCH = 'UNRESOLVED_NOT_FETCHED'
A_CONFLICT = 'UNRESOLVED_SOURCE_CONFLICT'
A_FORM = 'UNRESOLVED_FORM_MISMATCH'
A_DATE = 'UNRESOLVED_SOURCE_DATE_MISMATCH'
A_ITEMS = 'UNRESOLVED_ITEMS_MISMATCH'
A_UNTIMED = 'NOT_TIMED_OUT_OF_PHASE2_SCOPE'
Q_ELIG, Q_INELIG, Q_UNRES = 'ELIGIBLE_ASOF', 'INELIGIBLE_NO_EARLIER_RESOLVED_PRIMARY', 'UNRESOLVED_AVAILABILITY'
H_ET, H_UTC = 'ET_LOCAL_DIGITS', 'TRUE_UTC'

PERMANENT_GATES = {
    'verified_pit_public_availability': {
        'status': 'DATA_GATED',
        'reason': ('No source in this plan gives a per-accession public-dissemination time: EFTS has none; the submissions API gives '
                   'acceptanceDateTime and filingDate only. Acceptance, dissemination, EFTS indexing and current-vintage '
                   'corrections/removals stay distinct; acceptance is not treated as dissemination.')},
    'tradable_mechanism': {
        'status': 'DATA_GATED',
        'reason': ('Mandate-driven open-market SOL buying is not observable from filing metadata: closing, cash proceeds, SOL '
                   'allocation, venue, size and the absence of a speed race are hypotheses.')},
}
SCOPE = {
    'enumeration': ('Completeness of the frozen literal query in the EFTS index on the capture date only: not all SOL-treasury '
                    'financings, not historical searchability, not filings later removed or corrected (current vintage).'),
    'efts': 'Observed public-search backend of the EDGAR full-text search page; not a guaranteed or documented schema.',
    'events': ('PHRASE_MATCHED_ITEM_3_02_8K: form 8-K listing Item 3.02 with a document matching the phrase anywhere (8-K body or '
               'any exhibit). Item 3.02 can report a conditional enforceable agreement, not only a closing; the phrase may be '
               'unrelated to that issuance. Not verified closed cash, SOL allocation or market purchases.'),
    'comparator': ('Same-issuer as-of comparator: later non-3.02 phrase-matched 8-Ks of an issuer that already had a resolved primary '
                   'with an earlier decision. Comparators of other issuers are counted, not timed. Neither separates attention '
                   'from capital causally.'),
    'timing': ('REGULAR_WINDOW_ASSUMED_LAG rows only: acceptance 06:00:00-17:30:00 ET on an EDGAR business day with filing date '
               'equal to the acceptance date; ASSUMED public availability <= 90 min after acceptance (unverified); decision = '
               'next 00:00 UTC at or after acceptance + 90 min; entry proxy = close of the 00:00-01:00 UTC candle (1 h later).'),
}


# ---------------- small helpers ----------------
def sha_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def sha_text(s):
    return hashlib.sha256(s.encode()).hexdigest()


def canonical(o):
    return json.dumps(o, sort_keys=True, separators=(',', ':'), allow_nan=False, ensure_ascii=True)


def _reject_constant(name):
    raise ValueError('non-finite JSON constant ' + name)


def _is_int(x):
    return isinstance(x, int) and not isinstance(x, bool)


def _is_num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def load_json_bytes(raw):
    return json.loads(raw.decode('utf-8'), parse_constant=_reject_constant)


def read_ndjson(path):
    with open(path, 'rb') as f:
        return [json.loads(line) for line in f.read().decode('utf-8').splitlines() if line.strip()]


def parse_utc(s):
    v = datetime.datetime.fromisoformat(str(s).replace('Z', '+00:00'))
    if v.tzinfo is None:
        raise ValueError('naive timestamp')
    return v.astimezone(UTC)


def iso_z(dt):
    return dt.astimezone(UTC).strftime('%Y-%m-%dT%H:%M:%SZ') if dt.microsecond == 0 else dt.astimezone(UTC).isoformat().replace('+00:00', 'Z')


def iso_local(dt):
    return dt.strftime('%Y-%m-%dT%H:%M:%S') + ('' if dt.microsecond == 0 else '.%06d' % dt.microsecond)


def parse_day(s):
    if not (isinstance(s, str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}', s)):
        raise ValueError('bad date')
    return datetime.datetime.strptime(s, '%Y-%m-%d').date()


def norm_cik(c):
    return c.zfill(10) if isinstance(c, str) and re.fullmatch(r'\d{1,10}', c) else None


def norm_item(x):
    return re.sub(r'^item\s*', '', x.strip().lower())


# ---------------- Eastern time (US rule since 2007) and the EDGAR business-day calendar ----------------
def nth_sunday(y, m, n):
    d = datetime.date(y, m, 1)
    return d + TD(days=(6 - d.weekday()) % 7 + 7 * (n - 1))


def dst_utc_bounds(y):
    s, e = nth_sunday(y, 3, 2), nth_sunday(y, 11, 1)
    return (datetime.datetime(s.year, s.month, s.day, 7, tzinfo=UTC),     # 02:00 EST
            datetime.datetime(e.year, e.month, e.day, 6, tzinfo=UTC))     # 02:00 EDT


def et_offset_h(dt_utc):
    s, e = dst_utc_bounds(dt_utc.year)
    return -4 if s <= dt_utc < e else -5


def utc_to_et(dt_utc):
    return (dt_utc + TD(hours=et_offset_h(dt_utc))).replace(tzinfo=None)


def et_to_utc(local):
    """Naive ET wall time -> aware UTC. Repeated fall-back hour: first (EDT) reading; skipped spring hour: EST reading."""
    for off in (-4, -5):
        u = (local - TD(hours=off)).replace(tzinfo=UTC)
        if et_offset_h(u) == off:
            return u
    return (local + TD(hours=5)).replace(tzinfo=UTC)


def is_business_day(d):
    return d.weekday() < 5 and d.isoformat() not in NON_BUSINESS


def next_business_day(d):
    d = d + TD(days=1)
    while not is_business_day(d):
        d = d + TD(days=1)
    return d


def decision_for(acceptance_utc):
    avail = acceptance_utc + TD(seconds=ASSUMED_LAG_S)
    day0 = datetime.datetime(avail.year, avail.month, avail.day, tzinfo=UTC)
    dec = day0 if avail == day0 else day0 + TD(days=1)
    return avail, dec, dec + TD(seconds=ENTRY_PROXY_S)


# ---------------- stage A: provenance (no value parsed) ----------------
def check_receipt(rec, index, rid, url, bdir, problems, ua, tag):
    def bad(msg):
        problems.append('%s: %s' % (tag, msg))
    want = {'index': index, 'id': rid, 'url': url, 'status': 200, 'response_url': url, 'eof': True, 'error': None,
            'json_parse_success': True, 'body_file': 'raw/%02d.body' % index}
    for key, val in want.items():
        if key not in rec or rec[key] != val or type(rec[key]) is not type(val):
            bad('receipt field %s != %r' % (key, val))
    if rec.get('method', 'GET') != 'GET':
        bad('method is not GET')
    if rec.get('user_agent_declared') is not True:
        ua.append('%s: receipt lacks user_agent_declared=true (root-supplied declared SEC User-Agent not attested)' % tag)
    path = os.path.join(bdir, 'raw', '%02d.body' % index)
    if not os.path.isfile(path):
        bad('body file missing')
        return None
    size, sha = os.path.getsize(path), sha_file(path)
    if not (rec.get('bytes') == rec.get('saved_bytes') == size):
        bad('bytes/saved_bytes/file size disagree')
    if rec.get('raw_response_sha256') != sha:
        bad('body sha256 != receipt raw_response_sha256')
    return sha, size


def check_times(recs, problems, tag):
    prev, first = None, None
    for rec in recs:
        try:
            ts, tr = parse_utc(rec.get('send_utc')), parse_utc(rec.get('recv_utc'))
            sm, rm = rec.get('send_mono'), rec.get('recv_mono')
            if not (_is_num(sm) and _is_num(rm)):
                raise ValueError('monotonic times missing')
        except (TypeError, ValueError) as err:
            problems.append('%s %s: times unusable (%s)' % (tag, rec.get('id'), err))
            return None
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
                if not gap >= BUDGET['spacing_s'] - 1e-9:
                    problems.append('%s %s: start spacing %.4f s < %.1f s' % (tag, rec.get('id'), gap, BUDGET['spacing_s']))
                if abs((sm - psm) - gap) > 1e-6:
                    problems.append('%s %s: gap_start_s differs from the monotonic send difference' % (tag, rec.get('id')))
                if abs((ts - pts).total_seconds() - gap) > CLOCK_TOL_S:
                    problems.append('%s %s: wall-clock start gap inconsistent with the monotonic gap' % (tag, rec.get('id')))
            if sm < prm:
                problems.append('%s %s: request started before the previous response was received' % (tag, rec.get('id')))
        prev = (ts, tr, sm, rm)
    elapsed = prev[3] - first[1]
    if elapsed > BUDGET['seconds']:
        problems.append('%s: retrieval longer than %.0f s' % (tag, BUDGET['seconds']))
    return {'elapsed_mono': elapsed, 'first_send': first[0], 'last_send': prev[0], 'last_recv': prev[1]}


def check_stopped(path, reads, total, problems, tag):
    if not os.path.isfile(path):
        problems.append('%s STOPPED.json missing (terminal status required)' % tag)
        return None
    try:
        sj = json.load(open(path))
    except ValueError:
        sj = {}
    if not (isinstance(sj, dict) and sj.get('reason') == 'COMPLETED' and sj.get('reads') == reads and sj.get('no_retry') is True
            and sj.get('bytes') == total and _is_num(sj.get('elapsed_s')) and 0 <= sj['elapsed_s'] <= BUDGET['seconds']):
        problems.append('%s STOPPED.json is not COMPLETED / matching reads / no_retry / matching bytes / within the time cap' % tag)
        return None
    return float(sj['elapsed_s'])


def run_receipts(root, run_dir, reqs, nmin, nmax, problems, ua, tag, digests):
    """Receipts for a prefix of reqs (nmin..nmax reads). Returns 'MISSING', None (unusable) or a summary dict."""
    bdir = os.path.join(root, run_dir)
    rp = os.path.join(bdir, 'receipts.ndjson')
    if not os.path.isfile(rp):
        if os.path.exists(bdir):
            problems.append('%s run directory %s exists without receipts.ndjson (partial or failed capture)' % (tag, run_dir))
            return None
        return 'MISSING'
    digests[run_dir + '/receipts.ndjson'] = sha_file(rp)
    try:
        recs = read_ndjson(rp)
    except (ValueError, UnicodeDecodeError) as err:
        problems.append('%s receipts unreadable: %s' % (tag, err))
        return None
    if not (nmin <= len(recs) <= nmax) or not all(isinstance(r, dict) for r in recs):
        problems.append('%s receipt count %d outside %d..%d (or a receipt is not an object)' % (tag, len(recs), nmin, nmax))
        return None
    total = 0
    for n, rec in enumerate(recs):
        got = check_receipt(rec, n, reqs[n]['id'], reqs[n]['url'], bdir, problems, ua, '%s %s' % (tag, reqs[n]['id']))
        if got is not None:
            digests['%s/raw/%02d.body' % (run_dir, n)] = got[0]
            total += got[1]
            if got[1] > BUDGET['body_bytes']:
                problems.append('%s %s: body over the %d-byte cap' % (tag, reqs[n]['id'], BUDGET['body_bytes']))
    if total > BUDGET['total_bytes']:
        problems.append('%s total bytes over cap' % tag)
    t = check_times(recs, problems, tag)
    st = os.path.join(bdir, 'STOPPED.json')
    if os.path.isfile(st):
        digests[run_dir + '/STOPPED.json'] = sha_file(st)
    se = check_stopped(st, len(recs), total, problems, tag)
    if t is None or se is None:
        return None
    t.update({'reads': len(recs), 'bytes': total, 'stopped_elapsed': se, 'used_s': max(t['elapsed_mono'], se)})
    return t


def load_plan(root, cfg, digests, problems):
    pl = cfg['plan']
    path = os.path.join(root, pl['path'])
    if not os.path.isfile(path):
        problems.append('request plan missing: ' + pl['path'])
        return None
    h = sha_file(path)
    digests[pl['path']] = h
    if h != pl['sha256']:
        problems.append('request plan sha256 mismatch')
        return None
    plan = json.load(open(path))
    reqs = plan.get('phase1', {}).get('requests')
    if not (isinstance(reqs, list) and len(reqs) == PHASE1_PAGES and sha_text(canonical(reqs)) == PHASE1_REQUESTS_CANONICAL_SHA256):
        problems.append('Phase-1 requests differ from the 20 frozen protocol-008 requests')
        return None
    if any(not (r.get('method') == 'GET' and str(r.get('url', '')).startswith(EFTS_URL_PREFIX)) for r in reqs):
        problems.append('a Phase-1 request is not a GET to the allowlisted EFTS path')
        return None
    if plan.get('combined_budget', {}).get('reads') != BUDGET['reads'] or plan.get('combined_budget', {}).get('total_bytes') != BUDGET['total_bytes']:
        problems.append('plan budget differs from the frozen combined caps')
        return None
    return plan


# ---------------- stage B: Phase-1 enumeration health and schema ----------------
def shards_problem(sh):
    if not isinstance(sh, dict):
        return '_shards missing or not an object'
    for k in ('total', 'successful', 'failed'):
        if not _is_int(sh.get(k)):
            return '_shards.%s missing or not an integer' % k
    sk = sh.get('skipped', 0)
    if not _is_int(sk):
        return '_shards.skipped not an integer'
    if sh.get('failures') not in (None, []):
        return '_shards.failures not empty'
    if sh['failed'] != 0:
        return '_shards.failed = %d' % sh['failed']
    if sh['total'] < 1 or sh['successful'] < 1:
        return '_shards total/successful below 1'
    if sh['successful'] + sk != sh['total']:
        return '_shards successful + skipped (%d + %d) != total %d' % (sh['successful'], sk, sh['total'])
    return None


def parse_efts(root, run_dir, nreads, schema, health, budget):
    totals, ids, hits_all, sizes, qh = [], [], [], [], []
    for n in range(nreads):
        try:
            data = load_json_bytes(open(os.path.join(root, run_dir, 'raw', '%02d.body' % n), 'rb').read())
            if not isinstance(data, dict):
                raise ValueError('top level is not an object')
            ho = data.get('hits')
            if not isinstance(ho, dict):
                raise ValueError('hits missing')
            tot, hits = ho.get('total'), ho.get('hits')
            if not (isinstance(tot, dict) and _is_int(tot.get('value')) and tot['value'] >= 0 and isinstance(hits, list)):
                raise ValueError('hits.total / hits.hits shape')
        except (ValueError, UnicodeDecodeError, OSError) as err:
            schema.append('efts page %d: %s' % (n, str(err)[:160]))
            return None, None
        to = data.get('timed_out', 'MISSING')
        if to is not False:
            health.append('efts page %d: timed_out is %r (must be false)' % (n, to))
        sp = shards_problem(data.get('_shards'))
        if sp:
            health.append('efts page %d: %s' % (n, sp))
        if tot.get('relation') != 'eq':
            health.append('efts page %d: hits.total.relation is %r, not an exact count' % (n, tot.get('relation')))
        q = data.get('query')
        qh.append(sha_text(canonical({k: v for k, v in q.items() if k != 'from'} if isinstance(q, dict) else q)) if 'query' in data else None)
        totals.append(tot['value'])
        sizes.append(len(hits))
        for h in hits:
            if not (isinstance(h, dict) and isinstance(h.get('_id'), str) and isinstance(h.get('_source'), dict)):
                schema.append('efts page %d: malformed hit' % n)
                continue
            ids.append(h['_id'])
            hits_all.append(h)
    total = totals[0]
    if len(set(totals)) > 1:
        health.append('hits.total.value changed across pages: %s' % sorted(set(totals)))
    need = max(1, -(-total // PAGE_SIZE))
    if total > PHASE1_STOP_TOTAL:
        budget.append('page-0 hits.total.value %d > %d: Phase 1 alone needs %d of the %d combined GETs' % (total, PHASE1_STOP_TOTAL, need, BUDGET['reads']))
        if nreads != 1:
            health.append('stop rule: %d pages fetched although page 0 reported more than %d documents' % (nreads, PHASE1_STOP_TOTAL))
    else:
        if not (nreads == need or (nreads == need + 1 and sizes[-1] == 0)):
            health.append('pages fetched %d but %d needed for %d documents' % (nreads, need, total))
        if any(s != PAGE_SIZE for s in sizes[:need - 1]):
            health.append('a page before the last holds fewer than %d hits' % PAGE_SIZE)
        if len(set(ids)) != len(ids):
            health.append('%d duplicate document _id values across pages' % (len(ids) - len(set(ids))))
        if len(set(ids)) != total:
            health.append('unique documents %d != hits.total.value %d' % (len(set(ids)), total))
    return hits_all, {'total': total, 'pages': nreads, 'pages_needed': need, 'page_sizes': sizes,
                      'query_echo_sha256_page0_without_from': qh[0], 'query_echo_identical_across_pages_without_from': len(set(qh)) == 1}


def build_accessions(hits, schema):
    acc, tokens = {}, {}
    counts = {'documents': len(hits), 'other_form_documents': 0, 'outside_window_documents': 0}
    for h in hits:
        s = h['_source']
        form, fd, adsh, ciks, items = s.get('form'), s.get('file_date'), s.get('adsh'), s.get('ciks'), s.get('items')
        ok = (isinstance(form, str) and isinstance(adsh, str) and re.fullmatch(r'\d{10}-\d{2}-\d{6}', adsh) is not None
              and isinstance(ciks, list) and len(ciks) > 0 and all(norm_cik(c) for c in ciks)
              and isinstance(items, list) and all(isinstance(x, str) for x in items))
        try:
            parse_day(fd)
        except ValueError:
            ok = False
        if not ok:
            schema.append('efts hit %s: malformed _source' % h['_id'][:80])
            continue
        if form != '8-K':
            counts['other_form_documents'] += 1
            continue
        if not FILE_MIN <= fd <= FILE_MAX:
            counts['outside_window_documents'] += 1
            continue
        nciks = tuple(sorted(set(norm_cik(c) for c in ciks)))
        nitems = tuple(sorted(set(norm_item(x) for x in items)))
        ft = s.get('file_type') if isinstance(s.get('file_type'), str) else ''
        doc = {'id': h['_id'], 'file_type': ft.replace(',', ' ').replace(';', ' ').strip()}
        a = acc.get(adsh)
        if a is None:
            acc[adsh] = {'adsh': adsh, 'file_date': fd, 'ciks': nciks, 'items': nitems, 'docs': [doc]}
            for x in nitems:
                tokens[x] = tokens.get(x, 0) + 1
        elif (a['file_date'], a['ciks'], a['items']) != (fd, nciks, nitems):
            schema.append('efts accession %s: documents disagree on file date, filer CIKs or items' % adsh)
        else:
            a['docs'].append(doc)
    for a in acc.values():
        a['primary'] = any(PRIMARY_ITEM.match(x) for x in a['items'])
        a['docs'].sort(key=lambda d: d['id'])
    prim = [a for a in acc.values() if a['primary']]
    counts.update({'accessions_in_window': len(acc), 'primary_accessions': len(prim),
                   'comparator_accessions': len(acc) - len(prim),
                   'primary_issuers_min_cik': len(set(a['ciks'][0] for a in prim)),
                   'item_tokens_per_accession': dict(sorted(tokens.items()))})
    return acc, counts


def derive_phase2(acc):
    fetch = sorted(set(a['ciks'][0] for a in acc.values() if a['primary']))
    return [{'id': 'sec-submissions-CIK' + c, 'method': 'GET', 'url': SUBM_URL % c} for c in fetch]


def residual_caps(p1):
    return {'reads': BUDGET['reads'] - p1['reads'], 'total_bytes': BUDGET['total_bytes'] - p1['bytes'], 'body_bytes': BUDGET['body_bytes'],
            'seconds': round(BUDGET['seconds'] - p1['used_s'], 6), 'spacing_s': BUDGET['spacing_s'], 'retries': 0,
            'redirects': 'not followed; a redirect or response_url != url is a failure'}


def budget_problem(n2, res, p1_reads):
    if n2 == 0:
        return None
    if n2 > res['reads']:
        return ('Phase 2 needs %d submissions GETs (one per distinct primary CIK) but only %d of the combined %d remain after %d '
                'Phase-1 pages' % (n2, res['reads'], BUDGET['reads'], p1_reads))
    if res['total_bytes'] <= 0:
        return 'no byte budget left for Phase 2'
    if BUDGET['spacing_s'] * (n2 - 1) >= res['seconds']:
        return 'Phase 2 needs at least %.1f s of start spacing but only %.1f s remain' % (BUDGET['spacing_s'] * (n2 - 1), res['seconds'])
    return None


def gate(st, status, key, msgs):
    st['status'] = status
    st['problems'][key] = list(msgs)
    return st


def phase1_stage(root, cfg, digests):
    st = {'status': None, 'problems': {}}
    p = []
    for ev in cfg['evidence']:
        path = os.path.join(root, ev['path'])
        if not os.path.isfile(path):
            p.append('missing evidence ' + ev['path'])
            continue
        h = sha_file(path)
        digests[ev['path']] = h
        if h != ev['sha256']:
            p.append('sha256 mismatch ' + ev['path'])
    plan = load_plan(root, cfg, digests, p)
    if p:
        return gate(st, 'DATA_GATE_EVIDENCE_PINS', 'A1_pins', p), None
    cap, ua = [], []
    p1 = run_receipts(root, cfg['phase1_run_dir'], plan['phase1']['requests'], 1, PHASE1_PAGES, cap, ua, 'PHASE1', digests)
    if p1 == 'MISSING':
        return gate(st, 'DATA_GATE_PHASE1_NOT_RETRIEVED', 'A2_phase1',
                    ['%s/receipts.ndjson absent: root Phase-1 retrieval not run (prerequisite: root-supplied declared SEC User-Agent)'
                     % cfg['phase1_run_dir']]), None
    if ua:
        return gate(st, 'DATA_GATE_UA_PREREQUISITE', 'A2_phase1_user_agent', ua), None
    if cap or p1 is None:
        return gate(st, 'DATA_GATE_PHASE1_CAPTURE', 'A2_phase1', cap or ['Phase-1 receipts unusable']), None
    st['phase1'] = {k: p1[k] for k in ('reads', 'bytes', 'elapsed_mono', 'stopped_elapsed', 'used_s')}
    schema, health, budget = [], [], []
    hits, einfo = parse_efts(root, cfg['phase1_run_dir'], p1['reads'], schema, health, budget)
    if hits is None or schema:
        return gate(st, 'DATA_GATE_ENUMERATION_SCHEMA', 'B1_schema', schema), None
    acc, counts = build_accessions(hits, schema)
    st['enumeration'] = dict(einfo, **counts)
    if schema:
        return gate(st, 'DATA_GATE_ENUMERATION_SCHEMA', 'B1_schema', schema), None
    if health:
        return gate(st, 'DATA_GATE_ENUMERATION_HEALTH', 'B2_health', health), None
    if budget:
        return gate(st, 'DATA_GATE_ENUMERATION_BUDGET', 'B3_enumeration_budget', budget), None
    reqs = derive_phase2(acc)
    res = residual_caps(p1)
    st['phase2_requests'] = reqs
    st['residual_caps'] = res
    bp = budget_problem(len(reqs), res, p1['reads'])
    st['event_class_gate'] = event_class_gate(acc, None if bp else res['reads'] - len(reqs))
    if bp:
        st['phase2_requests_beyond_budget_NOT_TO_EXECUTE'] = reqs
        st['phase2_requests'] = []
        return gate(st, 'DATA_GATE_COMBINED_BUDGET', 'B4_combined_budget', [bp]), None
    return st, {'acc': acc, 'p1': p1, 'reqs': reqs, 'res': res}


# ---------------- stage C/D: Phase 2 capture, submissions schema, timezone, per-accession availability ----------------
REQ_COLS = ('accessionNumber', 'filingDate', 'acceptanceDateTime', 'form', 'items', 'primaryDocument')
ACC_RE = re.compile(r'^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(?:\.(\d{1,6}))?Z$')


def parse_acceptance(raw):
    m = ACC_RE.match(raw)
    if not m:
        return None
    frac = (m.group(7) or '').ljust(6, '0')
    return datetime.datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4)), int(m.group(5)), int(m.group(6)),
                             int(frac) if frac else 0)


def parse_submissions(raw, cik10, schema, tag):
    try:
        data = load_json_bytes(raw)
    except (ValueError, UnicodeDecodeError) as err:
        schema.append('%s: JSON unreadable (%s)' % (tag, str(err)[:120]))
        return None, None
    if not isinstance(data, dict):
        schema.append('%s: top level is not an object' % tag)
        return None, None
    c = data.get('cik')
    try:
        same = int(str(c)) == int(cik10) and not isinstance(c, bool)
    except ValueError:
        same = False
    if not same:
        schema.append('%s: body cik %r != requested CIK %s (mismatched issuer)' % (tag, c, cik10))
        return None, None
    fil = data.get('filings')
    rec = fil.get('recent') if isinstance(fil, dict) else None
    if not isinstance(rec, dict):
        schema.append('%s: filings.recent missing' % tag)
        return None, None
    cols = {}
    for k in REQ_COLS:
        v = rec.get(k)
        if not (isinstance(v, list) and all(isinstance(x, str) for x in v)):
            schema.append('%s: filings.recent.%s missing or not a list of strings' % (tag, k))
            return None, None
        cols[k] = v
    if len(set(len(v) for v in cols.values())) != 1:
        schema.append('%s: filings.recent columns have different lengths' % tag)
        return None, None
    rows = {}
    for i in range(len(cols['accessionNumber'])):
        an, fd, ad = cols['accessionNumber'][i], cols['filingDate'][i], cols['acceptanceDateTime'][i]
        if not re.fullmatch(r'\d{10}-\d{2}-\d{6}', an) or an in rows:
            schema.append('%s: accessionNumber %r malformed or repeated' % (tag, an[:40]))
            return None, None
        try:
            parse_day(fd)
        except ValueError:
            schema.append('%s: filingDate %r malformed' % (tag, fd[:40]))
            return None, None
        if ad != '' and parse_acceptance(ad) is None:
            schema.append('%s: acceptanceDateTime %r malformed' % (tag, ad[:40]))
            return None, None
        rows[an] = {'filingDate': fd, 'acceptance_raw': ad, 'form': cols['form'][i], 'items': cols['items'][i],
                    'primaryDocument': cols['primaryDocument'][i]}
    files = fil.get('files', [])
    if not isinstance(files, list):
        schema.append('%s: filings.files is not a list' % tag)
        return None, None
    fl = []
    for f in files:
        try:
            ok = (isinstance(f, dict) and isinstance(f.get('name'), str) and FILES_NAME_RE.match(f['name']) is not None
                  and parse_day(f.get('filingFrom')) <= parse_day(f.get('filingTo')))
        except ValueError:
            ok = False
        if not ok:
            schema.append('%s: malformed filings.files entry' % tag)
            return None, None
        fl.append({'name': f['name'], 'filingFrom': f['filingFrom'], 'filingTo': f['filingTo']})
    return rows, fl


def local_reading(digits, hyp):
    return digits if hyp == H_ET else utc_to_et(digits.replace(tzinfo=UTC))


def timezone_test(rows_by_cik):
    """Outcome-blind reading of acceptanceDateTime: ET wall-clock digits (trailing Z ignored) or true UTC. EDGAR accepts filings
    only 06:00-22:00 ET on weekdays, so the right reading puts (almost) every registrant filing inside that window."""
    seen, conflict = {}, set()
    for rows in rows_by_cik.values():
        for an, r in rows.items():
            v = (r['filingDate'], r['acceptance_raw'], r['form'])
            if an in seen and seen[an] != v:
                conflict.add(an)
            seen.setdefault(an, v)
    cal, midnight = [], 0
    for an, (fd, raw, form) in sorted(seen.items()):
        if an in conflict or form not in CAL_FORMS or not (TZ_TEST['since'] <= fd <= TZ_TEST['until']) or raw == '':
            continue
        d = parse_acceptance(raw)
        if d.time() == datetime.time(0, 0, 0):
            midnight += 1
            continue
        cal.append((fd, d))
    n = len(cal)
    inside = {}
    for hyp in (H_ET, H_UTC):
        k = 0
        for fd, d in cal:
            loc = local_reading(d, hyp)
            k += 1 if (loc.weekday() < 5 and OPEN_T <= loc.time() <= CLOSE_T) else 0
        inside[hyp] = k
    out = {'rows': n, 'midnight_placeholders_excluded': midnight, 'conflicting_accessions_excluded': len(conflict),
           'inside_window': inside, 'inside_share': {h: (inside[h] / n if n else None) for h in inside}, 'chosen': None, 'problem': None}
    if n < TZ_TEST['min_rows']:
        out['problem'] = 'only %d calibration rows (need %d)' % (n, TZ_TEST['min_rows'])
        return out
    best, other = (H_ET, H_UTC) if inside[H_ET] >= inside[H_UTC] else (H_UTC, H_ET)
    margin = inside[best] - inside[other]
    need = max(TZ_TEST['margin_rows'], -(-TZ_TEST['margin_pct'] * n // 100))
    out['margin_rows'], out['margin_needed'] = margin, need
    if not (inside[best] * 100 >= TZ_TEST['inside_min_pct'] * n and margin >= need):
        out['problem'] = ('readings not separated: inside %s %d/%d, %s %d/%d (need >= %d%% inside and a margin >= %d rows)'
                          % (best, inside[best], n, other, inside[other], n, TZ_TEST['inside_min_pct'], need))
        return out
    c_rows = c_same = 0
    for fd, d in cal:
        loc = local_reading(d, best)
        if is_business_day(loc.date()) and OPEN_T <= loc.time() <= CUTOFF:
            c_rows += 1
            c_same += 1 if fd == loc.date().isoformat() else 0
    out['consistency'] = {'rows': c_rows, 'filing_date_equals_acceptance_date': c_same, 'share': (c_same / c_rows if c_rows else None)}
    if c_rows < TZ_TEST['consistency_rows'] or c_same * 100 < TZ_TEST['consistency_min_pct'] * c_rows:
        out['problem'] = 'filing date / acceptance date consistency under %s: %d of %d (need >= %d rows and >= %d%%)' % (
            best, c_same, c_rows, TZ_TEST['consistency_rows'], TZ_TEST['consistency_min_pct'])
        return out
    out['chosen'] = best
    return out


def availability(a, row, hyp):
    """Per-accession class from acceptance time, acceptance date and filing date (Rule 13(a)(2); 13(b) adjustments)."""
    if row['acceptance_raw'] == '':
        return {'availability': A_MISS}
    digits = parse_acceptance(row['acceptance_raw'])
    loc = local_reading(digits, hyp)
    acc_utc = et_to_utc(loc) if hyp == H_ET else digits.replace(tzinfo=UTC)
    d_a = loc.date()
    out = {'acceptance_et': iso_local(loc), 'acceptance_utc': iso_z(acc_utc)}
    if not (is_business_day(d_a) and OPEN_T <= loc.time() <= CLOSE_T):
        out['availability'] = A_HOURS
        return out
    fd = parse_day(row['filingDate'])
    if loc.time() <= CUTOFF:
        if fd != d_a:
            out['availability'] = A_ADJ
            return out
        avail, dec, entry = decision_for(acc_utc)
        if not (dec == datetime.datetime(d_a.year, d_a.month, d_a.day, tzinfo=UTC) + TD(days=1) and (dec - acc_utc).total_seconds() >= ASSUMED_LAG_S):
            raise AssertionError('decision mapping invariant broken for ' + a['adsh'])
        out.update({'availability': A_REG, 'assumed_available_utc': iso_z(avail), 'decision_utc': iso_z(dec),
                    'entry_proxy_close_utc': iso_z(entry), '_dec': dec})
        return out
    out['availability'] = A_LATE if fd in (d_a, next_business_day(d_a)) else A_ADJ
    return out


def resolve(acc, rows_by_cik, files_by_cik, hyp):
    fetched = set(rows_by_cik)
    prim_ciks = set(c for a in acc.values() if a['primary'] for c in a['ciks'])
    table = {}
    for adsh in sorted(acc):
        a = acc[adsh]
        role = ROLE_P if a['primary'] else (ROLE_CS if set(a['ciks']) & prim_ciks else ROLE_CO)
        r = {'adsh': adsh, 'role': role, 'event_label': LABEL_P if a['primary'] else LABEL_C,
             'event_class': EVENT_CLASS if a['primary'] else '', 'ciks': ';'.join(a['ciks']), 'file_date': a['file_date'],
             'items': ';'.join(a['items']), 'documents': len(a['docs']),
             'doc_types': ';'.join(sorted(set(d['file_type'] for d in a['docs']))),
             'phrase_in_8k_body': int(any(d['file_type'] == '8-K' for d in a['docs'])),
             'fetch_cik': '', 'filing_date_submissions': '', 'acceptance_raw': '', 'acceptance_et': '', 'acceptance_utc': '',
             'availability': '', 'assumed_available_utc': '', 'decision_utc': '', 'entry_proxy_close_utc': '',
             'asof_comparator': '', 'earlier_resolved_primaries': '', 'followup': ''}
        table[adsh] = r
        if role == ROLE_CO:
            r['availability'] = A_UNTIMED
            continue
        cands = [c for c in a['ciks'] if c in fetched]
        if not cands:
            r['availability'] = A_NFETCH
            continue
        r['fetch_cik'] = cands[0]
        found = [rows_by_cik[c][adsh] for c in cands if adsh in rows_by_cik[c]]
        if not found:
            older = sorted(set(SUBM_URL.replace('CIK%s.json', f['name']) for c in cands for f in files_by_cik[c]
                               if f['filingFrom'] <= a['file_date'] <= f['filingTo']))
            r['availability'] = A_OLD if older else A_NF
            r['followup'] = ';'.join(older)
            continue
        if len(set(canonical(x) for x in found)) > 1:
            r['availability'] = A_CONFLICT
            continue
        row = found[0]
        r['filing_date_submissions'], r['acceptance_raw'] = row['filingDate'], row['acceptance_raw']
        if row['form'] != '8-K':
            r['availability'] = A_FORM
        elif row['filingDate'] != a['file_date']:
            r['availability'] = A_DATE
        elif tuple(sorted(set(norm_item(x) for x in row['items'].split(',') if x.strip()))) != a['items']:
            r['availability'] = A_ITEMS
        else:
            r.update(availability(a, row, hyp))
    prim = [r for r in table.values() if r['role'] == ROLE_P and r['availability'] == A_REG]
    for r in table.values():
        if r['role'] != ROLE_CS:
            continue
        if r['availability'] != A_REG:
            r['asof_comparator'] = Q_UNRES
            continue
        mine = set(r['ciks'].split(';'))
        earlier = [p for p in prim if set(p['ciks'].split(';')) & mine and p['_dec'] < r['_dec']]
        r['asof_comparator'] = Q_ELIG if earlier else Q_INELIG
        r['earlier_resolved_primaries'] = len(earlier)
    for r in table.values():
        r.pop('_dec', None)
    return table


def tally(table):
    by = {}
    for r in table.values():
        d = by.setdefault(r['role'], {})
        d[r['availability']] = d.get(r['availability'], 0) + 1
    asof = {}
    for r in table.values():
        if r['role'] == ROLE_CS:
            asof[r['asof_comparator']] = asof.get(r['asof_comparator'], 0) + 1
    reg = [r for r in table.values() if r['role'] == ROLE_P and r['availability'] == A_REG]
    return {'availability_by_role': {k: dict(sorted(v.items())) for k, v in sorted(by.items())},
            'comparator_asof': dict(sorted(asof.items())),
            'resolved_primary_accessions': len(reg),
            'resolved_primary_issuers_min_cik': len(set(r['ciks'].split(';')[0] for r in reg)),
            'resolved_primary_decision_days': len(set(r['decision_utc'] for r in reg))}


def event_class_gate(acc, reads_left_after_phase2):
    prim = [a for a in acc.values() if a['primary']]
    docs = [d['id'] for a in prim for d in a['docs']]
    derivable = sum(1 for a in prim for d in a['docs']
                    if re.fullmatch(r'(\d{10}-\d{2}-\d{6}):([A-Za-z0-9][A-Za-z0-9._-]*)', d['id']) and d['id'].split(':')[0] == a['adsh'])
    return {'status': 'DATA_GATED',
            'reason': ('Agreement / closed cash / in-kind-OTC-locked / unknown-use classes need the matched documents of each primary '
                       'accession (frozen codebook, protocol-008M.md section 6); metadata-only 008-M requests no document. Phase-1 '
                       'items and file descriptions are never used to infer a closing, cash proceeds or a SOL purchase.'),
            'documents_needed': len(docs), 'document_urls_derivable_from_efts_ids': derivable,
            'reads_left_after_phase2': reads_left_after_phase2, 'url_rule': DOC_URL_RULE}


def metadata_stage(root, cfg, digests):
    st, ctx = phase1_stage(root, cfg, digests)
    if ctx is None:
        return st, None
    acc, p1, reqs, res = ctx['acc'], ctx['p1'], ctx['reqs'], ctx['res']
    p2dir = cfg['phase2_run_dir']
    if not reqs:
        table = resolve(acc, {}, {}, H_ET)
        if os.path.exists(os.path.join(root, p2dir)):
            return gate(st, 'DATA_GATE_PHASE2_CAPTURE', 'C1_phase2', ['a Phase-2 retrieval exists although no Phase-2 request was planned']), None
        st['status'] = 'METADATA_ACCEPTED_EMPTY_PRIMARY_SET'
        st['counts'] = tally(table)
        return st, table
    cap, ua = [], []
    p2 = run_receipts(root, p2dir, reqs, len(reqs), len(reqs), cap, ua, 'PHASE2', digests)
    if p2 == 'MISSING':
        return gate(st, 'DATA_GATE_PHASE2_NOT_RETRIEVED', 'C1_phase2', ['%s/receipts.ndjson absent: run the plan2 requests first' % p2dir]), None
    if ua:
        return gate(st, 'DATA_GATE_UA_PREREQUISITE', 'C1_phase2_user_agent', ua), None
    if cap or p2 is None:
        return gate(st, 'DATA_GATE_PHASE2_CAPTURE', 'C1_phase2', cap or ['Phase-2 receipts unusable']), None
    st['phase2'] = {k: p2[k] for k in ('reads', 'bytes', 'elapsed_mono', 'stopped_elapsed', 'used_s')}
    comb = []
    if p1['reads'] + p2['reads'] > BUDGET['reads']:
        comb.append('combined reads %d > %d' % (p1['reads'] + p2['reads'], BUDGET['reads']))
    if p1['bytes'] + p2['bytes'] > BUDGET['total_bytes']:
        comb.append('combined bytes %d > %d' % (p1['bytes'] + p2['bytes'], BUDGET['total_bytes']))
    if p1['used_s'] + p2['used_s'] > BUDGET['seconds']:
        comb.append('combined retrieval time %.3f s > %.0f s' % (p1['used_s'] + p2['used_s'], BUDGET['seconds']))
    if p2['first_send'] < p1['last_recv']:
        comb.append('Phase 2 started before the last Phase-1 response was received')
    if (p2['first_send'] - p1['last_send']).total_seconds() < BUDGET['spacing_s']:
        comb.append('Phase-2 first start less than %.1f s after the last Phase-1 start' % BUDGET['spacing_s'])
    if comb:
        return gate(st, 'DATA_GATE_COMBINED_BUDGET', 'C2_combined', comb), None
    schema, rows_by_cik, files_by_cik = [], {}, {}
    for n, rq in enumerate(reqs):
        cik10 = SUBM_URL_RE.match(rq['url']).group(1)
        raw = open(os.path.join(root, p2dir, 'raw', '%02d.body' % n), 'rb').read()
        rows, fl = parse_submissions(raw, cik10, schema, 'PHASE2 ' + rq['id'])
        if rows is not None:
            rows_by_cik[cik10], files_by_cik[cik10] = rows, fl
    if schema:
        return gate(st, 'DATA_GATE_SUBMISSIONS_SCHEMA', 'D1_submissions_schema', schema), None
    tz = timezone_test(rows_by_cik)
    st['timezone_test'] = tz
    if tz['problem']:
        return gate(st, 'DATA_GATE_TIMEZONE', 'D2_timezone', [tz['problem']]), None
    table = resolve(acc, rows_by_cik, files_by_cik, tz['chosen'])
    st['counts'] = tally(table)
    st['status'] = ('METADATA_ACCEPTED_ASSUMED_LAG_SCREEN_ONLY' if st['counts']['resolved_primary_accessions'] > 0
                    else 'METADATA_ACCEPTED_NO_RESOLVED_PRIMARY')
    return st, table


# ---------------- output ----------------
CSV_COLS = ('adsh', 'role', 'event_label', 'event_class', 'ciks', 'fetch_cik', 'file_date', 'items', 'documents', 'doc_types',
            'phrase_in_8k_body', 'filing_date_submissions', 'acceptance_raw', 'acceptance_et', 'acceptance_utc', 'availability',
            'assumed_available_utc', 'decision_utc', 'entry_proxy_close_utc', 'asof_comparator', 'earlier_resolved_primaries', 'followup')


def table_csv(table):
    lines = [','.join(CSV_COLS)]
    for adsh in sorted(table, key=lambda k: (table[k]['file_date'], k)):
        r = table[adsh]
        lines.append(','.join(str(r[c]) for c in CSV_COLS))
    return '\n'.join(lines) + '\n'


def write(path, text):
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())


def finish(st, cmd, cfg_path, digests, out_dir, extra_files):
    st.update({'protocol': PROTOCOL, 'version': VERSION, 'command': cmd, 'scope': SCOPE, 'permanent_gates': PERMANENT_GATES,
               'real_outcomes_computed': False, 'prices_read': False,
               'frozen': {'query': QUERY, 'file_window': [FILE_MIN, FILE_MAX], 'budget': BUDGET, 'phase1_stop_total': PHASE1_STOP_TOTAL,
                          'cutoff_et': '17:30:00', 'edgar_hours_et': ['06:00:00', '22:00:59'], 'assumed_lag_s': ASSUMED_LAG_S,
                          'entry_proxy_s': ENTRY_PROXY_S, 'timezone_test': TZ_TEST, 'non_business_days': sorted(NON_BUSINESS)},
               'inputs_sha256': sha_file(cfg_path), 'digests': dict(sorted(digests.items()))})
    if 'phase2_requests' in st:
        st['phase2_requests_canonical_sha256'] = sha_text(canonical(st['phase2_requests']))
    st.setdefault('event_class_gate', {'status': 'DATA_GATED', 'reason': 'Phase 1 not accepted; documents_needed unknown',
                                       'documents_needed': None, 'url_rule': DOC_URL_RULE})
    outs = {}
    for name, text in extra_files:
        write(os.path.join(out_dir, name), text)
        outs[name] = sha_text(text)
    st['outputs_sha256'] = outs
    st['results_canonical_sha256'] = sha_text(canonical(st))
    st['runtime'] = {'python': platform.python_version(), 'implementation': platform.python_implementation(),
                     'system': platform.system(), 'machine': platform.machine()}
    write(os.path.join(out_dir, '%s-008M.json' % ('plan2-status' if cmd == 'plan2' else 'metadata')), json.dumps(st, indent=2, sort_keys=True) + '\n')
    return st


def cmd_plan2(root, cfg, cfg_path, out_dir):
    digests = {}
    st, ctx = phase1_stage(root, cfg, digests)
    if st['status'] is None:
        st['status'] = 'PHASE2_PLAN_READY' if ctx['reqs'] else 'NO_PHASE2_NEEDED_EMPTY_PRIMARY_SET'
    reqs = st.get('phase2_requests', [])
    plan = {'protocol': PROTOCOL, 'status': st['status'],
            'execute': ('Root executes these requests only if status is PHASE2_PLAN_READY and after its own review: all of them, '
                        'sequentially in this order, with its declared SEC User-Agent, no retries/redirects, within limits.'),
            'requests': reqs, 'requests_canonical_sha256': sha_text(canonical(reqs)),
            'limits': st.get('residual_caps'), 'run_dir': cfg['phase2_run_dir'],
            'allowed_origin': 'https://data.sec.gov (path ^/submissions/CIK[0-9]{10}\\.json$)',
            'receipt_contract': 'identical to Phase 1 (edgar-metadata-plan-008M.json receipt_contract), index restarting at 0',
            'derived_from': {k: v for k, v in sorted(digests.items()) if k.startswith(cfg['phase1_run_dir'])}}
    if 'phase2_requests_beyond_budget_NOT_TO_EXECUTE' in st:
        plan['requests_beyond_budget_NOT_TO_EXECUTE'] = st['phase2_requests_beyond_budget_NOT_TO_EXECUTE']
    return finish(st, 'plan2', cfg_path, digests, out_dir, [('phase2-request-plan-008M.json', json.dumps(plan, indent=2, sort_keys=True) + '\n')])


def cmd_metadata(root, cfg, cfg_path, out_dir):
    digests = {}
    st, table = metadata_stage(root, cfg, digests)
    files = []
    if table is not None:
        st['admissible_next_target'] = (
            'Current-vintage association screen (different exploratory target; not verified point in time): '
            'PHRASE_MATCHED_ITEM_3_02_8K rows with availability REGULAR_WINDOW_ASSUMED_LAG, decision_utc and entry_proxy_close_utc as '
            'listed, against ELIGIBLE_ASOF same-issuer comparators; it would not test verified mandate-driven market buying. '
            'Requires a separately frozen, root-approved outcome stage.') if st['status'] == 'METADATA_ACCEPTED_ASSUMED_LAG_SCREEN_ONLY' else None
        files.append(('accessions-008M.csv', table_csv(table)))
    return finish(st, 'metadata', cfg_path, digests, out_dir, files)


def cmd_calendar_check(out_dir):
    """Every EDGAR business day of the file window: earliest (06:00:00) and latest (17:30:00) regular-window acceptance map to
    decision = acceptance date + 1 day 00:00 UTC with at least the assumed 90-minute lag."""
    d, end = parse_day(FILE_MIN), parse_day(FILE_MAX)
    days, worst, problems = 0, None, []
    while d <= end:
        if is_business_day(d):
            days += 1
            for t in (OPEN_T, CUTOFF):
                loc = datetime.datetime.combine(d, t)
                u = et_to_utc(loc)
                if utc_to_et(u) != loc:
                    problems.append('round trip ' + iso_local(loc))
                avail, dec, entry = decision_for(u)
                margin = (dec - u).total_seconds()
                if dec != datetime.datetime(d.year, d.month, d.day, tzinfo=UTC) + TD(days=1) or margin < ASSUMED_LAG_S:
                    problems.append('mapping ' + iso_local(loc))
                if worst is None or margin < worst[0]:
                    worst = (margin, iso_local(loc))
        d += TD(days=1)
    out = {'protocol': PROTOCOL, 'version': VERSION, 'business_days_in_window': days, 'min_decision_margin_s': worst[0],
           'min_margin_at_et': worst[1], 'problems': problems,
           'dst_utc_bounds': {str(y): [iso_z(b) for b in dst_utc_bounds(y)] for y in (2024, 2025, 2026)},
           'non_business_days': sorted(NON_BUSINESS)}
    out['results_canonical_sha256'] = sha_text(canonical(out))
    write(os.path.join(out_dir, 'calendar-check-008M.json'), json.dumps(out, indent=2, sort_keys=True) + '\n')
    return out


def main(argv):
    if len(argv) < 2 or argv[1] not in ('plan2', 'metadata', 'calendar-check'):
        sys.stderr.write(__doc__)
        return 2
    cmd, args = argv[1], argv[2:]
    opts = {}
    for i in range(0, len(args) - 1, 2):
        opts[args[i]] = args[i + 1]
    out_dir = opts.get('--out')
    if not out_dir:
        sys.stderr.write('--out NEW_DIR required\n')
        return 2
    os.makedirs(out_dir)            # must be new: never overwrite an earlier result
    if cmd == 'calendar-check':
        out = cmd_calendar_check(out_dir)
        print(json.dumps({'problems': len(out['problems']), 'min_decision_margin_s': out['min_decision_margin_s']}))
        return 0
    root, cfg_path = opts.get('--data-root'), opts.get('--inputs')
    if not (root and cfg_path):
        sys.stderr.write('--data-root and --inputs required\n')
        return 2
    cfg = json.load(open(cfg_path))
    st = (cmd_plan2 if cmd == 'plan2' else cmd_metadata)(root, cfg, cfg_path, out_dir)
    print(json.dumps({'status': st['status'], 'results_canonical_sha256': st['results_canonical_sha256']}))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
