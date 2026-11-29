#!/usr/bin/env python3
"""Protocol 008-M v1.4 synthetic metadata-gate fixtures (no network, no real data, no prices).

v1.4 adds, for the independent review of v1.3 and 008-O v1.1:
  - F1: the reviewer's coverage worlds S1-S4. Losing a primary from its own recent response only fails closed (S1); a source
    conflict that the loss would hide (S2, S3) and a body that lacks an accession another body holds (S4) gate the stage;
  - F3: a primary without a readable acceptance in its own body (no acceptance, or not held) changes no other row;
  - F8: a body cik with underscores or non-ASCII digits is a schema gate;
  - the plan2 output names the v1.4 receipt contract.

v1.3 adds, for the independent review of v1.2 and 008-O:
  - R1: a primary with a backward-adjusted filing date, accepted after an earlier row, changes neither an earlier primary (the
    reviewer's A2-through-an-adjusted-date world) nor an earlier comparator (with and without an earlier co-registrant primary);
    and on six generated worlds (co-registrants, adjusted dates, early rows outside one issuer's recent response), dropping
    every filing KNOWN on or after a cutoff leaves every kept row filed before it unchanged (three cutoffs each);
  - R4: item tokens 03.02, 13.02 and non-ASCII digits gate in Phase 1, before any Phase-2 request is planned;
  - R8: acceptance years 9999 and 0001 gate instead of crashing (crash-tolerant checks);
  - the plan2 output names the v1.3 receipt contract.

v1.2 adds, for the independent review of v1.1:
  - prior-only timing: a later co-registrant primary changes no earlier row (review cases A1 and A2), and every row filed before
    a cutoff is identical whether or not the filings after the cutoff exist (prefix invariance at five cutoffs);
  - schema gates: comma-joined or empty EFTS items, a missing filings.files key, impossible acceptance digits; these checks run
    crash-tolerant, so a validator crash fails the check instead of stopping the harness;
  - an EFTS file_type with a newline, comma, semicolon and quote cannot split the accession table;
  - Elasticsearch shard arithmetic (skipped shards count as successful); receipts without method; the validator's own sha256
    in its outputs; plan2's Phase-2 feasibility equals the capture tool's rule.

Builds synthetic EDGAR full-text-search pages, data.sec.gov submissions bodies, receipts and STOPPED.json files in the frozen
layout, runs the frozen p008m.py in fresh processes (plan2, then metadata, as root would) and checks:
  - reading-robust timing: a row is REGULAR only when Eastern wall clock (DST), fixed EST and true UTC readings of the digits all
    give a regular-window acceptance with one decision; both edges of the robust window in each season, one second outside them,
    late transmission/acceptance, adjusted or inconsistent dates and closure / outside-hours rows; an independent zoneinfo
    oracle reproduces every timed row in two encodings of the same world; no reading is ever chosen;
  - acceptance-semantics sanity: a world where no candidate reading is plausible gates; too few rows is reported, not gated;
  - coverage: an accession older than the recent-submissions response is UNKNOWN with its older page named and never fetched;
    one missing inside coverage is NOT_FOUND; per-row matched / submissions / parseable / timing / public / financing
    statuses and the full denominators are exact;
  - search health, capture, budget and provenance gates (as v1.0), as-of comparator eligibility from prior metadata only,
    honest proxy labels for conditional / in-kind filings, permanent DATA GATES, fresh-process determinism, the calendar and
    the Eastern-time conversion against zoneinfo.
Every fixture value is an integer or a fixed string, so fixture bytes are identical on every platform.

usage: python -B -I test_p008m.py --protocol-dir DIR --work NEW_DIR --out RESULT.json
(test_capture_008m.py tests the capture tool's real fetch against a local server.)
"""
import copy
import datetime
import hashlib
import importlib.util
import json
import os
import platform
import subprocess
import sys
import zoneinfo

UTC = datetime.timezone.utc
NY = zoneinfo.ZoneInfo('America/New_York')
S8 = 'sol-treasury-raise-flow-20261115'
CODE, INPUTS, PLAN = 'p008m.py', 'protocol-008M-v1.4-inputs.json', 'edgar-metadata-plan-008M-v1.4.json'
LABEL_P, EVENT_CLASS = 'PHRASE_MATCHED_ITEM_3_02_8K', 'UNVERIFIED_DATA_GATED'
P, CS, CO = 'PRIMARY_PROXY_3_02', 'COMPARATOR_SAME_ISSUER_CANDIDATE', 'COMPARATOR_NO_EARLIER_PRIMARY_UNTIMED'
REG, LATE, ADJ, HOURS = 'REGULAR_WINDOW_READING_ROBUST_ASSUMED_LAG', 'UNRESOLVED_AFTER_1730_DISSEMINATION_AMBIGUOUS', 'UNRESOLVED_FILING_DATE_ADJUSTED_OR_INCONSISTENT', 'UNRESOLVED_OUTSIDE_EDGAR_HOURS'
MISS, OLD, NF, NFETCH = 'UNRESOLVED_MISSING_ACCEPTANCE', 'UNKNOWN_OUTSIDE_RECENT_COVERAGE', 'UNRESOLVED_NOT_FOUND_WITHIN_COVERAGE', 'UNRESOLVED_NOT_FETCHED'
DEP = 'UNRESOLVED_TIMEZONE_READING_DEPENDENT'
CONFLICT, FORM, DATE, ITEMS, UNTIMED = 'UNRESOLVED_SOURCE_CONFLICT', 'UNRESOLVED_FORM_MISMATCH', 'UNRESOLVED_SOURCE_DATE_MISMATCH', 'UNRESOLVED_ITEMS_MISMATCH', 'NOT_TIMED_OUT_OF_PHASE2_SCOPE'
ELIG, INELIG, UNRES = 'ELIGIBLE_ASOF', 'INELIGIBLE_NO_EARLIER_RESOLVED_PRIMARY', 'UNRESOLVED_AVAILABILITY'
HOLIDAYS = {'2024-01-01', '2024-01-15', '2024-02-19', '2024-05-27', '2024-06-19', '2024-07-04', '2024-09-02', '2024-10-14', '2024-11-11',
            '2024-11-28', '2024-12-25', '2025-01-01', '2025-01-20', '2025-02-17', '2025-05-26', '2025-06-19', '2025-07-04', '2025-09-01',
            '2025-10-13', '2025-11-11', '2025-11-27', '2025-12-25', '2026-01-01', '2026-01-19', '2026-02-16', '2026-05-25', '2026-06-19',
            '2026-07-03', '2026-09-07', '2026-10-12', '2026-11-11', '2026-11-26', '2026-12-25', '2025-01-09', '2025-12-24', '2025-12-26'}
FORBIDDEN_KEYS = ('return', 'pnl', 'equity', 'sharpe', 'coef', 'alpha', 'sol_close', 'feature', 'drift')


def sha(b):
    return hashlib.sha256(b).hexdigest()


def sha_file(p):
    return sha(open(p, 'rb').read())


def jdump(o):
    return json.dumps(o, sort_keys=True, separators=(',', ':')).encode()


def biz(d):
    return d.weekday() < 5 and d.isoformat() not in HOLIDAYS


def next_biz(d):
    d += datetime.timedelta(days=1)
    while not biz(d):
        d += datetime.timedelta(days=1)
    return d


def day(s):
    return datetime.date.fromisoformat(s)


def utc_digits(local_str):
    """Independent ET -> UTC conversion with zoneinfo (fold=0), as acceptanceDateTime digits."""
    loc = datetime.datetime.strptime(local_str, '%Y-%m-%d %H:%M:%S').replace(tzinfo=NY)
    return loc.astimezone(UTC).strftime('%Y-%m-%dT%H:%M:%S.000Z')


def et_digits(local_str):
    return local_str.replace(' ', 'T') + '.000Z'


def shift8_digits(local_str):
    """Digits 8 h after the Eastern wall clock: semantics outside every candidate reading."""
    loc = datetime.datetime.strptime(local_str, '%Y-%m-%d %H:%M:%S') + datetime.timedelta(hours=8)
    return loc.strftime('%Y-%m-%dT%H:%M:%S.000Z')


# ---------------- synthetic worlds ----------------
def cik(n):
    return '%010d' % (1900000 + n)


A, B, C, D, E, F, G1, G2, H, I, J, K, L1, L2 = [cik(n) for n in range(1, 15)]
P_ITEMS, C_ITEMS = ['1.01', '3.02', '9.01'], ['8.01', '9.01']


def spec(key, ciks, fd, items, acc, docs=2, exp=None, sub=None, ftypes=None):
    """acc: ET wall time 'YYYY-MM-DD HH:MM:SS', '' for a missing acceptance; sub overrides the submissions row."""
    return {'key': key, 'ciks': ciks, 'fd': fd, 'items': items, 'acc': acc, 'docs': docs, 'exp': exp, 'sub': sub or {}, 'ftypes': ftypes}


