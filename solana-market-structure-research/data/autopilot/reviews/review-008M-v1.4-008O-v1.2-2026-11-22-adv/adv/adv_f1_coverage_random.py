#!/usr/bin/env python3
"""Random search: can later filings by one CIK (which move its older filings out of its recent-submissions response) still
change OTHER rows of 008-M v1.4 in a way that fails open, now that the body-agreement gate exists?

In-process: the frozen p008m.py is loaded as a module and its own resolve() and body_disagreements() run on synthetic
`acc`, `rows_by_cik`, `files_by_cik` and coverage structures shaped exactly as metadata_stage() builds them. (The parsing path
is covered by the shipped fixtures and by adv_f1_residual_worlds.py, which uses the full pipeline.)

World A: each fetched CIK's recent response either covers every row (filings.files empty) or, with probability 0.3, starts
on a random date of the world's window. World B(c, t): identical, except that CIK c's recent response starts on a later date t
(rows of c filed before t move to an older page; c's earliest recent filing date is t), as after more later filings by c.
Every B(c, t) is compared with A, and B(c, t1) with B(c, t2) for t1 < t2.

A row change between A and B is classified as:
  fail_closed       tradable in A, not tradable in B (or the stage gates in B);
  disclosed_own     a REGULAR primary of A that is outside its own smallest-CIK coverage in B (md 3a cond. 4, last sentences);
  FAIL_OPEN_TRADE   not tradable in A, tradable in B, and B is accepted;
  FAIL_OPEN_BLOCKER a REGULAR primary of A that is not REGULAR in B although its own smallest-CIK body still covers it
                    (or never covered it): it stops blocking comparator days in 008-O (the comparator clear window);
  GATE_LIFTED       B(c, t1) gated and B(c, t2), t2 > t1 (more later filings), accepted.
Tradable = REGULAR primary, or ELIGIBLE_ASOF same-issuer comparator.

Exemption check (section 3c): for each world A with an UNRESOLVED_SOURCE_CONFLICT primary X, world A' replaces X's row in
its own smallest-CIK body by the row of the other body with the LATEST acceptance (so the bodies agree on the later reading).
Rows other than X that are tradable in A but not in A' were opened by the conflicted primary's own-body known date, which
another fetched body contradicts.

usage: python3 -B -I adv_f1_coverage_random.py P008M_PY OUT.json N_WORLDS SEED [P_CONFLICT P_LACKING [repair]]
'single_cik' makes every filing single-CIK (no co-registrants). 'repair' wraps body_disagreements with a candidate v1.5 rule: no UNRESOLVED_SOURCE_CONFLICT exemption, and the stage also
gates when an accession with two or more fetched bodies among its CIKs lies outside the coverage of one of them (monotone:
more later filings can only add such accessions).
(defaults 0.22 and 0.06: the share of multi-CIK rows with a disagreeing body, and with a body that lacks the row)
"""
import datetime
import hashlib
import importlib.util
import json
import sys

code, outp, nworld, seed = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
P_CONFLICT = float(sys.argv[5]) if len(sys.argv) > 5 else 0.22
P_LACKING = float(sys.argv[6]) if len(sys.argv) > 6 else 0.06
REPAIR = len(sys.argv) > 7 and sys.argv[7] == 'repair'
SINGLE = len(sys.argv) > 7 and sys.argv[7] == 'single_cik'
spec = importlib.util.spec_from_file_location('p008m_adv', code)
pm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pm)
REG, ELIG, CONFLICT = pm.A_REG, pm.Q_ELIG, pm.A_CONFLICT
if REPAIR:
    def repaired(acc, rows_by_cik, cov_by_cik, table):
        out = []
        for adsh in sorted(acc):
            a = acc[adsh]
            fetched = [c for c in a['ciks'] if c in rows_by_cik]
            if len(fetched) < 2:
                continue
            held = {c: rows_by_cik[c][adsh] for c in fetched if adsh in rows_by_cik[c]}
            inside = lambda c: cov_by_cik[c]['complete_per_api'] or (cov_by_cik[c]['recent_min_filing_date'] is not None
                                                                       and a['file_date'] > cov_by_cik[c]['recent_min_filing_date'])
            if held and len(set(pm.canonical(x) for x in held.values())) > 1:
                out.append(adsh + ': rows differ')
            elif held and any(c not in held and inside(c) for c in fetched):
                out.append(adsh + ': missing inside coverage')
            elif any(c not in held and not inside(c) for c in fetched):
                out.append(adsh + ': outside the coverage of a co-registrant body')
        return out
    pm.body_disagreements = repaired
TD = datetime.timedelta
BD = []
d = datetime.date(2025, 2, 3)
while d <= datetime.date(2026, 9, 30):
    if pm.is_business_day(d):
        BD.append(d)
    d += TD(days=1)


