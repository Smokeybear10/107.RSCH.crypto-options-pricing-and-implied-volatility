#!/usr/bin/env python3
"""Protocol 008-O synthetic, adversarial, causality and replay checks (fixtures only; no network; no real data).

Builds complete synthetic native inputs in the frozen layout, then runs the frozen p008o.py in fresh processes. The inputs are:
  - an 008-M v1.2 data root: synthetic EDGAR full-text-search pages and data.sec.gov submissions bodies, with receipts and
    STOPPED.json, run through the frozen p008m.py exactly as root would (plan2, then metadata);
  - the SOL hourly CSV;
  - the six BTC daily bodies, with receipts and STOPPED.json.
It checks:
  - worlds: null, planted flow after Item 3.02 filings, attention-only (comparator filings move SOL equally), single-issuer
    flow, and reverse causality (filings follow SOL rallies; momentum, no event effect);
  - event mapping: only reading-robust regular-window primaries are traded, at decision_utc = acceptance date + 1 day 00:00 UTC;
    only ELIGIBLE_ASOF comparators are used, each after a strictly earlier resolved primary of a shared CIK; reading-dependent
    primaries are excluded and counted; a co-registrant filing counts as one issuer;
  - metadata provenance: the frozen validator must reproduce the stored metadata byte for byte, and tampered tables, statuses,
    bodies, a swapped validator or wrong pins gate before any outcome;
  - decision-time causality under perturbation of later prices and later filings; deleting a future exit fix cannot change the
    attempted schedule;
  - fresh-process digest identity; no bytecode written into the frozen 008-M directory;
  - independent cash/return, bootstrap and NumPy OLS replays (the protocol 008 replays, reused).
Fixture generation uses only mulberry32 and + - * / so fixture bytes are identical on every platform.

usage: python -B -I test_p008o.py --protocol-dir DIR --m-dir V12_DIR --p008-dir P008_DIR --work NEW_DIR --out RESULT.json
"""
import copy
import datetime
import hashlib
import importlib.util
import json
import os
import platform
import shutil
import subprocess
import sys
import time

DAY, HOUR = 86400, 3600
UTC = datetime.timezone.utc
S8 = 'sol-treasury-raise-flow-20261115'
VDIR = S8 + '/protocol-008M-v1.2'
CODE, INPUTS = 'p008o.py', 'protocol-008O-inputs.json'
SUP = 'PROVISIONALLY SUPPORTED (EXPLORATORY ASSOCIATION SCREEN; assumed lag; not alpha)'
ROBUST = ['11:05:00', '11:40:30', '12:30:00', '13:00:00', '13:47:12', '14:15:00', '15:02:09', '15:45:00', '16:20:00']   # robust in EST and EDT
MORNING = ['07:10:00', '08:30:00', '09:15:00']                    # reading-dependent: true-UTC reading falls before 06:00 ET
P1, P2 = ['1.01', '3.02', '7.01', '9.01'], ['3.02', '9.01']
C1, C2 = ['7.01', '9.01'], ['8.01', '9.01']
REG = 'REGULAR_WINDOW_READING_ROBUST_ASSUMED_LAG'


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def sha(b):
    return hashlib.sha256(b).hexdigest()


def sha_file(p):
    return sha(open(p, 'rb').read())


def kd(d):
    return int(datetime.datetime(d.year, d.month, d.day, tzinfo=UTC).timestamp())


def dkey(s):
    return kd(datetime.date.fromisoformat(s))