def baseline_specs():
    """Acceptance strings are Eastern wall clock; the reading-robust REGULAR window is [11:00:00, 17:30:00] on EST dates and
    [10:00:00, 16:30:00] on EDT dates (digits), with the filing date equal to the acceptance date."""
    s = [
        spec('A1', [A], '2025-02-10', C_ITEMS, '2025-02-10 12:30:00', exp=(CO, UNTIMED, '')),          # before A's first primary
        spec('A2', [A], '2025-03-03', P_ITEMS, '2025-03-03 16:05:23', docs=3, exp=(P, REG, '')),
        spec('A3', [A], '2025-03-03', C_ITEMS, '2025-03-03 16:40:00', exp=(CO, UNTIMED, '')),          # same file date as A2
        spec('A4', [A], '2025-03-20', C_ITEMS, '2025-03-20 12:15:00', exp=(CS, REG, ELIG)),
        spec('N1', [A], '2025-10-07', C_ITEMS, '2025-10-07 08:00:00', exp=(CS, DEP, UNRES)),           # morning: reading-dependent
        spec('B1', [B], '2025-04-08', P_ITEMS, '2025-04-07 17:45:10', exp=(P, DEP, '')),              # late; next-day filing date
        spec('B2', [B], '2025-04-15', C_ITEMS, '2025-04-15 10:00:00', exp=(CS, REG, INELIG)),          # only earlier primary unresolved
        spec('B3', [B], '2025-05-12', P_ITEMS, '2025-05-12 12:30:00', exp=(P, REG, '')),
        spec('B4', [B], '2025-05-19', C_ITEMS, '2025-05-19 12:00:00', exp=(CS, REG, ELIG)),
        spec('C1', [C], '2025-06-02', P_ITEMS, '2025-06-03 13:10:00', exp=(P, ADJ, '')),              # adjusted date under every reading
        spec('D1', [D], '2025-07-09', P_ITEMS, '2025-07-08 17:20:00', exp=(P, DEP, '')),              # before-cutoff vs EST-late
        spec('D2', [D], '2025-07-15', P_ITEMS, '2025-07-15 16:30:00', exp=(P, REG, '')),              # EDT upper robust edge
        spec('D3', [D], '2025-07-22', P_ITEMS, '2025-07-22 16:30:01', exp=(P, DEP, '')),              # one second past it
        spec('D4', [D], '2025-08-05', P_ITEMS, '2025-07-29 21:30:00', exp=(P, DEP, '')),              # after 17:30, date a week later
        spec('D5', [D], '2025-12-15', P_ITEMS, '2025-12-15 17:30:00', exp=(P, REG, '')),              # EST upper robust edge
        spec('D6', [D], '2025-12-16', P_ITEMS, '2025-12-16 17:30:01', exp=(P, DEP, '')),
        spec('E1', [E], '2025-08-19', P_ITEMS, '', exp=(P, MISS, '')),
        spec('E2', [E], '2025-03-11', P_ITEMS, '2025-03-11 12:00:00', exp=(P, OLD, ''), sub={'where': 'files'}),
        spec('E3', [E], '2025-09-10', P_ITEMS, '2025-09-10 12:00:00', exp=(P, NF, ''), sub={'where': 'none'}),
        spec('F1', [F], '2025-09-16', P_ITEMS, '2025-09-16 12:00:00', exp=(P, ITEMS, ''), sub={'items': '7.01,9.01'}),
        spec('F2', [F], '2025-09-23', P_ITEMS, '2025-09-23 12:00:00', exp=(P, FORM, ''), sub={'form': '8-K/A'}),
        spec('F3', [F], '2025-10-20', P_ITEMS, '2025-10-20 12:00:00', exp=(P, DATE, ''), sub={'filingDate': '2025-10-21'}),
        spec('G1a', [G1, G2], '2025-11-03', P_ITEMS, '2025-11-03 17:30:00', exp=(P, REG, '')),        # EST day after the fall change
        spec('G2a', [G2], '2025-11-10', C_ITEMS, '2025-11-10 12:00:00', exp=(CS, NFETCH, UNRES)),
        spec('H1', [H], '2026-01-13', P_ITEMS, '2026-01-13 13:00:00', docs=3, exp=(P, REG, ''),
             ftypes=[('8-K', '8-K'), ('EX-10.1', 'SECURITIES PURCHASE AGREEMENT (CLOSING SUBJECT TO CONDITIONS)'), ('EX-99.1', 'PRESS RELEASE')]),
        spec('H2', [H], '2026-01-20', P_ITEMS, '2026-01-20 11:15:00', docs=2, exp=(P, REG, ''),
             ftypes=[('8-K', '8-K'), ('EX-10.1', 'TOKEN PURCHASE AGREEMENT - IN-KIND LOCKED SOL VIA OTC')]),
        spec('H3', [H], '2026-02-03', C_ITEMS, '2026-02-03 14:00:00', exp=(CS, REG, ELIG)),
        spec('J1', [J], '2025-03-07', P_ITEMS, '2025-03-07 17:29:59', exp=(P, REG, '')),              # last EST Friday before DST
        spec('J2', [J], '2026-03-09', P_ITEMS, '2026-03-09 10:00:00', exp=(P, REG, '')),              # EDT lower robust edge
        spec('J3', [J], '2026-03-10', P_ITEMS, '2026-03-10 09:59:59', exp=(P, DEP, '')),              # one second before it
        spec('K1', [K], '2025-01-09', P_ITEMS, '2025-01-09 10:00:00', exp=(P, HOURS, '')),            # EDGAR closure day
        spec('K2', [K], '2025-08-12', P_ITEMS, '2025-08-12 03:30:00', exp=(P, HOURS, '')),
        spec('L1a', [L1], '2026-04-07', P_ITEMS, '2026-04-07 14:00:00', exp=(P, REG, '')),
        spec('L2a', [L2], '2026-04-14', P_ITEMS, '2026-04-14 15:00:00', exp=(P, REG, '')),
        spec('LJ', [L1, L2], '2026-04-21', P_ITEMS, '2026-04-21 12:00:00', exp=(P, CONFLICT, ''), sub={'conflict_cik': L2, 'conflict_acc': '2026-04-21 12:00:05'}),
    ]
    d0 = datetime.date(2025, 1, 14)
    for n in range(21):                                    # other-issuer comparators (counted, never timed)
        d = d0 + datetime.timedelta(days=29 * n)
        while not biz(d):
            d += datetime.timedelta(days=1)
        s.append(spec('I%02d' % n, [I], d.isoformat(), ['7.01', '9.01'], d.isoformat() + ' 08:05:00', exp=(CO, UNTIMED, '')))
    return s


EXTRA_DOCS = [  # excluded by form / window (counted): an 8-K/A and a document dated before the window
    {'adsh': '0001900001-25-900001', 'ciks': [A], 'fd': '2025-03-05', 'form': '8-K/A', 'items': P_ITEMS, 'n': 2},
    {'adsh': '0001900010-24-900002', 'ciks': [I], 'fd': '2024-12-31', 'form': '8-K', 'items': C_ITEMS, 'n': 2},
]
TIMES = ['06:12:10', '07:45:00', '08:30:15', '09:05:44', '10:20:00', '12:00:01', '13:33:33', '15:59:59', '16:30:00', '17:05:12',
         '18:10:00', '19:45:30', '20:30:00', '21:15:00', '21:59:00']
MID_TIMES = ['11:00:00', '11:30:00', '12:15:00', '13:00:00', '13:45:00', '14:30:00', '14:59:59']
CAL_FORMS = ['4', '8-K', '10-Q', '4', 'S-3', '424B5', '4', '10-K', 'SC 13G', 'DEF 14A']


def calibration(ciks, per, times, start=None):
    """Ordinary registrant filings of the fetched issuers since 2024 (acceptance inside EDGAR hours, consistent dates)."""
    out = {}
    seq = 0
    for ci, c in enumerate(ciks):
        rows = []
        d = (start or {}).get(c) or (datetime.date(2024, 2, 5) + datetime.timedelta(days=3 * ci))
        for k in range(per):
            while not biz(d):
                d += datetime.timedelta(days=1)
            t = times[(k + ci) % len(times)]
            form = CAL_FORMS[(k + 2 * ci) % len(CAL_FORMS)]
            same = t <= '17:30:00' or form in ('3', '4', '5', 'SC 13G')
            fd = d if same else next_biz(d)
            seq += 1
            rows.append({'an': '0009999999-%02d-%06d' % (d.year % 100, seq), 'fd': fd.isoformat(), 'acc': d.isoformat() + ' ' + t,
                         'form': form, 'items': '2.02,9.01' if form == '8-K' else ''})
            d += datetime.timedelta(days=13)
        out[c] = rows
    return out


def world(name):
    w = {'name': name, 'encoding': 'ET', 'specs': [], 'extra': [], 'calib_per': 40, 'times': TIMES}
    if name in ('baseline', 'baseline_utc'):
        w['specs'], w['extra'] = baseline_specs(), EXTRA_DOCS
        w['encoding'] = 'UTC' if name == 'baseline_utc' else 'ET'
        w['calib_start'] = {E: datetime.date(2025, 7, 1)}           # E's recent response starts after E2: E2 is outside coverage
    elif name == 'bad_semantics':
        w['encoding'] = 'SHIFT8'
        w['specs'] = [spec('S%d' % n, [cik(50 + n)], d, P_ITEMS, d + ' 12:30:00', exp=None)
                      for n, d in enumerate(['2025-02-04', '2025-05-06', '2025-09-09'])]
    elif name == 'tz_ambiguous':
        w['times'], w['calib_per'] = MID_TIMES, 30
        w['specs'] = [spec('M%d' % n, [cik(30 + n)], d, P_ITEMS, d + ' 12:30:00', exp=(P, REG, ''))
                      for n, d in enumerate(['2025-02-04', '2025-05-06', '2025-09-09'])]
    elif name == 'tz_few_rows':
        w['calib_per'] = 0
        w['specs'] = [spec('N%d' % n, [cik(40 + n)], d, P_ITEMS, d + ' 12:30:00', exp=(P, REG, ''))
                      for n, d in enumerate(['2025-02-04', '2025-05-06'])]
    elif name in ('budget_edge', 'budget_over'):
        k = 19 if name == 'budget_edge' else 20
        w['calib_per'] = 10
        d = datetime.date(2025, 2, 3)
        for n in range(k):
            while not biz(d):
                d += datetime.timedelta(days=1)
            w['specs'].append(spec('Q%02d' % n, [cik(100 + n)], d.isoformat(), P_ITEMS, d.isoformat() + ' 13:00:00', exp=(P, REG, '')))
            d += datetime.timedelta(days=17)
    elif name == 'zero_hits':
        pass
    elif name == 'no_primary':
        w['specs'] = [spec('R%d' % n, [cik(200 + n)], d, C_ITEMS, d + ' 10:00:00', exp=(CO, UNTIMED, ''))
                      for n, d in enumerate(['2025-03-04', '2025-06-10', '2026-02-10'])]
    else:
        raise ValueError(name)
    seq = {}
    for s in w['specs']:
        c = s['ciks'][0]
        seq[c] = seq.get(c, 0) + 1
        s['adsh'] = '%s-%02d-%06d' % (c, int(s['fd'][2:4]), seq[c])
    return w