def mulberry(s):
    st = [s & 0xFFFFFFFF]

    def r():
        st[0] = (st[0] + 0x6D2B79F5) & 0xFFFFFFFF
        a = st[0]
        t = ((a ^ (a >> 15)) * (1 | a)) & 0xFFFFFFFF
        t = ((t + (((t ^ (t >> 7)) * (61 | t)) & 0xFFFFFFFF)) & 0xFFFFFFFF) ^ t
        return ((t ^ (t >> 14)) & 0xFFFFFFFF) / 4294967296.0
    return r


def prev_biz(x):
    x -= TD(days=1)
    while not pm.is_business_day(x):
        x -= TD(days=1)
    return x


def digits(local):          # the fixture's ET encoding of acceptanceDateTime
    return local.replace(' ', 'T') + '.000Z' if local else ''


def gen(k, rnd):
    pool = ['%010d' % (1950000 + 10 * k + j) for j in range(4)]
    i0 = int(rnd() * (len(BD) - 90))
    win = BD[i0:i0 + 60]
    rows = []
    for n in range(int(10 + rnd() * 7)):
        fd = win[int(rnd() * len(win))]
        m = 1 if rnd() < 0.45 else (2 if rnd() < 0.8 else 3)
        if SINGLE:
            m = 1
        ciks = tuple(sorted(set(pool[int(rnd() * len(pool))] for _ in range(m))))
        prim = rnd() < 0.55
        x = rnd()
        t = ('11:30:00', '12:00:00', '13:15:00', '15:45:00')[int(rnd() * 4)]
        if x < 0.62:
            acc = fd.isoformat() + ' ' + t
        elif x < 0.72:
            acc = fd.isoformat() + ' 08:30:00'                     # reading-dependent
        elif x < 0.80:
            acc = prev_biz(fd).isoformat() + ' 19:30:00'           # late, previous evening
        elif x < 0.90:
            a = fd
            for _ in range(1 + int(rnd() * 6)):
                a = pm.next_business_day(a)
            acc = a.isoformat() + ' ' + t                          # filing date moved back (13(b)), accepted later
        elif x < 0.95:
            acc = ''
        else:
            acc = fd.isoformat() + ' 03:30:00'
        body = {}
        for c in ciks:
            body[c] = 'held'
        if len(ciks) > 1 and rnd() < P_LACKING:
            body[ciks[int(rnd() * len(ciks))]] = 'none'          # one co-registrant body lacks it
        conflict = {}
        if len(ciks) > 1 and acc and rnd() < P_CONFLICT:
            cc = ciks[int(rnd() * len(ciks))]
            y = rnd()
            if y < 0.5:
                conflict[cc] = acc[:-2] + '05'                       # 5 s apart
            else:
                dd = datetime.date.fromisoformat(acc[:10])
                for _ in range(1 + int(rnd() * 4)):
                    dd = pm.next_business_day(dd)
                conflict[cc] = dd.isoformat() + acc[10:]            # the other body dates the acceptance days later
        rows.append({'key': 'R%02d' % n, 'fd': fd.isoformat(), 'ciks': ciks, 'primary': prim, 'acc': acc, 'body': body,
                     'conflict': conflict})
    seq = {}
    for r in rows:
        c = r['ciks'][0]
        seq[c] = seq.get(c, 0) + 1
        r['adsh'] = '%s-%02d-%06d' % (c, int(r['fd'][2:4]), seq[c])
    return rows, win


def build(rows, cut, swap=None):
    """acc, rows_by_cik, files_by_cik, cov as metadata_stage() builds them. cut: {cik: first recent filing date}. swap:
    {adsh: (cik, row-dict)} replaces one body's row."""
    acc = {}
    for r in rows:
        acc[r['adsh']] = {'adsh': r['adsh'], 'file_date': r['fd'], 'ciks': r['ciks'],
                          'items': ('1.01', '3.02', '9.01') if r['primary'] else ('8.01', '9.01'),
                          'docs': [{'id': r['adsh'] + ':d0.htm', 'file_type': '8-K'}], 'primary': r['primary']}
    fetch = sorted(set(a['ciks'][0] for a in acc.values() if a['primary']))
    rbc, fbc, cov = {}, {}, {}
    for c in fetch:
        held, older = {}, False
        start = cut.get(c)
        for r in rows:
            if c not in r['ciks'] or r['body'].get(c) == 'none':
                continue
            if start is not None and r['fd'] < start:
                older = True
                continue
            a = r['conflict'].get(c, r['acc'])
            held[r['adsh']] = {'filingDate': r['fd'], 'acceptance_raw': digits(a), 'form': '8-K',
                               'items': ','.join(acc[r['adsh']]['items']), 'primaryDocument': 'd0-%s.htm' % r['adsh'][-6:]}
        if swap:
            for adsh, (cc, row) in swap.items():
                if cc == c and adsh in held:
                    held[adsh] = dict(row)
        cal = (start or '2024-02-05')
        held['0009999999-%s-%06d' % (cal[2:4], int(c) % 1000000)] = {'filingDate': cal, 'acceptance_raw': cal + 'T11:30:00.000Z',
                                                                      'form': '10-Q', 'items': '', 'primaryDocument': 'q.htm'}
        rbc[c] = held
        fbc[c] = [{'name': 'CIK%s-submissions-001.json' % c, 'filingFrom': '2024-01-01', 'filingTo': start}] if (start and older) or start else []
        cov[c] = {'recent_rows': len(held), 'files_pages': len(fbc[c]), 'complete_per_api': len(fbc[c]) == 0,
                  'recent_min_filing_date': min(x['filingDate'] for x in held.values())}
    return acc, rbc, fbc, cov