class Fx:
    """Fixture builders on top of the protocol 008 and 008-M v1.2 fixture modules."""

    def __init__(self, pdir, mdir, p8dir, work):
        self.pdir, self.mdir, self.work = pdir, mdir, work
        self.t8 = load('fixtures_p008', os.path.join(p8dir, 'test_p008.py'))
        self.tp = load('fixtures_p008m_v12', os.path.join(mdir, 'test_p008m.py'))
        self.code = os.path.join(pdir, CODE)
        self.frozen = json.load(open(os.path.join(pdir, INPUTS)))
        self.frozen_m = json.load(open(os.path.join(mdir, self.tp.INPUTS)))
        self.plan_bytes = open(os.path.join(mdir, self.tp.PLAN), 'rb').read()
        d, end, self.bd = datetime.date(2025, 1, 1), datetime.date(2026, 10, 29), []
        while d <= end:
            if self.tp.biz(d):
                self.bd.append(d)
            d += datetime.timedelta(days=1)
        self.iss = [self.tp.cik(300 + 7 * c) for c in range(8)]
        self.co_reg = self.tp.cik(900)

    # ---------- synthetic filings ----------
    def world(self, name, specs):
        w = {'name': name, 'encoding': 'ET', 'specs': specs, 'extra': [], 'calib_per': 40, 'times': self.tp.TIMES}
        seq = {}
        for s in specs:
            c = s['ciks'][0]
            seq[c] = seq.get(c, 0) + 1
            s['adsh'] = '%s-%02d-%06d' % (c, int(s['fd'][2:4]), seq[c])
        return w

    def add(self, specs, rnd, key, ciks, d, items, docs, robust):
        times = ROBUST if robust else MORNING
        t = times[int(rnd() * len(times))]
        specs.append(self.tp.spec(key, sorted(ciks), d.isoformat(), items, d.isoformat() + ' ' + t, docs=docs))

    def clustered(self, name, seed, n_clusters=30, n_cmp=80, unresolved=0.2, all_unresolved=False):
        rnd = self.t8.mulberry32(seed)
        specs, n = [], len(self.bd)
        for k in range(n_clusters):
            n0 = int(rnd() * (n - 10))
            c = self.iss[int(rnd() * 8)]
            self.add(specs, rnd, 'P%03d' % k, [c], self.bd[n0], P1, 2, (not all_unresolved) and rnd() >= unresolved)
            if rnd() < 0.4:
                c2 = self.iss[int(rnd() * 8)]
                self.add(specs, rnd, 'F%03d' % k, [c2], self.bd[n0 + 1 + int(rnd() * 5)], P2, 1, (not all_unresolved) and rnd() >= unresolved)
        for k in range(n_cmp):
            self.add(specs, rnd, 'C%03d' % k, [self.iss[int(rnd() * 8)]], self.bd[int(rnd() * n)], C1 if rnd() < 0.5 else C2, 2, True)
        self.add(specs, rnd, 'J000', [self.iss[1], self.co_reg], self.bd[n // 2], P2, 1, not all_unresolved)   # co-registrant filing
        return self.world(name, specs)

    def momentum(self, name, sim, seed):
        """Reverse causality: raises filed right after strong SOL rallies (trailing 7-day close-to-close return > 12%)."""
        rnd = self.t8.mulberry32(seed)
        specs, F = [], sim['F']
        for k, d in enumerate(self.bd):
            t = kd(d)
            a, b = F.get(t - DAY), F.get(t - 8 * DAY)
            if a and b and a / b - 1.0 > 0.12 and rnd() < 0.5:
                self.add(specs, rnd, 'M%03d' % k, [self.iss[int(rnd() * 8)]], d, P2, 1, True)
            if rnd() < 0.08:
                self.add(specs, rnd, 'Q%03d' % k, [self.iss[int(rnd() * 8)]], d, C1, 1, True)
        return self.world(name, specs)

    @staticmethod
    def filings(w):
        return [{'form': '8-K', 'file_date': s['fd'], 'items': s['items'], 'cik': s['ciks'][0], 'adsh': s['adsh']} for s in w['specs']]

    # ---------- data root ----------
    def prices(self, root, cfg, sim, mods):
        t8 = self.t8
        lines, prev = ['hour_start_unix,open,high,low,close,volume'], None
        drop = set(sim['drop']) | set(mods.get('drop_hours', ()))
        for t in sorted(sim['sol_h']):
            if t > t8.DEND + HOUR:
                break
            c = sim['sol_h'][t]
            o = c if prev is None else prev
            prev = c
            if t in drop:
                continue
            lines.append('%d,%.4f,%.4f,%.4f,%.4f,%.6f' % (t, o, max(o, c) * 1.002, min(o, c) * 0.998, c, 1000.0 + (t // HOUR) % 977))
        sbytes = ('\n'.join(lines) + '\n').encode()
        spath = os.path.join(root, cfg['sol']['path'])
        os.makedirs(os.path.dirname(spath), exist_ok=True)
        open(spath, 'wb').write(sbytes)
        cfg['sol']['sha256'], cfg['sol']['rows'] = sha(sbytes), len(lines) - 1
        if mods.get('sol_pin_mismatch'):
            open(spath, 'ab').write(b'\n')
        reqs = t8.btc_requests()
        bman = json.dumps({'status': 'FIXTURE copy: requests identical to the frozen 007a v1.1 manifest', 'limits': {'reads': 6}, 'requests': reqs}, indent=2).encode()
        bmp = os.path.join(root, cfg['btc']['manifest_path'])
        os.makedirs(os.path.dirname(bmp), exist_ok=True)
        open(bmp, 'wb').write(bman)
        cfg['btc']['manifest_sha256'] = sha(bman)
        brun = os.path.join(root, cfg['btc']['run_dir'])
        os.makedirs(os.path.join(brun, 'raw'))
        bodies = []
        for rq in reqs:
            rows = []
            for d in range(rq['window_end_unix'], rq['window_start_unix'] - 1, -DAY):
                c = sim['btc_d'][d]
                o = sim['btc_d'].get(d - DAY, c)
                rows.append([d, round(min(o, c) * 0.99, 2), round(max(o, c) * 1.01, 2), round(o, 2), round(c, 2), round(1000.0 + (d // DAY) % 331, 8)])
            bodies.append(json.dumps(rows, separators=(',', ':')).encode())
        recs = t8.receipts(bodies, [(r['id'], r['url']) for r in reqs], t8.k_of(2026, 11, 16) + 7700.5, 1.2, 311480.0)
        rtext = ''.join(json.dumps(r, sort_keys=True) + '\n' for r in recs).encode()
        stb = (json.dumps({'bytes': sum(len(b) for b in bodies), 'elapsed_s': 6.4, 'no_retry': True, 'reads': 6, 'reason': 'COMPLETED'}, sort_keys=True) + '\n').encode()
        for n, b in enumerate(bodies):
            open(os.path.join(brun, 'raw', '%02d.body' % n), 'wb').write(b)
        open(os.path.join(brun, 'receipts.ndjson'), 'wb').write(rtext)
        open(os.path.join(brun, 'STOPPED.json'), 'wb').write(stb)
        cfg['btc']['pins'] = {'receipts.ndjson': sha(rtext), 'STOPPED.json': sha(stb)}
        cfg['btc']['pins'].update({'raw/%02d.body' % n: sha(b) for n, b in enumerate(bodies)})
        if mods.get('btc_pin_mismatch'):
            open(os.path.join(brun, 'raw', '00.body'), 'ab').write(b' ')

    def case(self, name, w, sim, mods=None):
        """008-M v1.2 metadata stage as root would run it, then the 008-O inputs. Returns (root, cpath, stored metadata, table)."""
        mods, tp = mods or {}, self.tp
        root, cfg_m, _ = tp.setup(self.work, name, w, self.frozen_m, self.plan_bytes, {})
        vd = os.path.join(root, VDIR)
        code_m = os.path.join(vd, 'p008m.py')
        shutil.copyfile(os.path.join(self.mdir, 'p008m.py'), code_m)
        if mods.get('p008m_swapped'):
            open(code_m, 'a').write('# locally modified copy\n')
        mi = os.path.join(vd, tp.INPUTS)
        open(mi, 'w').write(json.dumps(cfg_m, indent=2) + '\n')
        lp = os.path.join(vd, 'protocol-008M-v1.2.sha256')
        open(lp, 'w').write(''.join('%s  %s\n' % (sha_file(os.path.join(vd, nm)), nm) for nm in ('p008m.py', tp.PLAN, tp.INPUTS)))
        o1 = os.path.join(vd, 'plan2-out-001')
        r1 = tp.run(code_m, 'plan2', root, mi, o1)
        if r1['status'] == 'PHASE2_PLAN_READY':
            tp.phase2(root, cfg_m, w, o1, {'phase2_missing': bool(mods.get('phase2_missing'))})
        stored, table = None, None
        mdir = os.path.join(vd, 'metadata-out-001')
        if not mods.get('metadata_missing'):
            stored = tp.run(code_m, 'metadata', root, mi, mdir)
            if os.path.exists(os.path.join(mdir, 'accessions-008M.csv')):
                table = tp.read_csv(os.path.join(mdir, 'accessions-008M.csv'))
        if mods.get('csv_tampered'):                 # promote one reading-dependent primary to the regular window
            p = os.path.join(mdir, 'accessions-008M.csv')
            lines = open(p).read().split('\n')
            head = lines[0].split(',')
            for n, ln in enumerate(lines[1:-1], 1):
                r = dict(zip(head, ln.split(',')))
                if r['role'] == 'PRIMARY_PROXY_3_02' and r['availability'] != REG:
                    dd = datetime.date.fromisoformat(r['file_date']) + datetime.timedelta(days=1)
                    r.update({'availability': REG, 'timing_basis': 'READING_ROBUST', 'public_availability': 'ASSUMED_LAG_UNVERIFIED',
                              'decision_utc': dd.isoformat() + 'T00:00:00Z', 'entry_proxy_close_utc': dd.isoformat() + 'T01:00:00Z'})
                    lines[n] = ','.join(r[c] for c in head)
                    break
            open(p, 'w').write('\n'.join(lines))
        if mods.get('json_status_tampered'):
            p = os.path.join(mdir, 'metadata-008M.json')
            j = json.load(open(p))
            j['status'] = 'METADATA_ACCEPTED_ASSUMED_LAG_SCREEN_ONLY'
            open(p, 'w').write(json.dumps(j, indent=2, sort_keys=True) + '\n')
        if mods.get('phase1_body_tampered'):
            open(os.path.join(root, cfg_m['phase1_run_dir'], 'raw', '00.body'), 'ab').write(b' ')
        cfg = copy.deepcopy(self.frozen)
        for ev in cfg['evidence']:
            p = os.path.join(root, ev['path'])
            os.makedirs(os.path.dirname(p), exist_ok=True)
            if not os.path.exists(p):
                open(p, 'wb').write(('{"fixture_stand_in_for": "%s"}\n' % ev['path']).encode())
            ev['sha256'] = sha_file(p)
        if mods.get('evidence_pin_mismatch'):
            open(os.path.join(root, cfg['evidence'][-1]['path']), 'ab').write(b' ')
        self.prices(root, cfg, sim, mods)
        cfg['metadata']['sha256_list_sha256'] = sha_file(lp)
        cfg['metadata']['inputs_sha256'] = sha_file(mi)
        if mods.get('list_pin_mismatch'):
            cfg['metadata']['sha256_list_sha256'] = '0' * 64
        if mods.get('inputs_pin_not_listed'):
            cfg['metadata']['inputs_sha256'] = sha(b'another inputs file')
        cpath = os.path.join(self.work, name, 'inputs-008O-fixture.json')
        open(cpath, 'w').write(json.dumps(cfg, indent=2) + '\n')
        return root, cpath, stored, table

    def run(self, root, cpath, out, flags=('-B', '-I')):
        p = subprocess.run([sys.executable] + list(flags) + [self.code, '--data-root', root, '--inputs', cpath, '--out', out],
                           capture_output=True, text=True, timeout=900)
        if p.returncode != 0:
            raise RuntimeError('p008o failed: ' + p.stderr[-3000:])
        return json.load(open(os.path.join(out, 'results.json')))


def read_csv(path):
    lines = open(path).read().rstrip('\n').split('\n')
    head = lines[0].split(',')
    return [dict(zip(head, ln.split(','))) for ln in lines[1:]]


def portable_digest(out):
    """results.json digest without the stored 008-M metadata file's sha256. That file carries the runtime stamp of the Python
    that generated the fixture, so it differs by interpreter; the validator's canonical digest of it is compared separately."""
    r = json.load(open(os.path.join(out, 'results.json')))
    r.pop('results_canonical_sha256', None)
    for k in list(r.get('inputs_sha256', {})):
        if k.endswith('/metadata-008M.json'):
            r['inputs_sha256'][k] = 'runtime-stamped file (excluded here)'
    return sha(json.dumps(r, sort_keys=True, separators=(',', ':'), allow_nan=False, ensure_ascii=True).encode())


def summary(res, out):
    s = res.get('stats', {})
    b = lambda v: None if v is None else round(v * 1e4, 1)
    ec = (res['gates'].get('B') or {}).get('event_counts') or {}
    return {'decision': res['decision'], 'criteria': res.get('criteria'),
            'gates_failed': [k for part in res['gates'].values() for k, v in part.items() if isinstance(v, dict) and v.get('pass') is False],
            'n_scheduled': s.get('n_scheduled'), 'n_companies': s.get('n_companies'), 'n_entry_months': s.get('n_entry_months'),
            'mean_r_bps': b(s.get('mean_r')), 'mean_e_bps': b(s.get('mean_e')), 'comparator_n': (s.get('comparator') or {}).get('n_scheduled'),
            'comparator_mean_r_bps': b((s.get('comparator') or {}).get('mean_r')), 'drift_mean_r_bps': b((s.get('drift') or {}).get('mean_r')),
            'events': {k: ec.get(k) for k in ('primary_candidates', 'primary_issuers', 'comparator_candidates', 'excluded')},
            'metadata_results_canonical_sha256': ec.get('metadata_results_canonical_sha256'),
            'portable_results_sha256': portable_digest(out), 'outputs_sha256': res['outputs_sha256']}


def no_outcomes(res, out):
    return (all(k not in res for k in ('stats', 'criteria', 'cash', 'benchmark'))
            and not any(os.path.exists(os.path.join(out, f)) for f in ('events.csv', 'decisions.csv', 'trades.csv', 'equity_daily.csv')))


def mapping_check(fx, res, out, table, stored):
    """Traded events are exactly the robust primaries and ELIGIBLE_ASOF comparators of the 008-M table, at file date + 1."""
    ev = read_csv(os.path.join(out, 'events.csv'))
    prim = {r['adsh'] for r in table if r['role'] == 'PRIMARY_PROXY_3_02' and r['availability'] == REG}
    comp = {r['adsh'] for r in table if r['role'] == 'COMPARATOR_SAME_ISSUER_CANDIDATE' and r['asof_comparator'] == 'ELIGIBLE_ASOF'}
    unres = {r['adsh'] for r in table if r['role'] == 'PRIMARY_PROXY_3_02' and r['availability'] != REG}
    bad = []
    if {r['adsh'] for r in ev if r['class'] == 'primary'} != prim:
        bad.append('primary set differs from the robust 008-M primaries')
    if {r['adsh'] for r in ev if r['class'] == 'comparator'} != comp:
        bad.append('comparator set differs from the ELIGIBLE_ASOF comparators')
    for r in ev:
        if r['decision_day'] != (datetime.date.fromisoformat(r['file_date']) + datetime.timedelta(days=1)).isoformat():
            bad.append('decision day of %s is not file date + 1' % r['adsh'])
    tr = read_csv(os.path.join(out, 'trades.csv'))
    traded = {a for t in tr for a in t['trigger_adsh'].split('|') if a}
    if traded & unres or not traded <= prim | comp:
        bad.append('a traded filing is not a robust primary or an eligible comparator')
    by = {r['adsh']: r for r in ev}
    for t in tr:
        if any(by[a]['decision_day'] != t['decision_day'] for a in t['trigger_adsh'].split('|') if a in by):
            bad.append('trade on %s is not on the decision day of its trigger filings' % t['decision_day'])
    for t in tr:
        if t['strategy'] != 'comparator':
            continue
        for a in t['trigger_adsh'].split('|'):
            mine = set(by[a]['ciks'].split('|'))
            if not any(p['class'] == 'primary' and set(p['ciks'].split('|')) & mine and p['decision_day'] < t['decision_day'] for p in ev):
                bad.append('comparator %s traded without a strictly earlier resolved primary of a shared CIK' % a)
    ec = res['gates']['B']['event_counts']
    want_ex = {}
    for r in table:
        if r['role'] == 'PRIMARY_PROXY_3_02' and r['availability'] != REG:
            want_ex[r['availability']] = want_ex.get(r['availability'], 0) + 1
    if ec['excluded']['primary_not_traded_by_availability'] != want_ex or ec['metadata_denominators'] != stored['denominators']:
        bad.append('exclusion counts or copied denominators differ from the 008-M table')
    P = [t for t in tr if t['strategy'] == 'primary']
    keys = {min(by[a]['ciks'].split('|')) for t in P for a in t['trigger_adsh'].split('|')}
    if res['stats']['n_companies'] != len(keys):
        bad.append('issuer count is not the number of distinct smallest filer CIKs')
    joint = [r for r in ev if '|' in r['ciks']]
    return {'pass': not bad and bool(unres) and bool(joint) and bool(comp), 'problems': bad[:10], 'primary_events': len(prim),
            'comparator_events': len(comp), 'excluded_unresolved_primaries': len(unres), 'co_registrant_events': len(joint),
            'issuers_traded': len(keys)}


def signal_check(out):
    """Decision rows: sig_primary = feature-valid and a resolved primary decides that day; sig_comparator = feature-valid, an
    eligible comparator decides that day and no resolved primary decided in the 14 days ending that day."""
    ev = read_csv(os.path.join(out, 'events.csv'))
    pd = {r['decision_day'] for r in ev if r['class'] == 'primary'}
    cd = {r['decision_day'] for r in ev if r['class'] == 'comparator'}
    bad, n_clear_blocked = [], 0
    for r in read_csv(os.path.join(out, 'decisions.csv')):
        if r['phase'] != 'eval':
            continue
        d = datetime.date.fromisoformat(r['day'])
        window = {(d - datetime.timedelta(days=k)).isoformat() for k in range(14)}
        fv = r['feature_valid'] == '1'
        want_p = int(fv and r['day'] in pd)
        want_c = int(fv and r['day'] in cd and not (window & pd))
        n_clear_blocked += int(fv and r['day'] in cd and r['day'] not in pd and bool(window & pd))
        if int(r['sig_primary']) != want_p or int(r['sig_comparator']) != want_c:
            bad.append(r['day'])
    return bad, n_clear_blocked


def issuer_key_check(outs, results):
    bad, differs = [], 0
    for n, out in outs.items():
        if 'stats' not in results[n] or not os.path.exists(os.path.join(out, 'trades.csv')):
            continue
        by = {r['adsh']: r for r in read_csv(os.path.join(out, 'events.csv'))}
        P = [a for t in read_csv(os.path.join(out, 'trades.csv')) if t['strategy'] == 'primary' for a in t['trigger_adsh'].split('|')]
        mn = {min(by[a]['ciks'].split('|')) for a in P}
        al = {c for a in P for c in by[a]['ciks'].split('|')}
        differs += int(len(mn) != len(al))
        if results[n]['stats']['n_companies'] != len(mn):
            bad.append(n)
    return {'pass': not bad and differs > 0, 'cases_with_wrong_count': bad, 'cases_where_co_registrant_would_change_count': differs,
            'rule': 'C1 issuers = distinct smallest filer CIK of the scheduled primary filings (008-M convention)'}


def main():
    t_start = time.time()
    a = dict(zip(sys.argv[1::2], sys.argv[2::2]))
    if set(a) != {'--protocol-dir', '--m-dir', '--p008-dir', '--work', '--out'}:
        raise SystemExit(__doc__)
    pdir, work, outp = a['--protocol-dir'], a['--work'], a['--out']
    os.makedirs(work, exist_ok=False)
    fx = Fx(pdir, a['--m-dir'], a['--p008-dir'], work)
    t8 = fx.t8
    rep = {'what': 'protocol 008-O synthetic fixtures only (no network, no real data)',
           'runtime': {'python': sys.version.split()[0], 'implementation': platform.python_implementation(), 'platform': platform.platform(),
                       'machine': platform.machine(), 'executable_flags': '-B -I (fresh subprocess per run)'},
           'code_sha256': sha_file(fx.code), 'inputs_config_sha256': sha_file(os.path.join(pdir, INPUTS)),
           'p008m_sha256': sha_file(os.path.join(a['--m-dir'], 'p008m.py')), 'cases': {}, 'checks': {}}
    worlds = [('null', {}), ('planted_k0.010', {'kappa': 0.010}), ('planted_k0.020', {'kappa': 0.020}),
              ('attention_only', {'kappa': 0.010, 'union': True}), ('single_issuer', {'kappa': 0.020, 'only_cik': fx.iss[0]})]
    seeds = (801, 802, 803, 804)
    results, outs, sims, ws, tabs, stored = {}, {}, {}, {}, {}, {}
    for label, kw in worlds:
        for sd in seeds:
            name = '%s-s%d' % (label, sd)
            ws[name] = fx.clustered(name, sd)
            sims[name] = t8.simulate(sd, fx.filings(ws[name]), **kw)
            root, cpath, stored[name], tabs[name] = fx.case(name, ws[name], sims[name])
            outs[name] = os.path.join(work, name, 'out')
            results[name] = fx.run(root, cpath, outs[name])
            rep['cases'][name] = summary(results[name], outs[name])
    for sd in seeds:
        name = 'reverse_causality-s%d' % sd
        sims[name] = t8.simulate(sd, (), rho=0.04)
        ws[name] = fx.momentum(name, sims[name], sd)
        root, cpath, stored[name], tabs[name] = fx.case(name, ws[name], sims[name])
        outs[name] = os.path.join(work, name, 'out')
        results[name] = fx.run(root, cpath, outs[name])
        rep['cases'][name] = summary(results[name], outs[name])
    rep['design'] = {
        'noise': 'SOL hourly multiplicative noise 0.8165% (about 4% per day); BTC daily = 0.5 x SOL daily + 2% noise (protocol 008 simulator)',
        'events': ('30 clustered Item 3.02 filings (+40% follow-ons, about 20% filed in the morning and therefore reading-dependent) and 80 '
                   'non-3.02 filings of the same 8 synthetic issuers over 2025-01-01..2026-10-29, plus one co-registrant 3.02 filing; '
                   'acceptance digits inside the reading-robust window for all others'),
        'planted': 'SOL drift kappa per day on the 14 days after every Item 3.02 file date + 1 (robust or not)',
        'attention_only': 'the same drift after any filing, 3.02 or not (attention, no capital-specific flow)',
        'single_issuer': "drift only after one issuer's 3.02 filings",
        'reverse_causality': 'filings follow SOL rallies; SOL drift = 0.04 x own trailing 7-day return; no event effect',
        'scope_note': ('four fixed seeds per world illustrate engineering and rough power only; they do not calibrate a detectable '
                       'economic effect or bound real effect sizes'),
        'history': ('Seeds 801-804 and the worlds null, planted 0.010, attention-only, single-issuer and reverse causality were fixed '
                    'before the first run. Run 1 used the draft comparator rule of protocol 008 (comparator days exclude only a '
                    'same-day primary): planted 0.010 was supported in 1/4 seeds, because comparator trades overlapped the 14 days '
                    'after primaries. The 14-day clear window for comparator days was adopted before any real data (design change, '
                    'synthetic evidence only). Run 2: planted 0.010 supported in 2/4 seeds. The planted 0.020 world was added after '
                    'run 2 as the detection check; planted 0.010 is reported without a pass threshold. On 008-M v1.2 the first freeze '
                    'attempt found that the mutant ignoring as-of eligibility survived: v1.2 makes comparators filed before an '
                    "issuer's first primary untimed, so the world cases held no ineligible same-issuer comparator. A dedicated "
                    'comparator-eligibility case was added. Case digests compared across interpreters exclude the stored 008-M '
                    "metadata file's sha256, which carries the generating interpreter's runtime stamp.")}
    labels = [w[0] for w in worlds] + ['reverse_causality']
    tally = {}
    for label in labels:
        rs = [results['%s-s%d' % (label, sd)] for sd in seeds]
        tally[label] = {'supported': sum(r['decision'] == SUP for r in rs), 'incomplete': sum(r['decision'].startswith('INCOMPLETE') for r in rs),
                        'not_supported': sum(r['decision'] == 'NOT SUPPORTED' for r in rs), 'decisions': [r['decision'] for r in rs],
                        'failed_criteria': [[k for k, v in (r.get('criteria') or {}).items() if v is False] for r in rs],
                        'mean_e_bps_by_seed': [rep['cases']['%s-s%d' % (label, sd)]['mean_e_bps'] for sd in seeds]}
    rep['power_size_tally'] = tally
    rep['checks']['expected_outcomes'] = {
        'pass': tally['null']['supported'] == 0 and tally['planted_k0.020']['supported'] >= 3 and tally['attention_only']['supported'] == 0
                and tally['single_issuer']['supported'] == 0 and tally['reverse_causality']['supported'] == 0,
        'rule': ('null 0/4 supported; planted 0.020 >= 3/4 supported; attention-only, single-issuer and reverse-causality 0/4 '
                 'supported; planted 0.010 reported only'),
        'note': 'See design.history: the planted 0.020 threshold was set after runs 1-2 of this suite; engineering illustration only.'}
    P = next((n for k in ('0.020', '0.010') for n in ('planted_k%s-s%d' % (k, sd) for sd in seeds) if results[n]['decision'] == SUP),
             'planted_k0.020-s801')
    rep['reference_case'] = P
    want_cal = {'table': ['2022-05-01', '2026-11-14'], 'first_feature_decision': '2022-05-09', 'eval_decisions': ['2025-01-02', '2026-10-30'],
                'edgar_file_dates': ['2025-01-01', '2026-10-29']}
    rep['checks']['calendar_as_frozen'] = {'pass': all(results[P]['calendar'][k] == v for k, v in want_cal.items())}
    rep['checks']['metadata_accepted_in_every_world'] = {
        'pass': all(stored[n]['status'] == 'METADATA_ACCEPTED_ASSUMED_LAG_SCREEN_ONLY' for n in stored)
                and all(results[n]['gates']['B']['B0_metadata_reproduced_and_accepted']['pass'] for n in results)}
    rep['checks']['event_mapping_and_exclusions'] = mapping_check(fx, results[P], outs[P], tabs[P], stored[P])
    sig_bad, blocked = {}, 0
    for n in outs:
        if os.path.exists(os.path.join(outs[n], 'decisions.csv')):
            b, k = signal_check(outs[n])
            blocked += k
            if b:
                sig_bad[n] = b[:5]
    rep['checks']['signals_exact_with_comparator_clear_window'] = {'pass': not sig_bad and blocked > 0, 'mismatched_days': sig_bad,
                                                                  'comparator_days_blocked_by_recent_primary': blocked}
    rep['checks']['issuer_key_smallest_cik'] = issuer_key_check(outs, results)
    rc = json.load(open(os.path.join(outs[P], 'metadata-recheck', 'metadata-008M.json')))
    rep['checks']['metadata_recheck_identical'] = {'pass': rc['results_canonical_sha256'] == stored[P]['results_canonical_sha256']
                                                   and open(os.path.join(outs[P], 'metadata-recheck', 'accessions-008M.csv'), 'rb').read()
                                                   == open(os.path.join(work, P, 'data', VDIR, 'metadata-out-001', 'accessions-008M.csv'), 'rb').read()}
    again = fx.run(os.path.join(work, P, 'data'), os.path.join(work, P, 'inputs-008O-fixture.json'), os.path.join(work, P, 'out-rerun'))
    rep['checks']['fresh_process_identical'] = {'pass': again['results_canonical_sha256'] == results[P]['results_canonical_sha256']
                                               and again['outputs_sha256'] == results[P]['outputs_sha256']}
    nb = fx.run(os.path.join(work, P, 'data'), os.path.join(work, P, 'inputs-008O-fixture.json'), os.path.join(work, P, 'out-no-B'), flags=('-I',))
    caches = [d for d, _, _ in os.walk(os.path.join(work, P, 'data')) if os.path.basename(d) == '__pycache__']
    rep['checks']['no_bytecode_in_frozen_dirs'] = {'pass': not caches and nb['results_canonical_sha256'] == results[P]['results_canonical_sha256'],
                                                   'pycache_dirs': caches}
    # decision-time causality: later prices and later filings change, earlier decisions must not
    X = t8.k_of(2025, 12, 1)
    sim_c = copy.deepcopy(sims[P])
    for t in sim_c['sol_h']:
        if t >= X:
            sim_c['sol_h'][t] *= 0.7
    for d in sim_c['btc_d']:
        if d >= X:
            sim_c['btc_d'][d] *= 1.2
    specs_c = [copy.deepcopy(s) for s in ws[P]['specs'] if dkey(s['fd']) + DAY < X]
    for s in specs_c:
        s.pop('adsh', None)
    late = next(d for d in fx.bd if kd(d) >= X + 3 * DAY)
    specs_c.append(fx.tp.spec('LATE', [fx.tp.cik(990)], late.isoformat(), P2, late.isoformat() + ' 13:00:00', docs=1))
    w_c = fx.world('causality', specs_c)
    root_c, cpath_c, st_c, _ = fx.case('causality', w_c, sim_c)
    fx.run(root_c, cpath_c, os.path.join(work, 'causality', 'out'))
    A = read_csv(os.path.join(outs[P], 'decisions.csv'))
    Bc = read_csv(os.path.join(work, 'causality', 'out', 'decisions.csv'))
    dcols = ['sol_mom7', 'btc_mom7', 'feature_valid', 'sig_primary', 'sig_comparator', 'sched_primary', 'sched_comparator', 'ols_rows', 'yhat_status', 'yhat']
    xday = t8.day(X)
    early = [r1['day'] for r1, r2 in zip(A, Bc) if r1['day'] <= xday and any(r1[c] != r2[c] for c in dcols)]
    late_n = sum(1 for r1, r2 in zip(A, Bc) if r1['day'] > xday and any(r1[c] != r2[c] for c in dcols))
    rep['checks']['causality'] = {'pass': not early and late_n > 0 and st_c['status'] == 'METADATA_ACCEPTED_ASSUMED_LAG_SCREEN_ONLY',
                                  'perturbed_from': xday, 'decision_rows_changed_on_or_before': len(early), 'decision_rows_changed_after': late_n}
    mat = all(int(r['ols_rows']) == sum(1 for q in A[:max(0, n - 14)] if q['feature_valid'] == '1' and q['r14'] != '') for n, r in enumerate(A) if r['phase'] == 'eval')
    rep['checks']['ols_rows_strictly_prior_matured'] = {'pass': mat}
    # deleting a future exit fix cannot change the attempted schedule
    trades = [t for t in read_csv(os.path.join(outs[P], 'trades.csv')) if t['strategy'] == 'primary']
    idx = {r['day']: n for n, r in enumerate(A)}
    tk = next((t for t in trades if any(A[m]['sig_primary'] == '1' for m in range(idx[t['decision_day']] + 1, min(idx[t['decision_day']] + 14, len(A))))), trades[0])
    kk = dkey(tk['decision_day'])
    ws_m = fx.world('missing-future-exit', [dict(s) for s in ws[P]['specs']])
    root_m, cpath_m, _, _ = fx.case('missing-future-exit', ws_m, sims[P], {'drop_hours': (kk + 14 * DAY,)})
    om = os.path.join(work, 'missing-future-exit', 'out')
    res_m = fx.run(root_m, cpath_m, om)
    Am = read_csv(os.path.join(om, 'decisions.csv'))
    tmr = {t['decision_day']: t for t in read_csv(os.path.join(om, 'trades.csv')) if t['strategy'] == 'primary'}
    same = [r['day'] for r in A if r['sched_primary'] == '1'] == [r['day'] for r in Am if r['sched_primary'] == '1']
    rep['checks']['missing_future_exit_cannot_change_schedule'] = {
        'pass': same and tmr[tk['decision_day']]['status'] == 'unresolved:missing_exit' and res_m['decision'].startswith('INCOMPLETE (unresolved')
                and 'unresolved' in res_m['cash']['primary'],
        'deleted_fix': t8.day(kk + 14 * DAY) + 'T00:00Z (primary exit of %s)' % tk['decision_day'], 'schedule_identical': same, 'decision': res_m['decision']}
    # gates: every one stops before any outcome
    N0 = 'null-s801'
    gate_cases = {
        'metadata_missing': ('DATA GATE', {'metadata_missing': True}, None),
        'phase2_missing': ('DATA GATE', {'phase2_missing': True}, None),
        'no_resolved_primary': ('DATA GATE', {}, 'all_unresolved'),
        'csv_tampered': ('MEASUREMENT GATE', {'csv_tampered': True}, None),
        'json_status_tampered': ('MEASUREMENT GATE', {'json_status_tampered': True}, 'all_unresolved'),
        'phase1_body_tampered': ('MEASUREMENT GATE', {'phase1_body_tampered': True}, None),
        'p008m_swapped': ('DATA GATE', {'p008m_swapped': True}, None),
        'list_pin_mismatch': ('DATA GATE', {'list_pin_mismatch': True}, None),
        'inputs_pin_not_listed': ('DATA GATE', {'inputs_pin_not_listed': True}, None),
        'evidence_pin_mismatch': ('DATA GATE', {'evidence_pin_mismatch': True}, None),
        'sol_pin_mismatch': ('DATA GATE', {'sol_pin_mismatch': True}, None),
        'btc_pin_mismatch': ('DATA GATE', {'btc_pin_mismatch': True}, None)}
    for gname, (want, mods, variant) in gate_cases.items():
        nm = 'gate-' + gname
        wg = fx.clustered(nm, 801, all_unresolved=True) if variant == 'all_unresolved' else fx.world(nm, [dict(s) for s in ws[N0]['specs']])
        root_g, cpath_g, st_g, _ = fx.case(nm, wg, sims[N0], mods)
        og = os.path.join(work, nm, 'out')
        rg = fx.run(root_g, cpath_g, og)
        rep['checks']['gate_' + gname] = {'pass': rg['decision'] == want and no_outcomes(rg, og), 'decision': rg['decision'],
                                          'failed': summary(rg, og)['gates_failed'], 'metadata_status': None if st_g is None else st_g['status']}
    # comparator eligibility: a reading-dependent comparator and one whose only earlier primary is unresolved are never used
    z1, z2 = fx.tp.cik(377), fx.tp.cik(384)
    sp = [dict(x) for x in ws[N0]['specs']]
    for key, c, k, items, docs, t in (('ZP1', z1, 40, P1, 2, '13:00:00'), ('ZC1', z1, 60, C1, 1, '08:30:00'),
                                      ('ZP2', z2, 80, P1, 2, '08:30:00'), ('ZC2', z2, 100, C2, 1, '13:00:00')):
        sp.append(fx.tp.spec(key, [c], fx.bd[k].isoformat(), items, fx.bd[k].isoformat() + ' ' + t, docs=docs))
    for x in sp:
        x.pop('adsh', None)
    wz = fx.world('comparator-eligibility', sp)
    root_z, cpath_z, st_z, tab_z = fx.case('comparator-eligibility', wz, sims[N0])
    oz = os.path.join(work, 'comparator-eligibility', 'out')
    rz = fx.run(root_z, cpath_z, oz)
    adz = {x['key']: x['adsh'] for x in wz['specs']}
    tz = {r['adsh']: r for r in tab_z}
    mz = mapping_check(fx, rz, oz, tab_z, st_z)
    evz = {r['adsh'] for r in read_csv(os.path.join(oz, 'events.csv'))}
    rep['checks']['comparator_eligibility_enforced'] = {
        'pass': mz['pass'] and tz[adz['ZC1']]['asof_comparator'] == 'UNRESOLVED_AVAILABILITY' and tz[adz['ZC2']]['asof_comparator'] == 'INELIGIBLE_NO_EARLIER_RESOLVED_PRIMARY'
                and tz[adz['ZP1']]['availability'] == REG and adz['ZP1'] in evz and adz['ZC1'] not in evz and adz['ZC2'] not in evz and adz['ZP2'] not in evz,
        'mapping': mz, 'planted': {k: (tz[v]['role'], tz[v]['availability'], tz[v]['asof_comparator']) for k, v in adz.items() if k.startswith('Z')}}
    rep['checks']['cash_and_return_replay'] = t8.cash_replay(outs[P], results[P])
    rep['checks']['bootstrap_replay'] = t8.boot_replay(outs[P], results[P])
    rep['checks']['ols_numpy_crosscheck'] = t8.ols_crosscheck(outs[P])
    rep['all_pass'] = all(v['pass'] for v in rep['checks'].values() if 'pass' in v)
    rep['runtime']['suite_wall_seconds'] = round(time.time() - t_start, 1)
    open(outp, 'x').write(json.dumps(rep, indent=1, sort_keys=True) + '\n')
    print(json.dumps({'all_pass': rep['all_pass'], 'tally': {k: (v['supported'], v['incomplete'], v['not_supported']) for k, v in tally.items()},
                      'checks': {k: v.get('pass', v) for k, v in rep['checks'].items()}, 'seconds': rep['runtime']['suite_wall_seconds']},
                     sort_keys=True, default=str))


if __name__ == '__main__':
    main()