def efts_docs(w):
    docs = []
    for s in w['specs']:
        ft = s['ftypes'] or [('8-K', '8-K')] + [('EX-99.%d' % j, 'PRESS RELEASE') for j in range(1, s['docs'])]
        for j, (t, desc) in enumerate(ft):
            src = {'ciks': list(s['ciks']), 'display_names': ['Synthetic Issuer %s  (CIK %s)' % (c, c) for c in s['ciks']],
                   'file_date': s['fd'], 'form': '8-K', 'root_forms': ['8-K'], 'adsh': s['adsh'], 'file_type': t, 'file_description': desc,
                   'items': list(s['items']), 'sequence': j + 1, 'period_ending': s['fd'], 'biz_states': ['NY'], 'sics': ['7372'],
                   'inc_states': ['DE'], 'file_num': ['001-%05d' % (int(s['ciks'][0]) % 99999)], 'film_num': ['25%06d' % j], 'xsl': None,
                   'biz_locations': ['New York, NY']}
            docs.append({'_index': 'edgar_file', '_id': '%s:d%d-%s.htm' % (s['adsh'], j, s['adsh'][-6:]), '_score': 3.5, '_source': src})
    for x in w['extra']:
        for j in range(x['n']):
            src = {'ciks': list(x['ciks']), 'display_names': [], 'file_date': x['fd'], 'form': x['form'], 'root_forms': ['8-K'],
                   'adsh': x['adsh'], 'file_type': '8-K' if j == 0 else 'EX-99.1', 'file_description': '', 'items': list(x['items'])}
            docs.append({'_index': 'edgar_file', '_id': '%s:x%d.htm' % (x['adsh'], j), '_score': 1.5, '_source': src})
    docs.sort(key=lambda h: sha(h['_id'].encode()))       # stand-in for relevance order
    return docs


def efts_bodies(w, mods):
    docs = efts_docs(w)
    if mods.get('docs_disagree_ciks'):
        for h in docs:
            if h['_source']['adsh'] == w['specs'][1]['adsh'] and h['_id'].split(':')[1].startswith('d1'):
                h['_source']['ciks'] = [B]
    if mods.get('malformed_source'):
        del docs[5]['_source']['items']
    if mods.get('items_comma_joined'):
        for h in docs:
            h['_source']['items'] = [','.join(h['_source']['items'])]
    for mk, tok in (('items_leading_zero', '03.02'), ('items_section_13', '13.02'), ('items_unicode_digits', '\u0663.\u0660\u0662')):
        if mods.get(mk):
            for h in docs:
                if h['_source']['adsh'] == w['specs'][1]['adsh']:
                    h['_source']['items'] = [tok if x == '3.02' else x for x in h['_source']['items']]
    if mods.get('items_empty'):
        for h in docs:
            if h['_source']['adsh'] == w['specs'][1]['adsh']:
                h['_source']['items'] = []
    if mods.get('file_type_newline'):
        for h in docs:
            if h['_source']['adsh'] == w['specs'][1]['adsh'] and h['_id'].split(':')[1].startswith('d1'):
                h['_source']['file_type'] = 'EX-99.1\nINJECTED ROW,1,2;3"x'
    total = len(docs)
    pages = [docs[i:i + 100] for i in range(0, total, 100)] or [[]]
    if mods.get('duplicate_id'):
        pages[1][0] = copy.deepcopy(pages[0][0])
    if mods.get('missing_hit'):
        pages[1] = pages[1][1:]
    bodies = []
    for n, pg in enumerate(pages):
        b = {'took': 9, 'timed_out': False, '_shards': {'total': 5, 'successful': 5, 'skipped': 0, 'failed': 0},
             'hits': {'total': {'value': total, 'relation': 'eq'}, 'max_score': 3.5, 'hits': pg},
             'aggregations': {'form_filter': {'buckets': [{'key': '8-K', 'doc_count': total}]}},
             'query': {'from': 100 * n, 'size': 100, 'query': {'bool': {'must': [{'query_string': {'query': '"Solana treasury" OR "SOL treasury"'}}]}}}}
        if mods.get('timed_out') and n == len(pages) - 1:
            b['timed_out'] = True
        if mods.get('timed_out_missing') and n == 0:
            del b['timed_out']
        if mods.get('shard_failed') and n == 0:
            b['_shards'] = {'total': 5, 'successful': 4, 'skipped': 0, 'failed': 1}
        if mods.get('shard_failures_listed') and n == 0:
            b['_shards'] = {'total': 5, 'successful': 5, 'skipped': 0, 'failed': 0, 'failures': [{'shard': 3, 'reason': {'type': 'synthetic'}}]}
        if mods.get('shard_sum') and n == len(pages) - 1:
            b['_shards'] = {'total': 5, 'successful': 3, 'skipped': 1, 'failed': 0}
        if mods.get('shards_missing') and n == 0:
            del b['_shards']
        if mods.get('shards_impossible') and n == 0:
            b['_shards'] = {'total': 5, 'successful': 6, 'skipped': -1, 'failed': 0}
        if mods.get('shards_skipped_counted') and n == 0:
            b['_shards'] = {'total': 5, 'successful': 5, 'skipped': 2, 'failed': 0}
        if mods.get('relation_gte') and n == 0:
            b['hits']['total']['relation'] = 'gte'
        if mods.get('total_changes') and n == 1:
            b['hits']['total']['value'] = total + 1
        bodies.append(jdump(b))
    return bodies


def subm_body(w, c, mods):
    enc = {'UTC': utc_digits, 'SHIFT8': shift8_digits}.get(w['encoding'], et_digits)
    rows, files = [], []
    for s in w['specs']:
        if c not in s['ciks']:
            continue
        where = s['sub'].get('where_by_cik', {}).get(c, s['sub'].get('where', 'recent'))
        if where == 'files':
            files.append({'name': 'CIK%s-submissions-001.json' % c, 'filingCount': 50, 'filingFrom': '2025-01-01', 'filingTo': '2025-06-30'})
            continue
        if where == 'none':
            continue
        acc = s['acc']
        if s['sub'].get('conflict_cik') == c:
            acc = s['sub']['conflict_acc']
        rows.append({'an': s['adsh'], 'fd': s['sub'].get('filingDate', s['fd']), 'acc': acc, 'form': s['sub'].get('form', '8-K'),
                     'items': s['sub'].get('items', ','.join(s['items']))})
    rows += w['calib'].get(c, [])
    rows.sort(key=lambda r: (r['acc'] or '0000', r['an']), reverse=True)
    if mods.get('bad_acceptance_format') and c == w['fetch'][0]:
        rows[0] = dict(rows[0], acc_raw=rows[0]['acc'])
    cols = {k: [] for k in ('accessionNumber', 'filingDate', 'reportDate', 'acceptanceDateTime', 'act', 'form', 'fileNumber', 'filmNumber',
                            'items', 'size', 'isXBRL', 'isInlineXBRL', 'primaryDocument', 'primaryDocDescription')}
    for n, r in enumerate(rows):
        cols['accessionNumber'].append(r['an'])
        cols['filingDate'].append(r['fd'])
        cols['reportDate'].append('')
        cols['acceptanceDateTime'].append(r['acc_raw'] if 'acc_raw' in r else (enc(r['acc']) if r['acc'] else ''))
        cols['act'].append('34')
        cols['form'].append(r['form'])
        cols['fileNumber'].append('001-%05d' % (int(c) % 99999))
        cols['filmNumber'].append('25%06d' % n)
        cols['items'].append(r['items'])
        cols['size'].append(10000 + n)
        cols['isXBRL'].append(1)
        cols['isInlineXBRL'].append(1)
        cols['primaryDocument'].append('d0-%s.htm' % r['an'][-6:])
        cols['primaryDocDescription'].append(r['form'])
    cik_field = str(int(c))
    if mods.get('cik_mismatch') and c == w['fetch'][1]:
        cik_field = str(int(c) + 1)
    if mods.get('cik_underscored') and c == w['fetch'][1]:
        cik_field = '{:_}'.format(int(c))                                  # int() accepts it; an ASCII digit rule does not
    if mods.get('cik_arabic_indic') and c == w['fetch'][1]:
        cik_field = ''.join(chr(0x660 + int(d)) for d in str(int(c)))
    if c == A and cols['acceptanceDateTime']:
        if mods.get('acceptance_feb30'):
            cols['acceptanceDateTime'][-1] = '2025-02-30T12:00:00.000Z'
        if mods.get('acceptance_hour24'):
            cols['acceptanceDateTime'][-1] = '2025-03-03T24:00:00.000Z'
        if mods.get('acceptance_year_9999'):
            cols['acceptanceDateTime'][-1] = '9999-12-31T23:59:59.000Z'
        if mods.get('acceptance_year_0001'):
            cols['acceptanceDateTime'][-1] = '0001-01-01T00:00:01.000Z'
    body = {'cik': cik_field, 'entityType': 'operating', 'name': 'Synthetic Issuer %s' % c, 'tickers': [], 'exchanges': [],
            'filings': {'recent': cols, 'files': files}}
    if mods.get('files_key_missing') and c == E:
        del body['filings']['files']
    return jdump(body)


def iso(t):
    return datetime.datetime.fromtimestamp(t, UTC).isoformat()


def receipts(bodies, reqs, send0, spacing, mono0, ua=True):
    out = []
    for n, (body, rq) in enumerate(zip(bodies, reqs)):
        s, sm = send0 + spacing * n, mono0 + spacing * n
        r = {'body_file': 'raw/%02d.body' % n, 'bytes': len(body), 'eof': True, 'error': None, 'gap_start_s': None if n == 0 else spacing,
             'headers': {}, 'id': rq['id'], 'index': n, 'json_parse_success': True, 'method': 'GET', 'raw_response_sha256': sha(body),
             'recv_mono': sm + 0.25, 'recv_utc': iso(s + 0.25), 'response_url': rq['url'], 'saved_bytes': len(body), 'send_mono': sm,
             'send_utc': iso(s), 'status': 200, 'url': rq['url']}
        if ua:
            r['user_agent_declared'] = True
        out.append(r)
    return out


def write_run(run, bodies, recs, elapsed, write_stopped=True):
    os.makedirs(os.path.join(run, 'raw'))
    for n, b in enumerate(bodies):
        open(os.path.join(run, 'raw', '%02d.body' % n), 'wb').write(b)
    open(os.path.join(run, 'receipts.ndjson'), 'wb').write(b''.join(jdump(r) + b'\n' for r in recs))
    if write_stopped:
        open(os.path.join(run, 'STOPPED.json'), 'wb').write(jdump({'bytes': sum(len(b) for b in bodies), 'elapsed_s': elapsed, 'no_retry': True,
                                                                  'reads': len(recs), 'reason': 'COMPLETED'}) + b'\n')


P1_SEND0 = 1795395600.25          # 2026-11-23T01:00:00.25Z (fixed fixture epoch)