def evaluate(rows, cut, swap=None):
    acc, rbc, fbc, cov = build(rows, cut, swap)
    table = pm.resolve(acc, rbc, fbc, cov)
    dis = pm.body_disagreements(acc, rbc, cov, table)
    st = 'GATE' if dis else ('ACCEPTED' if any(r['role'] == pm.ROLE_P and r['availability'] == REG for r in table.values()) else 'NO_PRIMARY')
    EV['rbc'] = rbc
    return st, table, cov


def tradable(r):
    return (r['role'] == pm.ROLE_P and r['availability'] == REG) or (r['role'] == pm.ROLE_CS and r['asof_comparator'] == ELIG)


def own_covered(row, cov, rbc):
    """The primary's own smallest-CIK body holds it, or its date lies inside that body's coverage."""
    c = row['ciks'][0]
    cv = cov.get(c)
    return cv is not None and (row['adsh'] in rbc.get(c, {}) or cv['complete_per_api'] or row['fd'] > cv['recent_min_filing_date'])


def bodies_holding(row, rbc):
    return sorted(c for c in row['ciks'] if row['adsh'] in rbc.get(c, {}))


EV = {}
rnd = mulberry(seed)
tot = {'worlds': 0, 'worlds_A_accepted': 0, 'B_variants': 0, 'row_comparisons': 0, 'fail_closed': 0, 'disclosed_own': 0,
       'FAIL_OPEN_TRADE': 0, 'FAIL_OPEN_TRADE_row_left_a_body': 0, 'FAIL_OPEN_TRADE_bodies_unchanged': 0, 'FAIL_OPEN_BLOCKER': 0, 'GATE_LIFTED': 0, 'B_gated_while_A_accepted': 0,
       'exemption_worlds': 0, 'EXEMPTION_OPENED_ROWS': 0}