def setup(work, name, w, frozen_cfg, plan_bytes, mods):
    root = os.path.join(work, name, 'data')
    cfg = copy.deepcopy(frozen_cfg)
    for ev in cfg['evidence']:
        p = os.path.join(root, ev['path'])
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, 'wb').write(('{"fixture_stand_in_for": "%s"}\n' % ev['path']).encode())
        ev['sha256'] = sha_file(p)
    if mods.get('evidence_pin_mismatch'):
        open(os.path.join(root, cfg['evidence'][0]['path']), 'ab').write(b' ')
    pp = os.path.join(root, cfg['plan']['path'])
    os.makedirs(os.path.dirname(pp), exist_ok=True)
    open(pp, 'wb').write(plan_bytes)
    cfg['plan']['sha256'] = sha(plan_bytes)
    plan = json.loads(plan_bytes)
    if mods.get('phase1_partial_no_receipts'):
        os.makedirs(os.path.join(root, cfg['phase1_run_dir'], 'raw'))
        open(os.path.join(root, cfg['phase1_run_dir'], 'raw', '00.body'), 'wb').write(efts_bodies(w, {})[0])
    elif not mods.get('phase1_missing'):
        bodies = efts_bodies(w, mods)
        recs = receipts(bodies, plan['phase1']['requests'], P1_SEND0, 0.5 if mods.get('phase1_short_gap') else 1.15, 500000.0,
                        ua=not mods.get('phase1_ua_missing'))
        if mods.get('receipt_no_method'):
            del recs[0]['method']
        write_run(os.path.join(root, cfg['phase1_run_dir']), bodies, recs, 70.0 if mods.get('combined_time') else 2.5)
    cpath = os.path.join(work, name, 'inputs-fixture.json')
    open(cpath, 'w').write(json.dumps(cfg, indent=2) + '\n')
    return root, cfg, cpath


def run(code, cmd, root, cpath, out):
    p = subprocess.run([sys.executable, '-B', '-I', code, cmd, '--data-root', root, '--inputs', cpath, '--out', out],
                       capture_output=True, text=True, timeout=600)
    if p.returncode != 0:
        raise RuntimeError('p008m %s failed: %s' % (cmd, p.stderr[-3000:]))
    return json.load(open(os.path.join(out, '%s-008M.json' % ('plan2-status' if cmd == 'plan2' else 'metadata'))))


def phase2(root, cfg, w, plan2_dir, mods):
    plan = json.load(open(os.path.join(plan2_dir, 'phase2-request-plan-008M.json')))
    reqs = list(plan['requests'])
    w['fetch'] = [r['url'].split('CIK')[1][:10] for r in reqs]
    w['calib'] = calibration(w['fetch'], w['calib_per'], w['times'], w.get('calib_start'))
    bodies = [subm_body(w, c, mods) for c in w['fetch']]
    if mods.get('phase2_order_swapped'):
        reqs[0], reqs[1] = reqs[1], reqs[0]
        bodies[0], bodies[1] = bodies[1], bodies[0]
    if mods.get('phase2_extra_request'):
        reqs.append({'id': 'sec-submissions-CIK%s' % G2, 'method': 'GET', 'url': 'https://data.sec.gov/submissions/CIK%s.json' % G2})
        bodies.append(subm_body(w, G2, {}))
    p1 = [json.loads(x) for x in open(os.path.join(root, cfg['phase1_run_dir'], 'receipts.ndjson'))]
    send0 = datetime.datetime.fromisoformat(p1[-1]['send_utc']).timestamp() + 400.5
    recs = receipts(bodies, reqs, send0, 6.0 if mods.get('combined_time') else 1.12, 900000.0, ua=not mods.get('phase2_ua_missing'))
    if mods.get('phase2_redirect'):
        recs[2]['response_url'] = recs[2]['url'].replace('https://data.sec.gov', 'https://www.sec.gov')
    if not mods.get('phase2_missing'):
        write_run(os.path.join(root, cfg['phase2_run_dir']), bodies, recs, 1.12 * len(reqs) + 0.5)
    return plan


def read_csv(path):
    lines = open(path).read().rstrip('\n').split('\n')
    head = lines[0].split(',')
    return [dict(zip(head, ln.split(','))) for ln in lines[1:]]


def keys_of(o, acc):
    if isinstance(o, dict):
        for k, v in o.items():
            acc.add(k)
            keys_of(v, acc)
    elif isinstance(o, list):
        for v in o:
            keys_of(v, acc)
    return acc


def summary(res, out):
    s = {'status': res['status'], 'problem_keys': sorted(res['problems']), 'results_canonical_sha256': res['results_canonical_sha256'],
         'outputs_sha256': res['outputs_sha256']}
    for k in ('counts', 'acceptance_reading_diagnostic', 'denominators', 'coverage_by_cik', 'enumeration'):
        if k in res:
            s[k] = res[k]
    return s


def case(code, work, protocol_dir, frozen_cfg, plan_bytes, name, wname, mods=None, do_meta=True):
    mods = mods or {}
    w = world(wname)
    root, cfg, cpath = setup(work, name, w, frozen_cfg, plan_bytes, mods)
    o1 = os.path.join(work, name, 'plan2-out')
    r1 = run(code, 'plan2', root, cpath, o1)
    res = {'plan2': r1, 'world': w, 'root': root, 'cfg': cfg, 'cpath': cpath}
    if do_meta:
        if r1['status'] == 'PHASE2_PLAN_READY' or mods.get('phase2_unplanned'):
            if r1['status'] == 'PHASE2_PLAN_READY':
                phase2(root, cfg, w, o1, mods)
            else:
                run_dir = os.path.join(root, cfg['phase2_run_dir'])
                write_run(run_dir, [b'{}'], receipts([b'{}'], [{'id': 'x', 'url': 'https://data.sec.gov/submissions/CIK0000000001.json'}],
                                                     P1_SEND0 + 500.0, 1.2, 1.0), 0.3)
        o2 = os.path.join(work, name, 'metadata-out')
        res['meta'] = run(code, 'metadata', root, cpath, o2)
        res['meta_out'] = o2
        res['table'] = read_csv(os.path.join(o2, 'accessions-008M.csv')) if os.path.exists(os.path.join(o2, 'accessions-008M.csv')) else None
    return res


def assign_adsh(w):
    seq = {}
    for s in w['specs']:
        c = s['ciks'][0]
        seq[c] = seq.get(c, 0) + 1
        s['adsh'] = '%s-%02d-%06d' % (c, int(s['fd'][2:4]), seq[c])
    return w


def case_world(code, work, frozen_cfg, plan_bytes, name, w, mods):
    """case() for an explicit world object (adsh already assigned)."""
    root, cfg, cpath = setup(work, name, w, frozen_cfg, plan_bytes, mods)
    o1 = os.path.join(work, name, 'plan2-out')
    r1 = run(code, 'plan2', root, cpath, o1)
    res = {'plan2': r1, 'world': w, 'root': root, 'cfg': cfg, 'cpath': cpath, 'table': None}
    if r1['status'] == 'PHASE2_PLAN_READY':
        phase2(root, cfg, w, o1, mods)
    o2 = os.path.join(work, name, 'metadata-out')
    res['meta'] = run(code, 'metadata', root, cpath, o2)
    res['meta_out'] = o2
    if os.path.exists(os.path.join(o2, 'accessions-008M.csv')):
        res['table'] = read_csv(os.path.join(o2, 'accessions-008M.csv'))
    return res


def expected_ok(res):
    """Every planted accession gets exactly its planted role, availability class and as-of status."""
    if res.get('table') is None:
        return ['no accession table (status %s)' % res.get('meta', {}).get('status')]
    rows = {r['adsh']: r for r in res['table']}
    bad = []
    for s in res['world']['specs']:
        r = rows.get(s['adsh'])
        got = None if r is None else (r['role'], r['availability'], r['asof_comparator'])
        if got != s['exp']:
            bad.append((s['key'], got, s['exp']))
    return bad


def invariants(res):
    """Permanent gates, honest labels, metadata only."""
    bad = []
    for part in ('plan2', 'meta'):
        r = res.get(part)
        if r is None:
            continue
        if any(v['status'] != 'DATA_GATED' for v in r['permanent_gates'].values()) or r['event_class_gate']['status'] != 'DATA_GATED':
            bad.append(part + ': a permanent gate is not DATA_GATED')
        if r.get('real_outcomes_computed') is not False or r.get('prices_read') is not False:
            bad.append(part + ': outcome flags')
        ks = keys_of(r, set())
        hit = sorted(k for k in ks if any(f in k.lower() for f in FORBIDDEN_KEYS))
        if hit:
            bad.append(part + ': outcome-like keys ' + ','.join(hit))
    for row in res.get('table') or []:
        if row['role'] == P and (row['event_label'] != LABEL_P or row['event_class'] != EVENT_CLASS):
            bad.append('primary label ' + row['adsh'])
        if 'VERIFIED' in row['availability'].replace('UNVERIFIED', ''):
            bad.append('verified availability ' + row['adsh'])
        if row['availability'] != REG and (row['decision_utc'] or row['assumed_available_utc']):
            bad.append('unresolved row has a decision ' + row['adsh'])
        if (row['public_availability'] == 'ASSUMED_LAG_UNVERIFIED') != (row['availability'] == REG) or \
                row['public_availability'] not in ('ASSUMED_LAG_UNVERIFIED', 'UNKNOWN'):
            bad.append('public availability status ' + row['adsh'])
        if row['matched_current_index'] != '1' or row['financing'] != ('UNVERIFIED' if row['role'] == P else ''):
            bad.append('matched/financing status ' + row['adsh'])
        if row['availability'] == REG and row['timing_basis'] != 'READING_ROBUST':
            bad.append('regular row not reading-robust ' + row['adsh'])
    for part in ('plan2', 'meta'):
        r = res.get(part) or {}
        if 'acceptance_reading_diagnostic' in r and r['acceptance_reading_diagnostic'].get('used_for_classification') is not False:
            bad.append(part + ': reading diagnostic used for classification')
        if 'chosen' in keys_of(r, set()):
            bad.append(part + ': a reading was chosen')
    return bad


def oracle_class(raw, fd):
    """Independent implementation (zoneinfo, the test's own calendar) of the v1.1 reading-robust rule: returns (availability,
    classes_by_reading, decision_utc)."""
    if raw == '':
        return MISS, '', ''
    digits = datetime.datetime.strptime(raw[:19], '%Y-%m-%dT%H:%M:%S')
    fdd = day(fd)
    got = []
    for r in ('ET', 'EST', 'UTC'):
        if r == 'ET':
            wall, u = digits, digits.replace(tzinfo=NY).astimezone(UTC)
        else:
            u = (digits + datetime.timedelta(hours=5) if r == 'EST' else digits).replace(tzinfo=UTC)
            wall = u.astimezone(NY).replace(tzinfo=None)
        t = wall.time()
        if not (biz(wall.date()) and datetime.time(6) <= t <= datetime.time(22, 0, 59, 999999)):
            c = 'HOURS'
        elif t <= datetime.time(17, 30):
            c = 'REG' if fdd == wall.date() else 'ADJ'
        else:
            c = 'LATE' if fdd in (wall.date(), next_biz(wall.date())) else 'ADJ'
        got.append((r, c, u))
    s = '|'.join('%s:%s' % (r, c) for r, c, u in got)
    cs = set(c for r, c, u in got)
    if cs == {'REG'}:
        def dec_of(x):
            a = x + datetime.timedelta(seconds=5400)
            d0 = a.replace(hour=0, minute=0, second=0, microsecond=0)
            return d0 if a == d0 else d0 + datetime.timedelta(days=1)
        decs = set(dec_of(u) for r, c, u in got)
        if len(decs) != 1:
            return 'ORACLE_INVARIANT_BROKEN', s, ''
        return REG, s, decs.pop().strftime('%Y-%m-%dT%H:%M:%SZ')
    if len(cs) == 1:
        return {'HOURS': HOURS, 'ADJ': ADJ, 'LATE': LATE}[cs.pop()], s, ''
    return DEP, s, ''


def oracle_disagreements(res):
    """Every timed, found and source-consistent row against the independent oracle."""
    if res.get('table') is None:
        return ['no table']
    bad = []
    for r in res['table']:
        if r['submissions'] != 'FOUND' or r['availability'] in (FORM, DATE, ITEMS):
            continue
        want = oracle_class(r['acceptance_raw'], r['filing_date_submissions'])
        got = (r['availability'], r['classes_by_reading'], r['decision_utc'])
        if want != got:
            bad.append((r['adsh'], got, want))
    return bad