examples = {k: [] for k in ('FAIL_OPEN_TRADE', 'FAIL_OPEN_TRADE_bodies_unchanged', 'FAIL_OPEN_BLOCKER', 'GATE_LIFTED', 'EXEMPTION_OPENED_ROWS')}
for k in range(nworld):
    rows, win = gen(k, rnd)
    tot['worlds'] += 1
    prim_ciks = sorted(set(r['ciks'][0] for r in rows if r['primary']))
    base = {}
    for c in prim_ciks:
        if rnd() < 0.3:
            base[c] = win[int(rnd() * len(win))].isoformat()
    stA, tA, covA = evaluate(rows, base)
    rbcA = EV['rbc']
    if stA != 'ACCEPTED':
        continue
    tot['worlds_A_accepted'] += 1
    by = {r['adsh']: r for r in rows}
    fetched = sorted(covA)
    for c in fetched:
        dates = sorted(set(r['fd'] for r in rows if c in r['ciks']))
        cuts = [(datetime.date.fromisoformat(x) + TD(days=1)).isoformat() for x in dates]
        cuts = [t for t in cuts if t > base.get(c, '0000')]
        prev = stA
        for t in cuts:
            stB, tB, covB = evaluate(rows, dict(base, **{c: t}))
            rbcB = EV['rbc']
            tot['B_variants'] += 1
            if prev is not None and prev == 'GATE' and stB == 'ACCEPTED':
                tot['GATE_LIFTED'] += 1
                if len(examples['GATE_LIFTED']) < 5:
                    examples['GATE_LIFTED'].append({'world': k, 'cik': c, 'cut': t, 'base_cuts': base})
            prev = stB
            if stB == 'GATE':
                tot['B_gated_while_A_accepted'] += 1
                continue
            if stB != 'ACCEPTED':
                continue
            for adsh, ra in tA.items():
                rb = tB[adsh]
                tot['row_comparisons'] += 1
                if tradable(ra) and not tradable(rb):
                    tot['fail_closed'] += 1
                if not tradable(ra) and tradable(rb):
                    tot['FAIL_OPEN_TRADE'] += 1
                    left = bodies_holding(by[adsh], rbcA) != bodies_holding(by[adsh], rbcB)
                    tot['FAIL_OPEN_TRADE_row_left_a_body' if left else 'FAIL_OPEN_TRADE_bodies_unchanged'] += 1
                    if not left and len(examples['FAIL_OPEN_TRADE_bodies_unchanged']) < 8:
                        diff = {x: ((tA[x]['availability'], tA[x]['asof_comparator']), (tB[x]['availability'], tB[x]['asof_comparator']),
                                    list(by[x]['ciks']), by[x]['fd'], by[x]['primary']) for x in tA
                                if (tA[x]['availability'], tA[x]['asof_comparator']) != (tB[x]['availability'], tB[x]['asof_comparator'])}
                        examples['FAIL_OPEN_TRADE_bodies_unchanged'].append({'world': k, 'cik': c, 'cut': t, 'base_cuts': base, 'row': adsh,
                                                                             'ciks': list(by[adsh]['ciks']), 'fd': by[adsh]['fd'], 'changed_rows': diff})
                    if len(examples['FAIL_OPEN_TRADE']) < 8:
                        examples['FAIL_OPEN_TRADE'].append({'world': k, 'cik': c, 'cut': t, 'base_cuts': base, 'row': adsh, 'ciks': list(by[adsh]['ciks']),
                                                            'primary': by[adsh]['primary'], 'A': (ra['availability'], ra['asof_comparator']),
                                                            'B': (rb['availability'], rb['asof_comparator']),
                                                            'bodies_holding_A': bodies_holding(by[adsh], rbcA), 'bodies_holding_B': bodies_holding(by[adsh], rbcB)})
                if ra['role'] == pm.ROLE_P and ra['availability'] == REG and rb['availability'] != REG:
                    if own_covered(by[adsh], covA, rbcA) and not own_covered(by[adsh], covB, rbcB):
                        tot['disclosed_own'] += 1
                    else:
                        tot['FAIL_OPEN_BLOCKER'] += 1
                        if len(examples['FAIL_OPEN_BLOCKER']) < 8:
                            examples['FAIL_OPEN_BLOCKER'].append({'world': k, 'cik': c, 'cut': t, 'base_cuts': base, 'row': adsh, 'ciks': list(by[adsh]['ciks']),
                                                                  'A': ra['availability'], 'B': rb['availability'], 'fetch_cik_A': ra['fetch_cik'],
                                                                  'own_body_holds_A': by[adsh]['adsh'] in rbcA.get(by[adsh]['ciks'][0], {})})
    # exemption check
    for adsh, ra in tA.items():
        r = by[adsh]
        if not (r['primary'] and ra['availability'] == CONFLICT and r['conflict']):
            continue
        own = r['ciks'][0]
        others = [(cc, a) for cc, a in r['conflict'].items() if cc != own and a > (r['conflict'].get(own, r['acc']))]
        if not others:
            continue
        cc, later = max(others, key=lambda x: x[1])
        tot['exemption_worlds'] += 1
        acc_, rbc_, _, _ = build(rows, base)
        if adsh not in rbc_.get(cc, {}) or adsh not in rbc_.get(own, {}):
            continue
        row = dict(rbc_[cc][adsh])
        stP, tP, _ = evaluate(rows, base, swap={adsh: (own, row)})
        if stP != 'ACCEPTED':
            continue
        opened = [x for x in tA if x != adsh and tradable(tA[x]) and not tradable(tP[x])]
        tot['EXEMPTION_OPENED_ROWS'] += len(opened)
        if opened and len(examples['EXEMPTION_OPENED_ROWS']) < 8:
            examples['EXEMPTION_OPENED_ROWS'].append({'world': k, 'conflicted_primary': adsh, 'own_body_acceptance': r['conflict'].get(own, r['acc']),
                                                      'other_body': cc, 'other_body_acceptance': later,
                                                      'opened': [(x, list(by[x]['ciks']), by[x]['fd'], tA[x]['availability'], tA[x]['asof_comparator'],
                                                                  tP[x]['availability'], tP[x]['asof_comparator']) for x in opened]})
res = {'code_sha256': hashlib.sha256(open(code, 'rb').read()).hexdigest(), 'seed': seed, 'p_conflict': P_CONFLICT, 'p_lacking': P_LACKING, 'repair': REPAIR, 'single_cik': SINGLE, 'totals': tot, 'examples': examples}
open(outp, 'w').write(json.dumps(res, indent=1, sort_keys=True) + '\n')
print(json.dumps(tot, indent=1, sort_keys=True))