def load_module(path):
    spec = importlib.util.spec_from_file_location('p008m_under_test', path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def tz_crosscheck(mod):
    """p008m's own Eastern-time rules against zoneinfo: every hour 2024-2026 (UTC->ET) and every business-day minute grid point
    used by the classifier (ET->UTC at 06:00, 17:29:59, 17:30:00, 17:30:01, 22:00)."""
    bad = 0
    t = datetime.datetime(2024, 1, 1, tzinfo=UTC)
    while t < datetime.datetime(2027, 1, 1, tzinfo=UTC):
        if mod.utc_to_et(t) != t.astimezone(NY).replace(tzinfo=None):
            bad += 1
        t += datetime.timedelta(hours=1)
    d = datetime.date(2024, 1, 1)
    n = 0
    while d < datetime.date(2027, 1, 1):
        if d.weekday() < 5:
            for hh, mm, ss in ((6, 0, 0), (17, 29, 59), (17, 30, 0), (17, 30, 1), (22, 0, 0)):
                loc = datetime.datetime(d.year, d.month, d.day, hh, mm, ss)
                n += 1
                if mod.et_to_utc(loc) != loc.replace(tzinfo=NY).astimezone(UTC):
                    bad += 1
        d += datetime.timedelta(days=1)
    return bad, n


def main():
    args = dict(zip(sys.argv[1::2], sys.argv[2::2]))
    pdir, work, out = args['--protocol-dir'], args['--work'], args['--out']
    os.makedirs(work)
    code = os.path.join(pdir, CODE)
    src = open(code, 'rb').read()
    frozen_cfg = json.load(open(os.path.join(pdir, INPUTS)))
    plan_bytes = open(os.path.join(pdir, PLAN), 'rb').read()
    checks, cases, every = {}, {}, []

    def C(name, ok):
        checks[name] = bool(ok)

    def keep(name, res):
        cases[name] = {'plan2': summary(res['plan2'], None), 'metadata': summary(res['meta'], None) if 'meta' in res else None}
        every.append(res)
        return res

    go = lambda name, wname, mods=None, do_meta=True: keep(name, case(code, work, pdir, frozen_cfg, plan_bytes, name, wname, mods, do_meta))

    # 1. baseline (Eastern wall-clock acceptance digits)
    b = go('baseline', 'baseline')
    C('baseline_status_accepted', b['plan2']['status'] == 'PHASE2_PLAN_READY' and b['meta']['status'] == 'METADATA_ACCEPTED_ASSUMED_LAG_SCREEN_ONLY')
    C('baseline_every_accession_class_and_asof_as_planted', not expected_ok(b))
    C('oracle_agrees_every_timed_row', not oracle_disagreements(b) and sum(1 for r in (b['table'] or []) if r['submissions'] == 'FOUND') == 29)
    rows = {r['adsh']: r for r in (b['table'] or [])}
    ad = {s['key']: s['adsh'] for s in b['world']['specs']}
    g = lambda key, *fields: tuple(rows.get(ad[key], {}).get(x) for x in fields)
    C('classes_by_reading_as_planted', g('B1', 'classes_by_reading') == ('ET:LATE|EST:LATE|UTC:ADJ',)
      and g('D1', 'classes_by_reading') == ('ET:ADJ|EST:LATE|UTC:ADJ',) and g('D3', 'classes_by_reading') == ('ET:REG|EST:LATE|UTC:REG',)
      and g('D4', 'classes_by_reading') == ('ET:ADJ|EST:HOURS|UTC:ADJ',) and g('D6', 'classes_by_reading') == ('ET:LATE|EST:LATE|UTC:REG',)
      and g('J3', 'classes_by_reading') == ('ET:REG|EST:REG|UTC:HOURS',) and g('N1', 'classes_by_reading') == ('ET:REG|EST:REG|UTC:HOURS',)
      and g('C1', 'classes_by_reading', 'timing_basis') == ('ET:ADJ|EST:ADJ|UTC:ADJ', 'READING_ROBUST')
      and g('K2', 'classes_by_reading', 'timing_basis') == ('ET:HOURS|EST:HOURS|UTC:HOURS', 'READING_ROBUST'))
    C('decision_mapping_edges', g('A2', 'decision_utc', 'entry_proxy_close_utc') == ('2025-03-04T00:00:00Z', '2025-03-04T01:00:00Z')
      and g('D2', 'acceptance_utc_candidates', 'assumed_available_utc', 'decision_utc') == (
          'ET:2025-07-15T20:30:00Z|EST:2025-07-15T21:30:00Z|UTC:2025-07-15T16:30:00Z', '2025-07-15T23:00:00Z', '2025-07-16T00:00:00Z')
      and g('D5', 'assumed_available_utc', 'decision_utc') == ('2025-12-16T00:00:00Z', '2025-12-16T00:00:00Z')
      and g('G1a', 'assumed_available_utc', 'decision_utc') == ('2025-11-04T00:00:00Z', '2025-11-04T00:00:00Z')
      and g('J1', 'assumed_available_utc', 'decision_utc') == ('2025-03-07T23:59:59Z', '2025-03-08T00:00:00Z')
      and g('J2', 'assumed_available_utc', 'decision_utc', 'entry_proxy_close_utc') == ('2026-03-09T16:30:00Z', '2026-03-10T00:00:00Z', '2026-03-10T01:00:00Z'))
    dg = b['meta'].get('acceptance_reading_diagnostic', {})
    C('reading_diagnostic_descriptive_only', dg.get('used_for_classification') is False and dg.get('candidate_set_check') == 'PASS'
      and dg.get('most_plausible_reading_INFERENCE_ONLY') == 'ET_WALL_DST' and 'chosen' not in dg)
    plan = json.load(open(os.path.join(work, 'baseline', 'plan2-out', 'phase2-request-plan-008M.json')))
    want_fetch = sorted(set(s['ciks'][0] for s in b['world']['specs'] if '3.02' in s['items']))
    C('phase2_plan_exact_allowlisted_min_cik_per_primary', [r['url'] for r in plan['requests']] == ['https://data.sec.gov/submissions/CIK%s.json' % c for c in want_fetch]
      and plan['limits']['reads'] == 18 and len(plan['requests']) == 12 and all(G2 not in r['url'] for r in plan['requests']))
    e = b['meta']['enumeration']
    C('exclusions_counted', e['other_form_documents'] == 2 and e['outside_window_documents'] == 2 and e['pages'] == 2 and e['documents'] == 118)
    eg = b['meta']['event_class_gate']
    C('event_class_gate_counts_primary_documents', eg['status'] == 'DATA_GATED' and eg['documents_needed'] == 56
      and eg['document_urls_derivable_from_efts_ids'] == 56 and eg['reads_left_after_phase2'] == 6)
    hrows = [rows.get(ad[k], {}) for k in ('H1', 'H2')]
    csvp = os.path.join(b['meta_out'], 'accessions-008M.csv')
    C('conditional_and_in_kind_filings_keep_proxy_label', all(r.get('event_label') == LABEL_P and r.get('event_class') == EVENT_CLASS
                                                             and r.get('financing') == 'UNVERIFIED' for r in hrows)
      and os.path.exists(csvp) and 'SECURITIES' not in open(csvp).read() and 'LOCKED' not in open(csvp).read())
    cnt = b['meta'].get('counts', {})
    C('counts_as_planted', cnt.get('resolved_primary_accessions') == 11 and cnt.get('resolved_primary_issuers_min_cik') == 8
      and cnt.get('comparator_asof') == {ELIG: 3, INELIG: 1, UNRES: 2})
    C('status_vector_as_planted', g('E2', 'submissions', 'followup') == ('OUTSIDE_RECENT_COVERAGE', 'https://data.sec.gov/submissions/CIK%s-submissions-001.json' % E)
      and g('E3', 'submissions', 'sources_consistent', 'acceptance_parseable') == ('NOT_FOUND_WITHIN_COVERAGE', '', '')
      and g('E1', 'submissions', 'sources_consistent', 'acceptance_parseable') == ('FOUND', '1', '0')
      and g('F1', 'sources_consistent', 'acceptance_parseable') == ('0', '1') and g('G2a', 'submissions') == ('NOT_FETCHED',) and g('LJ', 'submissions') == ('SOURCE_CONFLICT',)
      and g('A2', 'submissions', 'sources_consistent', 'acceptance_parseable', 'timing_basis', 'public_availability') == ('FOUND', '1', '1', 'READING_ROBUST', 'ASSUMED_LAG_UNVERIFIED')
      and g('B1', 'timing_basis', 'public_availability') == ('READING_DEPENDENT', 'UNKNOWN')
      and all(r['submissions'] == 'UNTIMED' for r in (b['table'] or []) if r['role'] == CO))
    dn = b['meta'].get('denominators', {})
    dp, dc, do = dn.get(P, {}), dn.get(CS, {}), dn.get(CO, {})
    C('denominators_as_planted', (dn.get('efts_documents'), dn.get('excluded_other_form_documents'), dn.get('excluded_outside_window_documents'), dn.get('accessions_in_window')) == (118, 2, 2, 56)
      and dp.get('accessions') == 27 and dp.get('issuers_min_cik') == 12
      and dp.get('submissions') == {'FOUND': 24, 'NOT_FOUND_WITHIN_COVERAGE': 1, 'OUTSIDE_RECENT_COVERAGE': 1, 'SOURCE_CONFLICT': 1}
      and dp.get('sources_consistent') == {'': 3, '0': 3, '1': 21} and dp.get('acceptance_parseable') == {'': 3, '0': 1, '1': 23}
      and dp.get('timing_basis') == {'': 7, 'READING_DEPENDENT': 6, 'READING_ROBUST': 14}
      and dp.get('public_availability') == {'ASSUMED_LAG_UNVERIFIED': 11, 'UNKNOWN': 16} and dp.get('financing') == {'UNVERIFIED': 27}
      and dp.get('decision_days') == 11 and dp.get('availability', {}).get(DEP) == 6
      and dc.get('accessions') == 6 and dc.get('submissions') == {'FOUND': 5, 'NOT_FETCHED': 1} and do.get('accessions') == 23)
    cv = b['meta'].get('coverage_by_cik', {}).get(E, {})
    C('coverage_unknown_not_replaced', cv.get('files_pages') == 1 and cv.get('complete_per_api') is False and cv.get('recent_min_filing_date') == '2025-07-01'
      and sum(1 for v in b['meta'].get('coverage_by_cik', {}).values() if v.get('complete_per_api')) == 11 and len(plan['requests']) == 12)

    # 2. same true filings, true-UTC digits: classification follows the digits under all readings; no reading is chosen
    u = go('baseline_utc', 'baseline_utc')
    urows = {r['adsh']: r for r in (u['table'] or [])}
    C('utc_encoding_oracle_agrees_no_reading_chosen', u['meta']['status'] == 'METADATA_ACCEPTED_ASSUMED_LAG_SCREEN_ONLY' and not oracle_disagreements(u)
      and u['meta']['acceptance_reading_diagnostic']['used_for_classification'] is False
      and u['meta']['acceptance_reading_diagnostic']['most_plausible_reading_INFERENCE_ONLY'] == 'TRUE_UTC'
      and urows.get(ad['A2'], {}).get('availability') == DEP and urows.get(ad['N1'], {}).get('availability') == REG)
    # 3. acceptance-semantics worlds
    a = go('tz_ambiguous', 'tz_ambiguous')
    C('ambiguous_world_classified_without_choosing', a['meta']['status'] == 'METADATA_ACCEPTED_ASSUMED_LAG_SCREEN_ONLY' and not expected_ok(a)
      and a['meta']['acceptance_reading_diagnostic']['most_plausible_reading_INFERENCE_ONLY'] is None)
    f = go('tz_few_rows', 'tz_few_rows')
    C('few_rows_reported_not_gated', f['meta']['status'] == 'METADATA_ACCEPTED_ASSUMED_LAG_SCREEN_ONLY'
      and f['meta']['acceptance_reading_diagnostic']['candidate_set_check'] == 'UNCHECKED_TOO_FEW_ROWS')
    bs = go('bad_semantics', 'bad_semantics')
    C('implausible_semantics_gate', bs['meta']['status'] == 'DATA_GATE_ACCEPTANCE_SEMANTICS' and bs['table'] is None)
    # 4. search health and schema (gates before any Phase-2 request is planned)
    for mname, status in (('timed_out', 'DATA_GATE_ENUMERATION_HEALTH'), ('timed_out_missing', 'DATA_GATE_ENUMERATION_HEALTH'),
                          ('shard_failed', 'DATA_GATE_ENUMERATION_HEALTH'), ('shard_failures_listed', 'DATA_GATE_ENUMERATION_HEALTH'),
                          ('shard_sum', 'DATA_GATE_ENUMERATION_HEALTH'),
                          ('shards_missing', 'DATA_GATE_ENUMERATION_HEALTH'), ('relation_gte', 'DATA_GATE_ENUMERATION_HEALTH'),
                          ('total_changes', 'DATA_GATE_ENUMERATION_HEALTH'), ('duplicate_id', 'DATA_GATE_ENUMERATION_HEALTH'),
                          ('missing_hit', 'DATA_GATE_ENUMERATION_HEALTH'), ('docs_disagree_ciks', 'DATA_GATE_ENUMERATION_SCHEMA'),
                          ('malformed_source', 'DATA_GATE_ENUMERATION_SCHEMA')):
        r = go('health_' + mname, 'baseline', {mname: True})
        C('gate_' + mname, r['plan2']['status'] == status and r['meta']['status'] == status and 'phase2_requests' not in r['plan2'])
    # 5. zero hits / no primary
    z = go('zero_hits', 'zero_hits')
    C('zero_hit_search_valid', z['plan2']['status'] == 'NO_PHASE2_NEEDED_EMPTY_PRIMARY_SET' and z['meta']['status'] == 'METADATA_ACCEPTED_EMPTY_PRIMARY_SET'
      and z['meta']['enumeration']['total'] == 0 and z['table'] == [] and z['meta']['denominators']['accessions_in_window'] == 0)
    n = go('no_primary', 'no_primary')
    C('no_primary_universe_valid', n['meta']['status'] == 'METADATA_ACCEPTED_EMPTY_PRIMARY_SET' and not expected_ok(n))
    nu = go('no_primary_unplanned_phase2', 'no_primary', {'phase2_unplanned': True})
    C('unplanned_phase2_retrieval_gates', nu['meta']['status'] == 'DATA_GATE_PHASE2_CAPTURE')
    # 6. combined budget
    be = go('budget_edge_19', 'budget_edge')
    C('budget_edge_1_page_plus_19_ciks_ok', be['plan2']['status'] == 'PHASE2_PLAN_READY' and be['meta']['status'] == 'METADATA_ACCEPTED_ASSUMED_LAG_SCREEN_ONLY'
      and be['meta'].get('phase1', {}).get('reads', 0) + be['meta'].get('phase2', {}).get('reads', 0) == 20 and not expected_ok(be))
    bo = go('budget_over_20', 'budget_over')
    C('budget_gate_before_phase2', bo['plan2']['status'] == 'DATA_GATE_COMBINED_BUDGET' and bo['meta']['status'] == 'DATA_GATE_COMBINED_BUDGET'
      and bo['plan2']['phase2_requests'] == [] and len(bo['plan2']['phase2_requests_beyond_budget_NOT_TO_EXECUTE']) == 20
      and json.load(open(os.path.join(work, 'budget_over_20', 'plan2-out', 'phase2-request-plan-008M.json')))['requests'] == [])
    ct = go('combined_time', 'baseline', {'combined_time': True})
    C('combined_time_gate', ct['plan2']['status'] == 'PHASE2_PLAN_READY' and ct['meta']['status'] == 'DATA_GATE_COMBINED_BUDGET')
    # 7. capture and provenance
    for mname, status in (('phase1_missing', 'DATA_GATE_PHASE1_NOT_RETRIEVED'), ('phase1_partial_no_receipts', 'DATA_GATE_PHASE1_CAPTURE'),
                          ('phase1_ua_missing', 'DATA_GATE_UA_PREREQUISITE'), ('phase1_short_gap', 'DATA_GATE_PHASE1_CAPTURE'),
                          ('evidence_pin_mismatch', 'DATA_GATE_EVIDENCE_PINS')):
        r = go('capture_' + mname, 'baseline', {mname: True})
        C('gate_' + mname, r['plan2']['status'] == status and r['meta']['status'] == status)
    for mname, status in (('phase2_missing', 'DATA_GATE_PHASE2_NOT_RETRIEVED'), ('phase2_ua_missing', 'DATA_GATE_UA_PREREQUISITE'),
                          ('phase2_order_swapped', 'DATA_GATE_PHASE2_CAPTURE'), ('phase2_extra_request', 'DATA_GATE_PHASE2_CAPTURE'),
                          ('phase2_redirect', 'DATA_GATE_PHASE2_CAPTURE'), ('cik_mismatch', 'DATA_GATE_SUBMISSIONS_SCHEMA'),
                          ('bad_acceptance_format', 'DATA_GATE_SUBMISSIONS_SCHEMA')):
        r = go('capture_' + mname, 'baseline', {mname: True})
        C('gate_' + mname, r['plan2']['status'] == 'PHASE2_PLAN_READY' and r['meta']['status'] == status and r['table'] is None)
    # 9. v1.2: prior-only timing (review F1), schema gates (F2-F4), table safety (N2), shard semantics and receipts (N3)
    def safe(name, wname, mods=None, world_obj=None):
        """Crash-tolerant case: a validator crash returns None (the check then fails) instead of stopping the harness."""
        try:
            if world_obj is None:
                return go(name, wname, mods)
            return keep(name, case_world(code, work, frozen_cfg, plan_bytes, name, world_obj, mods or {}))
        except RuntimeError:
            return None
    st_ = lambda r, part: None if r is None else (r.get(part) or {}).get('status')
    FLD = ('role', 'availability', 'asof_comparator', 'earlier_resolved_primaries', 'decision_utc', 'submissions', 'fetch_cik',
           'sources_consistent', 'acceptance_parseable', 'classes_by_reading', 'followup')

    def rows_before(r, cutoff):
        return {x['adsh']: tuple(x[f] for f in FLD) for x in ((r or {}).get('table') or []) if x['file_date'] < cutoff}
    wa1 = world('baseline')
    wa1['specs'].append(spec('G2b', [G2], '2026-05-05', P_ITEMS, '2026-05-05 12:00:00', exp=(P, REG, '')))
    wa1 = assign_adsh(wa1)
    a1 = safe('lookahead_A1_later_G2_primary', None, None, wa1)
    a1rows = {x['adsh']: x for x in ((a1 or {}).get('table') or [])}
    C('later_primary_changes_no_earlier_row_A1', a1 is not None and st_(a1, 'meta') == 'METADATA_ACCEPTED_ASSUMED_LAG_SCREEN_ONLY'
      and rows_before(a1, '2026-05-05') == rows_before(b, '2026-05-05')
      and len(rows_before(b, '2026-05-05')) == sum(1 for s in b['world']['specs'] if s['fd'] < '2026-05-05') > 40
      and a1rows.get(ad['G2a'], {}).get('availability') == NFETCH and a1rows.get(ad['G2a'], {}).get('asof_comparator') == UNRES)
    X, Y = cik(60), cik(61)
    mini = []
    for with_y in (False, True):
        wm = {'name': 'mini', 'encoding': 'ET', 'specs': [spec('X1', [X, Y], '2025-04-01', P_ITEMS, '2025-04-01 12:00:00', sub={'where_by_cik': {X: 'files'}})],
              'extra': [], 'calib_per': 40, 'times': TIMES, 'calib_start': {X: datetime.date(2025, 7, 1)}}
        if with_y:
            wm['specs'].append(spec('Y1', [Y], '2026-03-03', P_ITEMS, '2026-03-03 12:00:00'))
        mini.append(safe('lookahead_A2_' + ('with' if with_y else 'without') + '_later_Y_primary', None, None, assign_adsh(wm)))
    x1 = [rows_before(m, '2026-01-01') for m in mini]
    C('later_primary_cannot_upgrade_earlier_primary_A2', all(m is not None for m in mini) and x1[0] == x1[1] and len(x1[0]) == 1
      and list(x1[0].values())[0][1] == OLD and st_(mini[0], 'meta') == 'METADATA_ACCEPTED_NO_RESOLVED_PRIMARY')
    pref_bad, pref_n = [], 0
    for cutoff in ('2025-06-01', '2025-11-05', '2026-01-15', '2026-04-15', '2026-05-05'):
        wt = world('baseline')                         # same accession numbers as the full world; later filings dropped
        wt['specs'] = [s for s in wt['specs'] if s['fd'] < cutoff]
        rt = safe('prefix_before_' + cutoff, None, None, wt)
        full, part = rows_before(a1, cutoff), rows_before(rt, cutoff)
        pref_n += len(full)
        if rt is None or full != part:
            pref_bad.append(cutoff)
    C('prefix_invariance_rows_before_cutoff_identical', not pref_bad and pref_n > 100)
    for mname in ('items_comma_joined', 'items_empty'):
        r = safe('schema_' + mname, 'baseline', {mname: True})
        C('gate_' + mname, st_(r, 'plan2') == 'DATA_GATE_ENUMERATION_SCHEMA' and st_(r, 'meta') == 'DATA_GATE_ENUMERATION_SCHEMA')
    for mname in ('files_key_missing', 'acceptance_feb30', 'acceptance_hour24'):
        r = safe('schema_' + mname, 'baseline', {mname: True})
        C('gate_' + mname, st_(r, 'plan2') == 'PHASE2_PLAN_READY' and st_(r, 'meta') == 'DATA_GATE_SUBMISSIONS_SCHEMA' and r['table'] is None)
    nl = safe('table_file_type_newline', 'baseline', {'file_type_newline': True})
    nlp = os.path.join(work, 'table_file_type_newline', 'metadata-out', 'accessions-008M.csv')
    nlines = open(nlp).read().split('\n') if os.path.exists(nlp) else []
    C('file_type_newline_cannot_split_table', st_(nl, 'meta') == 'METADATA_ACCEPTED_ASSUMED_LAG_SCREEN_ONLY' and len(nlines) == 58 and nlines[-1] == ''
      and all(len(x.split(',')) == len(nlines[0].split(',')) for x in nlines[:-1]) and not any(x.startswith('INJECTED') for x in nlines))
    r = safe('health_shards_impossible', 'baseline', {'shards_impossible': True})
    C('gate_shards_impossible', st_(r, 'plan2') == 'DATA_GATE_ENUMERATION_HEALTH' and st_(r, 'meta') == 'DATA_GATE_ENUMERATION_HEALTH')
    r = safe('health_shards_skipped_counted', 'baseline', {'shards_skipped_counted': True})
    C('shards_skipped_counted_as_successful_accepted', st_(r, 'plan2') == 'PHASE2_PLAN_READY' and st_(r, 'meta') == 'METADATA_ACCEPTED_ASSUMED_LAG_SCREEN_ONLY')
    r = safe('capture_receipt_no_method', 'baseline', {'receipt_no_method': True})
    C('gate_receipt_no_method', st_(r, 'plan2') == 'DATA_GATE_PHASE1_CAPTURE' and st_(r, 'meta') == 'DATA_GATE_PHASE1_CAPTURE')
    C('outputs_record_validator_sha256', b['meta'].get('code_sha256') == sha(src) and b['plan2'].get('code_sha256') == sha(src))
    mod12 = load_module(code)
    resq = lambda s: {'reads': 19, 'total_bytes': 10 ** 6, 'seconds': s}
    # 10. v1.3: backward-adjusted filing dates (R1), item tokens (R4), acceptance years (R8), plan2 receipt contract (E)
    def pair(name, base_specs, late_spec, extra=None):
        out = []
        for with_late in (False, True):
            wv = {'name': name, 'encoding': 'ET', 'specs': [dict(s) for s in base_specs] + ([dict(late_spec)] if with_late else []),
                  'extra': [], 'calib_per': 40, 'times': TIMES}
            wv.update(extra or {})
            out.append(safe('%s_%s_late' % (name, 'with' if with_late else 'without'), None, None, assign_adsh(wv)))
        return out
    X7, Y7 = cik(62), cik(63)
    r1p = pair('r1_backdated_primary', [spec('X1', [X7, Y7], '2025-04-01', P_ITEMS, '2025-04-01 12:00:00', sub={'where_by_cik': {X7: 'files'}})],
               spec('PY', [Y7], '2025-03-31', P_ITEMS, '2025-04-08 12:00:00'), {'calib_start': {X7: datetime.date(2025, 7, 1)}})
    gx = [{x['adsh'][:10] + x['file_date']: (x['role'], x['availability'], x['submissions'], x['fetch_cik'], x['decision_utc'])
           for x in (r or {}).get('table') or [] if x['ciks'].startswith(X7)} for r in r1p]
    C('r1_backdated_primary_cannot_upgrade_earlier_primary', all(r is not None for r in r1p) and gx[0] == gx[1] and len(gx[0]) == 1
      and list(gx[0].values())[0][1] == OLD and st_(r1p[0], 'meta') == st_(r1p[1], 'meta') == 'METADATA_ACCEPTED_NO_RESOLVED_PRIMARY')
    A7, B7 = cik(70), cik(71)
    base_c = [spec('P0', [A7, B7], '2025-05-01', P_ITEMS, '2025-05-01 12:00:00'), spec('C7', [B7], '2025-06-03', C_ITEMS, '2025-06-03 12:00:00')]
    late_p = spec('P7', [B7], '2025-06-02', P_ITEMS, '2025-06-10 12:00:00')
    r1c = pair('r1_backdated_comparator', base_c, late_p)
    r1n = pair('r1_backdated_comparator_no_p0', base_c[1:], late_p)

    def crow(r):
        t = [x for x in (r or {}).get('table') or [] if x['file_date'] == '2025-06-03']
        return tuple((x['role'], x['availability'], x['asof_comparator'], x['decision_utc']) for x in t)
    C('r1_backdated_primary_cannot_time_or_relabel_earlier_comparator', all(r is not None for r in r1c + r1n)
      and crow(r1c[0]) == crow(r1c[1]) == ((CS, NFETCH, UNRES, ''),) and crow(r1n[0]) == crow(r1n[1]) == ((CO, UNTIMED, '', ''),))
    for mname in ('items_leading_zero', 'items_section_13', 'items_unicode_digits'):
        r = safe('schema_' + mname, 'baseline', {mname: True})
        C('gate_' + mname, st_(r, 'plan2') == 'DATA_GATE_ENUMERATION_SCHEMA' and st_(r, 'meta') == 'DATA_GATE_ENUMERATION_SCHEMA')
    for mname in ('acceptance_year_9999', 'acceptance_year_0001'):
        r = safe('schema_' + mname, 'baseline', {mname: True})
        C('gate_' + mname, st_(r, 'plan2') == 'PHASE2_PLAN_READY' and st_(r, 'meta') == 'DATA_GATE_SUBMISSIONS_SCHEMA' and r['table'] is None)
    p2b = json.load(open(os.path.join(work, 'baseline', 'plan2-out', 'phase2-request-plan-008M.json')))
    C('plan2_receipt_contract_names_this_version', 'edgar-metadata-plan-008M-v1.4.json' in p2b['receipt_contract'] and 'method' in p2b['receipt_contract'])

    class Stream:                                       # interpreter-independent draws (sha256 of a counter): same cases digest everywhere
        def __init__(self, tag):
            self.tag, self.n = tag, 0

        def below(self, k):
            self.n += 1
            return int(sha(('%s-%d' % (self.tag, self.n)).encode()), 16) % k
    hs = Stream('r1-known-date')
    known_on = lambda s: max(s['fd'], s['acc'][:10])      # a primary is known from the later of file date and acceptance date
    prop_bad, prop_rows, prop_cuts = [], 0, 0
    cov0 = datetime.date(2025, 3, 10)                     # the smallest CIK's recent response starts here: earlier rows are UNKNOWN there
    for wi in range(6):
        pool = [cik(300 + 4 * wi + j) for j in range(3)]
        gen, day = [], datetime.date(2025, 2, 3)
        for k in range(10):
            day += datetime.timedelta(days=1 + hs.below(10))
            while not biz(day):
                day += datetime.timedelta(days=1)
            prim = hs.below(10) < 6
            first = pool[hs.below(3)]
            ck = sorted({first, pool[hs.below(3)]}) if hs.below(2) == 0 else [first]
            acc_day = day
            if prim and hs.below(2) == 0:                  # filing date adjusted back: accepted 2-9 business days later
                for _ in range(2 + hs.below(8)):
                    acc_day = next_biz(acc_day)
            t = ('11:30:00', '12:00:00', '13:15:00', '15:45:00')[hs.below(4)]
            sub = {'where_by_cik': {pool[0]: 'files'}} if pool[0] in ck and day < cov0 else None
            gen.append(spec('W%d%02d' % (wi, k), ck, day.isoformat(), P_ITEMS if prim else C_ITEMS, acc_day.isoformat() + ' ' + t, sub=sub))
        full = safe('r1_known_date_world_%d' % wi, None, None,
                    assign_adsh({'name': 'r1_known_%d' % wi, 'encoding': 'ET', 'specs': gen, 'extra': [], 'calib_per': 20, 'times': TIMES,
                                 'calib_start': {pool[0]: cov0}}))
        dates = sorted(set(known_on(x) for x in gen))
        for cut in (dates[len(dates) // 4], dates[len(dates) // 2], dates[3 * len(dates) // 4]):
            kept = [dict(x) for x in gen if known_on(x) < cut]          # same accession numbers as the full world
            part = safe('r1_known_date_world_%d_before_%s' % (wi, cut), None, None,
                        {'name': 'r1_known_%d_cut' % wi, 'encoding': 'ET', 'specs': kept, 'extra': [], 'calib_per': 20, 'times': TIMES,
                         'calib_start': {pool[0]: cov0}})
            ids = {x['adsh'] for x in kept}
            fa = {k: v for k, v in rows_before(full, cut).items() if k in ids}
            pa = rows_before(part, cut)
            prop_rows += len(pa)
            prop_cuts += 1
            if full is None or part is None or fa != pa or len(pa) != sum(1 for x in kept if x['fd'] < cut):
                prop_bad.append((wi, cut))
    C('r1_known_date_invariance_generated_worlds', not prop_bad and prop_cuts == 18 and prop_rows > 40)
    # 11. v1.4: body agreement (review F1), the never-known branch (F3), an ASCII body cik (F8). The coverage worlds are the
    # reviewer's S1-S4: world B differs from world A only in that CIK c's recent response starts after P, as after many later
    # filings by c.
    a8, c8, z8 = cik(610), cik(611), cik(612)

    def cov_specs(name):
        s = [spec('Z', [z8], '2025-02-10', P_ITEMS, '2025-02-10 12:00:00')]           # keeps the stage accepted in every world
        p_c = spec('P', [c8], '2025-03-03', P_ITEMS, '2025-03-03 12:00:00')
        if name == 'S1':
            s += [p_c, spec('Cc', [c8], '2025-06-03', C_ITEMS, '2025-06-03 12:00:00')]
        elif name == 'S2':
            s += [p_c, spec('X', [a8, c8], '2025-06-02', P_ITEMS, '2025-06-02 12:00:00', sub={'conflict_cik': c8, 'conflict_acc': '2025-06-02 12:00:05'})]
        elif name == 'S3':
            s += [spec('P1', [a8], '2025-02-03', P_ITEMS, '2025-02-03 12:00:00'), p_c,
                  spec('Cx', [a8, c8], '2025-06-03', C_ITEMS, '2025-06-03 12:00:00', sub={'conflict_cik': c8, 'conflict_acc': '2025-06-03 12:00:05'})]
        else:
            s += [p_c, spec('Q', [a8, c8], '2025-06-02', P_ITEMS, '2025-06-02 12:00:00', sub={'where_by_cik': {a8: 'none'}})]
        return s
    covw = {}
    for name in ('S1', 'S2', 'S3', 'S4'):
        for wn in ('A', 'B'):
            sp = [dict(x) for x in cov_specs(name)]
            wv = {'name': 'f1_' + name, 'encoding': 'ET', 'specs': sp, 'extra': [], 'calib_per': 40, 'times': TIMES}
            if wn == 'B':
                for x in sp:
                    if x['key'] == 'P':
                        x['sub'] = {'where_by_cik': {c8: 'files'}}
                wv['calib_start'] = {c8: datetime.date(2025, 4, 1)}
            res_w = safe('f1_coverage_%s_%s' % (name, wn), None, None, assign_adsh(wv))
            covw[(name, wn)] = (res_w, {x['key']: x['adsh'] for x in sp})

    def cov_row(name, wn, key):
        res_w, ad = covw[(name, wn)]
        x = {r['adsh']: r for r in ((res_w or {}).get('table') or [])}.get(ad[key]) or {}
        return (x.get('role'), x.get('availability'), x.get('asof_comparator'))
    ACC, DIS = 'METADATA_ACCEPTED_ASSUMED_LAG_SCREEN_ONLY', 'DATA_GATE_SUBMISSIONS_DISAGREE'
    cst = lambda name, wn: st_(covw[(name, wn)][0], 'meta')
    C('f1_coverage_loss_only_fails_closed_S1', cst('S1', 'A') == ACC == cst('S1', 'B')
      and cov_row('S1', 'A', 'Cc') == (CS, REG, ELIG) and cov_row('S1', 'B', 'Cc') == (CO, UNTIMED, ''))
    C('f1_conflict_hidden_by_coverage_loss_gates_S2_S3', cst('S2', 'A') == ACC and cov_row('S2', 'A', 'X')[1] == CONFLICT
      and cst('S2', 'B') == DIS and cst('S3', 'A') == ACC and cov_row('S3', 'A', 'Cx')[1:] == (CONFLICT, UNRES) and cst('S3', 'B') == DIS)
    C('f1_body_lacking_a_held_accession_gates_S4', cst('S4', 'A') == DIS == cst('S4', 'B'))
    A9, B9 = cik(70), cik(71)

    def nk_specs(variant):
        s = [spec('P0', [A9, B9], '2025-05-01', P_ITEMS, '2025-05-01 12:00:00'), spec('C', [B9], '2025-06-03', C_ITEMS, '2025-06-03 12:00:00')]
        if variant == 'missing':
            s.append(spec('P', [B9], '2025-06-02', P_ITEMS, ''))                                     # no acceptance in its own body
        elif variant == 'absent':
            s.append(spec('P', [B9], '2025-06-02', P_ITEMS, '2025-06-10 12:00:00', sub={'where_by_cik': {B9: 'none'}}))  # not in its body
        return s
    nkr = {}
    for v in ('without_P', 'missing', 'absent'):
        sp = nk_specs(v)
        res_w = safe('f3_never_known_' + v, None, None, assign_adsh({'name': 'f3_' + v, 'encoding': 'ET', 'specs': sp, 'extra': [],
                                                                    'calib_per': 40, 'times': TIMES}))
        ad = {x['key']: x['adsh'] for x in sp}
        t = {r['adsh']: r for r in ((res_w or {}).get('table') or [])}
        nkr[v] = (st_(res_w, 'meta'), tuple(t.get(ad['C'], {}).get(f) for f in ('role', 'availability', 'asof_comparator', 'decision_utc')))
    C('f3_never_known_primary_changes_no_other_row', all(x[0] == ACC for x in nkr.values())
      and nkr['without_P'][1] == nkr['missing'][1] == nkr['absent'][1] == (CS, NFETCH, UNRES, ''))
    for mname in ('cik_underscored', 'cik_arabic_indic'):
        r = safe('schema_' + mname, 'baseline', {mname: True})
        C('gate_' + mname, st_(r, 'plan2') == 'PHASE2_PLAN_READY' and st_(r, 'meta') == 'DATA_GATE_SUBMISSIONS_SCHEMA'
          and (r or {}).get('table') is None)
    need = lambda n: 1.2 * (n - 1) + 20.0
    C('phase2_feasibility_equals_capture_rule', mod12.CAPTURE_RULE == {'spacing_s': 1.2, 'request_deadline_s': 20.0}
      and all(mod12.budget_problem(n, resq(need(n)), 1) is None and mod12.budget_problem(n, resq(need(n) - 0.01), 1) is not None
              for n in (1, 2, 3, 12, 19)))
    # 8. invariants on every case, fresh-process determinism, calendar and conversions
    inv = [invariants(r) for r in every]
    C('invariants_all_cases', all(not v for v in inv) and len(every) == len(cases))
    again = os.path.join(work, 'baseline', 'metadata-out-again')
    r2 = run(code, 'metadata', b['root'], b['cpath'], again)
    C('fresh_process_identical', r2['results_canonical_sha256'] == b['meta']['results_canonical_sha256'] and r2['outputs_sha256'] == b['meta']['outputs_sha256'])
    cc = subprocess.run([sys.executable, '-B', '-I', code, 'calendar-check', '--out', os.path.join(work, 'calendar')], capture_output=True, text=True, timeout=300)
    cal = json.load(open(os.path.join(work, 'calendar', 'calendar-check-008M.json')))
    C('calendar_robust_window_edges_and_margin', cc.returncode == 0 and cal['problems'] == [] and cal['min_decision_margin_s'] == 5400
      and cal['robust_edges_checked'] == 4 * cal['business_days_in_window'] and cal['business_days_in_window'] > 400)
    mod = load_module(code)
    tzbad, tzn = tz_crosscheck(mod)
    C('et_conversion_matches_zoneinfo', tzbad == 0 and tzn > 3000)
    C('no_network_code_in_validator', not any(x in src for x in (b'import urllib', b'from urllib', b'import http', b'from http', b'import socket',
                                                                    b'import requests', b'import subprocess', b'import ssl')))
    res = {'what': 'Protocol 008-M v1.4 synthetic metadata-gate fixtures (no network, no real data, no prices)',
           'runtime': {'python': platform.python_version(), 'implementation': platform.python_implementation(), 'system': platform.system(),
                       'machine': platform.machine(), 'libc': '-'.join(platform.libc_ver()) or None},
           'code_sha256': sha(src), 'plan_sha256': sha(plan_bytes), 'inputs_sha256': sha_file(os.path.join(pdir, INPUTS)),
           'checks': checks, 'cases': cases, 'calendar_check_sha256': cal['results_canonical_sha256'],
           'tz_crosscheck_points': tzn, 'all_pass': all(checks.values()),
           'diagnostics': {'oracle_disagreements_baseline': [list(x) for x in oracle_disagreements(b)][:10],
                           'expected_mismatches_baseline': [list(map(str, x)) for x in expected_ok(b)][:10],
                           'invariant_failures': [v for v in inv if v][:5]}}
    open(out, 'w').write(json.dumps(res, indent=2, sort_keys=True) + '\n')
    print(json.dumps({'all_pass': res['all_pass'], 'checks': len(checks), 'failed': [k for k, v in checks.items() if not v]}))


if __name__ == '__main__':
    main()
