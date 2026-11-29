#!/usr/bin/env python3
"""Protocol 008-O v1.2 synthetic, adversarial, causality and replay checks (fixtures only; no network; no real data).

Builds complete synthetic native inputs in the frozen layout, then runs the frozen p008o.py in fresh processes. The inputs are:
  - an 008-M v1.4 data root: synthetic EDGAR full-text-search pages and data.sec.gov submissions bodies, with receipts and
    STOPPED.json, run through the frozen p008m.py exactly as the runner would (plan2, then metadata), with copies of the frozen
    capture tool and runner listed in a fixture sha256 list, plus the capture record written by run_008m_v14.write_record;
  - the SOL hourly CSV;
  - the six BTC daily bodies, with receipts and STOPPED.json.
It checks:
  - worlds: null, planted flow after Item 3.02 filings (0.010 and 0.020 per day), attention-only (comparator filings move SOL
    equally), single-issuer flow and reverse causality (filings follow SOL rallies), as in v1.0; new in v1.1, an
    issuer-concentrated world (most raises and all of the drift from one issuer), where C9 must be the criterion that fails;
  - an independent replay of every statistic, interval, criterion, decision and cash leg from the output CSVs, for every case
    that reaches the analysis (v1.1; written from the protocol text, not from p008o.py);
  - C5 stays unresolved with 5-9 comparator trades (v1.1);
  - issuers are CIK components over the accession table: a co-registrant whose CIK is smaller than its issuer's joins that
    issuer, so the reviewer's split world leaves C1 and C9 unchanged (v1.1);
  - event mapping: only reading-robust regular-window primaries are traded, at decision_utc = acceptance date + 1 day 00:00 UTC;
    only ELIGIBLE_ASOF comparators are used, each after a strictly earlier resolved primary of a shared CIK; the comparator
    clear window; exclusions are counted;
  - metadata provenance: the frozen validator must reproduce the stored metadata byte for byte, the stored metadata must match
    its own canonical digest, and the capture record must exist and match every file it lists. Tampered tables, statuses and
    denominators, a tampered body, forged runs with regenerated outputs, a missing record, a swapped validator or wrong pins
    all gate before any outcome;
  - decision-time causality under perturbation of later prices and later filings; deleting a future exit fix cannot change the
    attempted schedule; fresh-process digest identity; no bytecode written into the frozen 008-M directory;
  - the protocol 008 cash, bootstrap and NumPy OLS replays (reused; the NumPy cross-check is skipped where NumPy is absent).
New in v1.2 (review F4, F6):
  - the replay recomputes the one-position schedule of both strategies from the decision table's signal columns, and the
    forecast yhat of every evaluation day with exact rational arithmetic (fractions) from its feature and label columns, so it
    needs no NumPy; every excess return e used by the replay comes from that forecast, not from the outputs;
  - all three exclusion maps are compared with the accession table;
  - a non-3.02 filing co-filed by two traded issuers must join them into one issuer (the whole-table component rule; a
    primaries-only rule would not);
  - the 008-M v1.4 capture record must name the pinned list and the frozen p008m.py, capture tool and runner, and must have
    stopped at the metadata step; a swapped capture tool, a record that names another capture tool or list, a record that
    stopped early and an edited record digest all gate before any outcome.
Fixture generation uses only mulberry32 and + - * / so fixture bytes are identical on every platform.

usage: python -B -I test_p008o.py --protocol-dir DIR --m-dir V14_DIR --p008-dir P008_DIR --work NEW_DIR --out RESULT.json
"""
import copy
import datetime
import fractions
import hashlib
import importlib.util
import json
import math
import os
import platform
import shutil
import subprocess
import sys
import time

DAY, HOUR = 86400, 3600
UTC = datetime.timezone.utc
S8 = 'sol-treasury-raise-flow-20261115'
VDIR = S8 + '/protocol-008M-v1.4'
CODE, INPUTS = 'p008o.py', 'protocol-008O-v1.2-inputs.json'
SUP = 'PROVISIONALLY SUPPORTED (EXPLORATORY ASSOCIATION SCREEN; assumed lag; not alpha)'
ROBUST = ['11:05:00', '11:40:30', '12:30:00', '13:00:00', '13:47:12', '14:15:00', '15:02:09', '15:45:00', '16:20:00']   # robust in EST and EDT
MORNING = ['07:10:00', '08:30:00', '09:15:00']                    # reading-dependent: true-UTC reading falls before 06:00 ET
P1, P2 = ['1.01', '3.02', '7.01', '9.01'], ['3.02', '9.01']
C1, C2 = ['7.01', '9.01'], ['8.01', '9.01']
REG = 'REGULAR_WINDOW_READING_ROBUST_ASSUMED_LAG'
KRAKEN = [[0, 0.0080], [2500, 0.0060], [10000, 0.0038], [25000, 0.0035], [50000, 0.0030], [100000, 0.0025], [250000, 0.0022],
          [500000, 0.0020], [1000000, 0.0018]]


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


def canon_sha(o):
    return sha(json.dumps(o, sort_keys=True, separators=(',', ':'), allow_nan=False, ensure_ascii=True).encode())


class Fx:
    """Fixture builders on top of the protocol 008 and 008-M v1.4 fixture modules."""

    def __init__(self, pdir, mdir, p8dir, work):
        self.pdir, self.mdir, self.work = pdir, mdir, work
        self.t8 = load('fixtures_p008', os.path.join(p8dir, 'test_p008.py'))
        self.tp = load('fixtures_p008m_v14', os.path.join(mdir, 'test_p008m.py'))
        self.runner = load('runner_008m_v14', os.path.join(mdir, 'run_008m_v14.py'))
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

    def concentrated(self, name, seed, n_focus=18, n_other=14, n_cmp=80):
        """v1.1 issuer-concentrated world: n_focus raises by iss[0] and n_other raises by the seven other issuers, each more than 30
        days from every iss[0] raise (so no other issuer's trade can hold through iss[0]'s drift), and n_cmp non-3.02 filings.
        About 10% of the raises are filed in the morning (reading-dependent)."""
        rnd = self.t8.mulberry32(seed)
        n = len(self.bd)
        specs, focus_days = [], []
        for k in range(n_focus):
            d = self.bd[int(rnd() * (n - 10))]
            focus_days.append(d)
            self.add(specs, rnd, 'X%03d' % k, [self.iss[0]], d, P1, 2, rnd() >= 0.1)
        k = 0
        while k < n_other:
            d = self.bd[int(rnd() * (n - 10))]
            if all(abs((d - f).days) > 30 for f in focus_days):
                self.add(specs, rnd, 'O%03d' % k, [self.iss[1 + int(rnd() * 7)]], d, P1, 2, rnd() >= 0.1)
                k += 1
        for k in range(n_cmp):
            self.add(specs, rnd, 'C%03d' % k, [self.iss[int(rnd() * 8)]], self.bd[int(rnd() * n)], C1 if rnd() < 0.5 else C2, 2, True)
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
        """The 008-M v1.4 metadata stage as the runner would run it, then the 008-O inputs. Tampering that the capture record
        should not see (a later editor who also rewrites the record) is applied before the record is written; forged runs with
        regenerated outputs are applied after it. Returns (root, cpath, stored metadata, table)."""
        mods, tp = mods or {}, self.tp
        root, cfg_m, _ = tp.setup(self.work, name, w, self.frozen_m, self.plan_bytes, {})
        vd = os.path.join(root, VDIR)
        code_m = os.path.join(vd, 'p008m.py')
        shutil.copyfile(os.path.join(self.mdir, 'p008m.py'), code_m)
        if mods.get('p008m_swapped'):
            open(code_m, 'a').write('# locally modified copy\n')
        for t in ('capture_008m.py', 'run_008m_v14.py'):              # the frozen capture tool and runner, listed as in the freeze
            shutil.copyfile(os.path.join(self.mdir, t), os.path.join(vd, t))
        if mods.get('capture_tool_swapped'):
            open(os.path.join(vd, 'capture_008m.py'), 'a').write('# locally modified copy\n')
        mi = os.path.join(vd, tp.INPUTS)
        open(mi, 'w').write(json.dumps(cfg_m, indent=2) + '\n')
        lp = os.path.join(vd, 'protocol-008M-v1.4.sha256')
        open(lp, 'w').write(''.join('%s  %s\n' % (sha_file(os.path.join(vd, nm)), nm)
                                    for nm in ('p008m.py', tp.PLAN, tp.INPUTS, 'capture_008m.py', 'run_008m_v14.py')))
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
        if mods.get('json_status_tampered') or mods.get('denominators_tampered'):
            p = os.path.join(mdir, 'metadata-008M.json')
            j = json.load(open(p))
            if mods.get('json_status_tampered'):     # a careful editor: the status is changed and the self-digest recomputed
                j['status'] = 'METADATA_ACCEPTED_ASSUMED_LAG_SCREEN_ONLY'
                j['results_canonical_sha256'] = canon_sha({k: v for k, v in j.items() if k not in ('runtime', 'results_canonical_sha256')})
            else:                                    # the reviewer's T1: denominators and counts edited, status and digest kept
                j['denominators']['PRIMARY_PROXY_3_02']['accessions'] += 1000
                j['counts']['resolved_primary_accessions'] = 999
            open(p, 'w').write(json.dumps(j, indent=2, sort_keys=True) + '\n')
        if mods.get('phase1_body_tampered'):
            open(os.path.join(root, cfg_m['phase1_run_dir'], 'raw', '00.body'), 'ab').write(b' ')
        if stored is not None and not mods.get('capture_record_missing'):
            self.runner.write_record(root, vd, cfg_m, mdir, o1, mods.get('record_stopped_at', 'metadata'))
            if mods.get('record_edit'):                # an editor changes one field of the record and leaves the files alone
                rp = os.path.join(vd, self.runner.RECORD)
                rj = json.load(open(rp))
                mods['record_edit'](rj)
                open(rp, 'w').write(json.dumps(rj, indent=2, sort_keys=True) + '\n')
        if mods.get('runs_forged'):                  # note C: runs edited consistently, outputs regenerated, record left alone
            prim = sorted(r['adsh'] for r in table if r['role'] == 'PRIMARY_PROXY_3_02' and r['availability'] == REG)
            wf = copy.deepcopy(w)
            for s in wf['specs']:
                if s['adsh'] == prim[0]:
                    s['acc'] = s['fd'] + ' 08:30:00'   # the first regular-window primary becomes reading-dependent
            p2 = os.path.join(root, cfg_m['phase2_run_dir'])
            os.rename(p2, p2 + '-as-captured')
            tp.phase2(root, cfg_m, wf, o1, {})
            os.rename(mdir, mdir + '-as-captured')
            stored = tp.run(code_m, 'metadata', root, mi, mdir)
            table = tp.read_csv(os.path.join(mdir, 'accessions-008M.csv'))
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


def components(table):
    """Issuer key of every filer CIK: the smallest CIK of its connected component over all accession rows (written here from
    the protocol text; the code under test is not used)."""
    groups = []
    for r in table:
        cs = set(c for c in r['ciks'].split(';') if c)
        touch = [g for g in groups if g & cs]
        for g in touch:
            groups.remove(g)
            cs |= g
        groups.append(cs)
    return {c: min(g) for g in groups for c in g}


def portable_digest(out):
    """results.json digest without the stored 008-M metadata file's sha256 and the capture record's. Both carry the runtime or
    wall-clock stamp of the Python that generated the fixture, so they differ by interpreter; the validator's canonical digest
    of the metadata is compared separately."""
    r = json.load(open(os.path.join(out, 'results.json')))
    r.pop('results_canonical_sha256', None)
    for k in list(r.get('inputs_sha256', {})):
        if k.endswith('/metadata-008M.json') or k.endswith('/capture-record-008M.json'):
            r['inputs_sha256'][k] = 'runtime-stamped file (excluded here)'
    cr = ((r.get('gates') or {}).get('B') or {}).get('event_counts', {}).get('capture_record')
    if cr:
        cr['utc'], cr['sha256'] = 'wall-clock stamp (excluded here)', 'runtime-stamped file (excluded here)'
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
            'top_issuer_trades': s.get('top_issuer_trades'), 'mean_e_without_top_issuer_bps': b(s.get('mean_e_without_top_issuer')),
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
    key = components(table)
    bad = []
    if {r['adsh'] for r in ev if r['class'] == 'primary'} != prim:
        bad.append('primary set differs from the robust 008-M primaries')
    if {r['adsh'] for r in ev if r['class'] == 'comparator'} != comp:
        bad.append('comparator set differs from the ELIGIBLE_ASOF comparators')
    for r in ev:
        if r['decision_day'] != (datetime.date.fromisoformat(r['file_date']) + datetime.timedelta(days=1)).isoformat():
            bad.append('decision day of %s is not file date + 1' % r['adsh'])
        if r['issuer'] != key[r['ciks'].split('|')[0]]:
            bad.append('issuer of %s is not its CIK component' % r['adsh'])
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
    want_ex = {'primary_not_traded_by_availability': {}, 'comparator_same_issuer_not_eligible': {}, 'comparator_other_issuer_untimed': 0}
    for r in table:                                    # v1.2 (F4): all three exclusion maps
        if r['role'] == 'PRIMARY_PROXY_3_02' and r['availability'] != REG:
            m_ = want_ex['primary_not_traded_by_availability']
            m_[r['availability']] = m_.get(r['availability'], 0) + 1
        elif r['role'] == 'COMPARATOR_SAME_ISSUER_CANDIDATE' and r['asof_comparator'] != 'ELIGIBLE_ASOF':
            m_, k_ = want_ex['comparator_same_issuer_not_eligible'], r['asof_comparator'] or r['availability']
            m_[k_] = m_.get(k_, 0) + 1
        elif r['role'] == 'COMPARATOR_NO_EARLIER_PRIMARY_UNTIMED':
            want_ex['comparator_other_issuer_untimed'] += 1
    if ec['excluded'] != want_ex or ec['metadata_denominators'] != stored['denominators'] or ec['metadata_counts'] != stored['counts']:
        bad.append('exclusion counts or reported denominators / counts differ from the 008-M metadata')
    P = [t for t in tr if t['strategy'] == 'primary']
    keys = {key[c] for t in P for a in t['trigger_adsh'].split('|') for c in by[a]['ciks'].split('|')}
    if res['stats']['n_companies'] != len(keys):
        bad.append('issuer count is not the number of distinct CIK components')
    joint = [r for r in ev if '|' in r['ciks']]
    return {'pass': not bad and bool(unres) and bool(joint) and bool(comp), 'problems': bad[:10], 'primary_events': len(prim),
            'excluded_expected': want_ex,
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


def issuer_key_check(outs, results, tabs):
    """n_companies = distinct CIK components of the scheduled primary filings, in every case that reaches the analysis; and the
    fixtures include cases where the smallest-CIK rule and the every-CIK rule would give other counts."""
    bad, by_min, by_all, n = [], 0, 0, 0
    for name, out in outs.items():
        if 'stats' not in results[name] or not os.path.exists(os.path.join(out, 'trades.csv')):
            continue
        n += 1
        key = components(tabs[name])
        by = {r['adsh']: r for r in read_csv(os.path.join(out, 'events.csv'))}
        P = [a for t in read_csv(os.path.join(out, 'trades.csv')) if t['strategy'] == 'primary' for a in t['trigger_adsh'].split('|')]
        comp = {key[c] for a in P for c in by[a]['ciks'].split('|')}
        mn = {min(by[a]['ciks'].split('|')) for a in P}
        al = {c for a in P for c in by[a]['ciks'].split('|')}
        by_min += int(len(mn) != len(comp))
        by_all += int(len(al) != len(comp))
        if results[name]['stats']['n_companies'] != len(comp):
            bad.append(name)
    return {'pass': not bad and by_min > 0 and by_all > 0 and n > 0, 'cases_checked': n, 'cases_with_wrong_count': bad,
            'cases_where_smallest_cik_rule_differs': by_min, 'cases_where_every_cik_rule_differs': by_all,
            'rule': 'C1 issuers = distinct CIK components (over the whole accession table) of the scheduled primary filings'}


# ---------------- independent replay (written from the protocol text, not from p008o.py) ----------------
def mulberry32(seed):
    st = [seed & 0xFFFFFFFF]

    def r():
        st[0] = (st[0] + 0x6D2B79F5) & 0xFFFFFFFF
        a = st[0]
        t = ((a ^ (a >> 15)) * (1 | a)) & 0xFFFFFFFF
        t = ((t + (((t ^ (t >> 7)) * (61 | t)) & 0xFFFFFFFF)) & 0xFFFFFFFF) ^ t
        return ((t ^ (t >> 14)) & 0xFFFFFFFF) / 4294967296.0
    return r


def fl(x):
    return None if x == '' else float(x)


def avg(v):
    return math.fsum(v) / len(v) if v else None


def quant(reps, p):
    return reps[int(math.floor(p * (len(reps) - 1) + 0.5))] if reps else None


def rp_ci(months, mo_list, vals, draws, reps_n):
    M = len(months)
    pos = {m: n for n, m in enumerate(months)}
    sums, cnts = [[] for _ in range(M)], [0] * M
    for mo, v in zip(mo_list, vals):
        sums[pos[mo]].append(v)
        cnts[pos[mo]] += 1
    s = [math.fsum(x) for x in sums]
    reps = []
    for r in range(reps_n):
        a, c = 0.0, 0
        for k in range(M):
            a += s[draws[r * M + k]]
            c += cnts[draws[r * M + k]]
        if c:
            reps.append(a / c)
    reps.sort()
    return quant(reps, 0.025), quant(reps, 0.975)


def rp_ci_diff(months, pm, pv, qm, qv, draws, reps_n):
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
    reps = []
    for r in range(reps_n):
        a = b = 0.0
        na = nb = 0
        for k in range(M):
            m = draws[r * M + k]
            a += sp[m]
            na += cp[m]
            b += sq[m]
            nb += cq[m]
        if na and nb:
            reps.append(a / na - b / nb)
    reps.sort()
    return quant(reps, 0.025), quant(reps, 0.975)


def rp_net(r, c):
    return (1.0 - c) * (1.0 - c) * (1.0 + r) - 1.0


def det3(A):
    return (A[0][0] * (A[1][1] * A[2][2] - A[1][2] * A[2][1]) - A[0][1] * (A[1][0] * A[2][2] - A[1][2] * A[2][0])
            + A[0][2] * (A[1][0] * A[2][1] - A[1][1] * A[2][0]))


def replay_forecast(dec):
    """v1.2 (F4): the forecast of every evaluation day from the decision table alone. yhat_T is the OLS fit of r14 on
    [1, sol_mom7, btc_mom7] over the rows j <= T - 15 that are feature- and label-valid (labels matured before T), solved exactly
    in rational arithmetic by Cramer's rule, then rounded once to a float. Returns {day: (status, yhat or None, rows)}."""
    F = fractions.Fraction
    s, out, k_add = [F(0)] * 9, {}, 0                 # n, m, b, mm, mb, bb, y, my, by
    for k, r in enumerate(dec):
        if r['phase'] != 'eval':
            continue
        while k_add <= k - 15:
            q = dec[k_add]
            if q['feature_valid'] == '1' and q['r14'] != '':
                m, b, y = F(float(q['sol_mom7'])), F(float(q['btc_mom7'])), F(float(q['r14']))
                for ix, v in enumerate((1, m, b, m * m, m * b, b * b, y, m * y, b * y)):
                    s[ix] += v
            k_add += 1
        nr = int(s[0])
        if r['feature_valid'] != '1':
            out[r['day']] = ('not_feature_valid', None, nr)
            continue
        if nr < 300:
            out[r['day']] = ('insufficient_history', None, nr)
            continue
        A, c = [[s[0], s[1], s[2]], [s[1], s[3], s[4]], [s[2], s[4], s[5]]], [s[6], s[7], s[8]]
        d = det3(A)
        if d == 0:
            out[r['day']] = ('singular', None, nr)
            continue
        beta = [det3([[c[i] if j == col else A[i][j] for j in range(3)] for i in range(3)]) / d for col in range(3)]
        out[r['day']] = ('defined', float(beta[0] + beta[1] * F(float(r['sol_mom7'])) + beta[2] * F(float(r['btc_mom7']))), nr)
    return out


def replay_schedule(dec, col):
    """v1.2 (F4): the one-position schedule from a signal column: when flat and the signal is on, trade; next decision T+14."""
    rows, nxt, want = [r for r in dec if r['phase'] == 'eval'], 0, []
    for k, r in enumerate(rows):
        if r[col] == '1' and k >= nxt:
            want.append(r['day'])
            nxt = k + 14
    return want


def close(a, b, rel=1e-9, floor=1e-3):
    """Agreement of a float output with the exact replay: the outputs carry the rounding of float OLS (about 1e-14 here)."""
    return a is not None and b is not None and abs(a - b) <= rel * max(abs(b), floor)


def replay_case(out, table):
    """Every statistic, interval, criterion, the decision and every cash leg of one output, recomputed from its CSVs and the
    008-M accession table. Returns (number of values compared, mismatches, full) where full is False when an unresolved trade
    stops the claims that need it (then only the decision's consistency with that is checked). v1.2: the schedule of both
    strategies and the forecast behind every excess return are recomputed here as well (F4)."""
    res = json.load(open(os.path.join(out, 'results.json')))
    tab = read_csv(os.path.join(out, 'aligned_daily_table.csv'))
    day_ix = {r['day']: n for n, r in enumerate(tab)}
    E = [fl(r['sol_E_close_0000']) for r in tab]
    key_t = [int(r['key']) for r in tab]
    ev = {r['adsh']: r for r in read_csv(os.path.join(out, 'events.csv'))}
    tr = read_csv(os.path.join(out, 'trades.csv'))
    dec = read_csv(os.path.join(out, 'decisions.csv'))
    months = res['bootstrap']['months']
    reps_n = res['bootstrap']['reps']
    rnd = mulberry32(res['bootstrap']['seed'])
    draws = [int(rnd() * len(months)) for _ in range(reps_n * len(months))]
    S, crit, bad, n = res['stats'], res['criteria'], [], [0]
    for strat, col, scol in (('primary', 'sig_primary', 'sched_primary'), ('comparator', 'sig_comparator', 'sched_comparator')):
        want_s = replay_schedule(dec, col)
        n[0] += 2
        if [r['day'] for r in dec if r['phase'] == 'eval' and r[scol] == '1'] != want_s:
            bad.append(('schedule column %s differs from the replayed schedule' % scol, len(want_s)))
        if [t['decision_day'] for t in tr if t['strategy'] == strat] != want_s:
            bad.append(('%s trades differ from the replayed schedule' % strat, len(want_s)))
    yh = replay_forecast(dec)
    for r in dec:
        if r['phase'] != 'eval':
            continue
        st_, y_, nr_ = yh[r['day']]
        n[0] += 3
        if r['yhat_status'] != st_ or int(r['ols_rows']) != nr_:
            bad.append(('forecast status / rows on %s' % r['day'], (r['yhat_status'], r['ols_rows']), (st_, nr_)))
        elif st_ == 'defined' and not close(fl(r['yhat']), y_):
            bad.append(('yhat on %s' % r['day'], r['yhat'], y_))
        elif st_ != 'defined' and r['yhat'] != '':
            bad.append(('yhat on %s should be empty' % r['day'], r['yhat']))
        if st_ == 'defined' and r['r14'] != '' and not close(fl(r['e']), fl(r['r14']) - y_):
            bad.append(('e on %s' % r['day'], r['e'], fl(r['r14']) - y_))

    def chk(name, got, want, tol=1e-12):
        n[0] += 1
        if got is None or want is None:
            if got != want:
                bad.append((name, got, want))
        elif abs(got - want) > tol * max(1.0, abs(want)):
            bad.append((name, got, want))
    P = [t for t in tr if t['strategy'] == 'primary']
    Q = [t for t in tr if t['strategy'] == 'comparator']
    if any(t['status'] != 'resolved' or t['delay_status'] != 'resolved' or t['e'] == '' for t in P):
        n[0] += 1
        if not (res['decision'].startswith('INCOMPLETE') or res['decision'] == 'NOT SUPPORTED'):
            bad.append(('an unresolved primary trade, but the decision is', res['decision']))
        return n[0], bad, False
    key = components(table)
    pr = [E[day_ix[t['decision_day']] + 14] / E[day_ix[t['decision_day']]] - 1.0 for t in P]
    pm = [t['month'] for t in P]
    n[0] += 1
    no_fc = [t['decision_day'] for t in P if yh[t['decision_day']][0] != 'defined']
    if no_fc:                                          # every trade here has an e in trades.csv, so the replay must define yhat
        bad.append(('primary trades with an e but no replayed forecast', no_fc[:5]))
        return n[0], bad, False
    e = [v - yh[t['decision_day']][1] for t, v in zip(P, pr)]          # v1.2: from the replayed forecast, not from trades.csv
    for t, v in zip(P, e):
        n[0] += 1
        if not close(fl(t['e']), v):
            bad.append(('trades.csv e of %s' % t['decision_day'], t['e'], v))
    for t, v in zip(P, pr):
        chk('r14 of %s' % t['decision_day'], fl(t['r14']), v)
    chk('mean_r', S['mean_r'], avg(pr))
    n1 = [rp_net(v, 0.0010) for v in pr]
    chk('mean_net_S1', S['mean_net_S1'], avg(n1))
    chk('mean_net_S3', S['mean_net_S3'], avg([rp_net(v, 0.0062) for v in pr]))
    lo3, hi3 = rp_ci(months, pm, n1, draws, reps_n)
    chk('ci_net_S1.lo95', S['ci_net_S1']['lo95'], lo3)
    chk('ci_net_S1.hi95', S['ci_net_S1']['hi95'], hi3)
    lo, hi = rp_ci(months, pm, pr, draws, reps_n)
    chk('ci_r.lo95', S['ci_r']['lo95'], lo)
    chk('ci_r.hi95', S['ci_r']['hi95'], hi)
    chk('mean_e', S['mean_e'], avg(e))
    lo2, hi2 = rp_ci(months, pm, e, draws, reps_n)
    chk('ci_e.lo95', S['ci_e']['lo95'], lo2)
    chk('ci_e.hi95', S['ci_e']['hi95'], hi2)
    h = len(e) // 2
    chk('mean_e_half1', S['mean_e_half1'], avg(e[:h]))
    chk('mean_e_half2', S['mean_e_half2'], avg(e[h:]))
    ed = sorted(e, reverse=True)
    top3 = avg(ed[3:]) if len(ed) > 3 else None
    chk('mean_e_without_top3', S['mean_e_without_top3'], top3)
    iss = [sorted({key[c] for a in t['trigger_adsh'].split('|') for c in ev[a]['ciks'].split('|')}) for t in P]
    contrib = {}
    for i_s, v in zip(iss, e):
        for c in i_s:
            contrib.setdefault(c, []).append(v)
    top = max(sorted(contrib), key=lambda c: math.fsum(contrib[c]))
    keep = [(mo, v) for i_s, mo, v in zip(iss, pm, e) if top not in i_s]
    n[0] += 2
    if top != S['top_issuer_cik']:
        bad.append(('top_issuer_cik', S['top_issuer_cik'], top))
    if len(P) - len(keep) != S['top_issuer_trades']:
        bad.append(('top_issuer_trades', S['top_issuer_trades'], len(P) - len(keep)))
    rest = avg([v for _, v in keep]) if len(keep) >= 5 else None
    chk('mean_e_without_top_issuer', S['mean_e_without_top_issuer'], rest)
    lo9, hi9 = rp_ci(months, [m for m, _ in keep], [v for _, v in keep], draws, reps_n) if len(keep) >= 5 else (None, None)
    chk('ci_e_without_top_issuer.lo95', S['ci_e_without_top_issuer']['lo95'], lo9)
    chk('ci_e_without_top_issuer.hi95', S['ci_e_without_top_issuer']['hi95'], hi9)
    n_comp = len({c for i_s in iss for c in i_s})
    n[0] += 3
    if n_comp != S['n_companies'] or len(P) != S['n_scheduled'] or len(set(pm)) != S['n_entry_months']:
        bad.append(('n_companies / n_scheduled / n_entry_months', (S['n_companies'], S['n_scheduled'], S['n_entry_months']),
                    (n_comp, len(P), len(set(pm)))))
    evd = [r for r in dec if r['phase'] == 'eval' and r['feature_valid'] == '1']
    lab = [fl(r['r14']) for r in evd if r['r14'] != '']
    drift = avg(lab) if evd and len(lab) >= 0.99 * len(evd) else None
    chk('drift.mean_r', S['drift']['mean_r'], drift)
    rd = [E[day_ix[t['decision_day']] + 15] / E[day_ix[t['decision_day']] + 1] - 1.0 for t in P]
    chk('delay_mean_r', S['delay_mean_r'], avg(rd))
    chk('delay_mean_net_S1', S['delay_mean_net_S1'], avg([rp_net(v, 0.0010) for v in rd]))
    qr = [E[day_ix[t['decision_day']] + 14] / E[day_ix[t['decision_day']]] - 1.0 for t in Q if t['status'] == 'resolved']
    qm = [t['month'] for t in Q]
    okq = len(Q) >= 10 and all(t['status'] == 'resolved' for t in Q)
    n[0] += 1
    if len(Q) != S['comparator']['n_scheduled']:
        bad.append(('comparator.n_scheduled', S['comparator']['n_scheduled'], len(Q)))
    lo5 = None
    if okq:
        chk('comparator.mean_r', S['comparator']['mean_r'], avg(qr))
        chk('minus_comparator', S['minus_comparator'], avg(pr) - avg(qr))
        lo5, hi5 = rp_ci_diff(months, pm, pr, qm, qr, draws, reps_n)
        chk('ci_minus_comparator.lo95', S['ci_minus_comparator']['lo95'], lo5)
        chk('ci_minus_comparator.hi95', S['ci_minus_comparator']['hi95'], hi5)
    C = {'C1_minimum_events': len(P) >= 15 and n_comp >= 5 and len(set(pm)) >= 6,
         'C2_incremental_excess': avg(e) > 0 and lo2 > 0,
         'C3_economic_S1': avg(n1) > 0 and lo3 > 0,
         'C4_beats_drift': None if drift is None else avg(pr) > max(0.0, drift),
         'C5_beats_asof_same_issuer_comparator': (avg(pr) - avg(qr) > 0 and lo5 is not None and lo5 > 0) if okq else None,
         'C6_both_halves': h >= 5 and len(e) - h >= 5 and avg(e[:h]) > 0 and avg(e[h:]) > 0,
         'C7_delayed_entry_net_S1': avg([rp_net(v, 0.0010) for v in rd]) > 0,
         'C8_not_top3_driven': top3 is not None and top3 > 0,
         'C9_not_one_issuer': rest is not None and rest > 0 and lo9 is not None and lo9 > 0}
    n[0] += len(C) + 1
    if C != crit:
        bad.append(('criteria', {k: (crit.get(k), C[k]) for k in C if crit.get(k) != C[k]}))
    if not C['C1_minimum_events']:
        want = 'INCOMPLETE (minimum event count not met)'
    elif any(v is False for v in C.values()):
        want = 'NOT SUPPORTED'
    elif any(v is None for v in C.values()):
        want = 'INCOMPLETE (unresolved: %s)' % ', '.join(k for k, v in C.items() if v is None)
    else:
        want = SUP
    if res['decision'] != want:
        bad.append(('decision', res['decision'], want))

    def cash(legs, acct, cfn):
        eq, hist = float(acct), []
        for a, z in legs:
            t_in, t_out = key_t[a] + HOUR, key_t[z] + HOUR
            c = cfn(hist, t_in)
            hist.append((t_in, eq))
            V = eq * (1.0 - c) * (E[z] / E[a])
            c2 = cfn(hist, t_out)
            hist.append((t_out, V))
            eq = V * (1.0 - c2)
        return eq

    def kraken(hist, t):
        v = math.fsum(x for tt, x in hist if t - 30 * DAY < tt < t)
        f = KRAKEN[0][1]
        for th, x in KRAKEN:
            if v >= th:
                f = x
        return f + 0.00021
    e0, eL = day_ix[res['calendar']['eval_decisions'][0]], day_ix[res['calendar']['eval_decisions'][1]]
    legs = {'primary': [(day_ix[t['decision_day']], day_ix[t['decision_day']] + 14) for t in P],
            'primary_delay': [(day_ix[t['decision_day']] + 1, day_ix[t['decision_day']] + 15) for t in P],
            'comparator': [(day_ix[t['decision_day']], day_ix[t['decision_day']] + 14) for t in Q],
            'buyhold': [(e0, eL + 14)]}
    for strat, lg in legs.items():
        if 'unresolved' in res['cash'][strat]:
            n[0] += 1
            if strat in ('primary', 'primary_delay') or (strat == 'comparator' and all(t['status'] == 'resolved' for t in Q)):
                bad.append(('cash leg left unresolved without a missing fix', strat))
            continue
        for sc, fn in (('S0', lambda h_, t_: 0.0), ('S1', lambda h_, t_: 0.0010), ('S2_kraken_dynamic', kraken), ('S3', lambda h_, t_: 0.0062)):
            for acct in (1000, 10000):
                chk('cash.%s.%s.%d' % (strat, sc, acct), res['cash'][strat][sc]['usd_%d' % acct]['final'], cash(lg, acct, fn))
        for c in (0, 5, 10, 20, 40, 62, 100):
            chk('cash.%s.grid.%d' % (strat, c), res['cash'][strat]['grid_final_usd_1000'][str(c)], cash(lg, 1000, lambda h_, t_, c=c: c / 1e4))
    return n[0], bad, True


def overlap(out, table):
    """Note A diagnostic: share of comparator holding days inside the planted flow (the 14 days after every Item 3.02 file
    date + 1, robust or not), split into days covered by resolved primaries and days covered only by unresolved ones."""
    d = datetime.date.fromisoformat
    fu, fr = set(), set()
    for r in table:
        if r['role'] == 'PRIMARY_PROXY_3_02':
            t0 = d(r['file_date']) + datetime.timedelta(days=1)
            (fr if r['availability'] == REG else fu).update(t0 + datetime.timedelta(days=j) for j in range(14))
    comp = [t for t in read_csv(os.path.join(out, 'trades.csv')) if t['strategy'] == 'comparator']
    days = [d(t['decision_day']) + datetime.timedelta(days=k) for t in comp for k in range(14)]
    if not days:
        return {'comparator_trades': 0}
    return {'comparator_trades': len(comp), 'share_in_planted_flow': round(sum(1 for x in days if x in fu or x in fr) / len(days), 3),
            'share_from_resolved_primaries': round(sum(1 for x in days if x in fr) / len(days), 3),
            'share_from_unresolved_only': round(sum(1 for x in days if x in fu and x not in fr) / len(days), 3)}


def main():
    t_start = time.time()
    a = dict(zip(sys.argv[1::2], sys.argv[2::2]))
    if set(a) != {'--protocol-dir', '--m-dir', '--p008-dir', '--work', '--out'}:
        raise SystemExit(__doc__)
    pdir, work, outp = a['--protocol-dir'], a['--work'], a['--out']
    os.makedirs(work, exist_ok=False)
    fx = Fx(pdir, a['--m-dir'], a['--p008-dir'], work)
    t8 = fx.t8
    rep = {'what': 'protocol 008-O v1.2 synthetic fixtures only (no network, no real data)',
           'runtime': {'python': sys.version.split()[0], 'implementation': platform.python_implementation(), 'platform': platform.platform(),
                       'machine': platform.machine(), 'executable_flags': '-B -I (fresh subprocess per run)'},
           'code_sha256': sha_file(fx.code), 'inputs_config_sha256': sha_file(os.path.join(pdir, INPUTS)),
           'p008m_sha256': sha_file(os.path.join(a['--m-dir'], 'p008m.py')), 'cases': {}, 'checks': {}}
    worlds = [('null', {}), ('planted_k0.010', {'kappa': 0.010}), ('planted_k0.020', {'kappa': 0.020}),
              ('attention_only', {'kappa': 0.010, 'union': True}), ('single_issuer', {'kappa': 0.020, 'only_cik': fx.iss[0]}),
              ('issuer_concentrated', {'kappa': 0.030, 'only_cik': fx.iss[0]})]
    seeds = (801, 802, 803, 804)
    results, outs, sims, ws, tabs, stored = {}, {}, {}, {}, {}, {}

    def go(name, w, sim, mods=None):
        ws[name], sims[name] = w, sim
        root, cpath, stored[name], tabs[name] = fx.case(name, w, sim, mods)
        outs[name] = os.path.join(work, name, 'out')
        results[name] = fx.run(root, cpath, outs[name])
        rep['cases'][name] = summary(results[name], outs[name])
    for label, kw in worlds:
        for sd in seeds:
            name = '%s-s%d' % (label, sd)
            w = fx.concentrated(name, sd) if label == 'issuer_concentrated' else fx.clustered(name, sd)
            go(name, w, t8.simulate(sd, fx.filings(w), **kw))
    for sd in seeds:
        name = 'reverse_causality-s%d' % sd
        sim = t8.simulate(sd, (), rho=0.04)
        go(name, fx.momentum(name, sim, sd), sim)
    # R7: the reviewer's split world. Every second Item 3.02 filing of the flow issuer X is co-filed with a co-registrant W < X;
    # the drift still follows X's filings, so the prices are the unsplit world's.
    X, Wc = fx.iss[0], fx.tp.cik(299)
    for sd in seeds:
        base, name, sp, k = 'single_issuer-s%d' % sd, 'single_issuer_split-s%d' % sd, [], 0
        for s in ws[base]['specs']:
            x = dict(s)
            x.pop('adsh', None)
            if x['ciks'] == [X] and '3.02' in x['items']:
                k += 1
                if k % 2 == 0:
                    x['ciks'] = sorted([Wc, X])
            sp.append(x)
        go(name, fx.world(name, sp), sims[base])
    # R3: C5 needs >= 10 comparator trades. A planted 0.020 world with 16 non-3.02 filings schedules 5-9 of them.
    name = 'planted_k0.020_few_comparators-s801'
    w = fx.clustered(name, 801, n_cmp=16)
    go(name, w, t8.simulate(801, fx.filings(w), kappa=0.020))
    rep['design'] = {
        'noise': 'SOL hourly multiplicative noise 0.8165% (about 4% per day); BTC daily = 0.5 x SOL daily + 2% noise (protocol 008 simulator)',
        'events': ('30 clustered Item 3.02 filings (+40% follow-ons, about 20% filed in the morning and therefore reading-dependent) and 80 '
                   'non-3.02 filings of the same 8 synthetic issuers over 2025-01-01..2026-10-29, plus one co-registrant 3.02 filing; '
                   'acceptance digits inside the reading-robust window for all others'),
        'planted': 'SOL drift kappa per day on the 14 days after every Item 3.02 file date + 1 (robust or not)',
        'attention_only': 'the same drift after any filing, 3.02 or not (attention, no capital-specific flow)',
        'single_issuer': "drift only after one issuer's 3.02 filings",
        'reverse_causality': 'filings follow SOL rallies; SOL drift = 0.04 x own trailing 7-day return; no event effect',
        'issuer_concentrated': ('v1.1: 18 raises by iss[0] and 14 by the seven other issuers, each more than 30 days from every '
                                'iss[0] raise (about 10% filed in the morning), 80 non-3.02 filings; the drift, 0.030 per day, '
                                'follows only iss[0] raises. Expected: C9 fails, so not supported'),
        'single_issuer_split': ("v1.1 (the reviewer's T2): the single-issuer world with every second iss[0] Item 3.02 filing co-filed "
                                'with a co-registrant whose CIK is smaller; same prices'),
        'few_comparators': ('v1.1: planted 0.020, seed 801, 16 instead of 80 non-3.02 filings, so 7 comparator trades. Chosen on '
                            'fixtures: 14, 16, 18 and 20 filings gave 7-9 trades and C5 unresolved; 22 and 25 gave 10 trades and a '
                            'resolved C5'),
        'scope_note': ('four fixed seeds per world illustrate engineering and rough power only; they do not calibrate a detectable '
                       'economic effect or bound real effect sizes'),
        'history': ('v1.0: seeds 801-804 and the worlds null, planted 0.010, attention-only, single-issuer and reverse causality were '
                    'fixed before the first run. Run 1 used the draft comparator rule of protocol 008 (comparator days exclude only a '
                    'same-day primary): planted 0.010 was supported in 1/4 seeds, because comparator trades overlapped the 14 days '
                    'after primaries. The 14-day clear window for comparator days was adopted before any real data (design change, '
                    'synthetic evidence only). Run 2: planted 0.010 supported in 2/4 seeds. The planted 0.020 world was added after '
                    'run 2 as the detection check; planted 0.010 is reported without a pass threshold. On 008-M v1.2 the first freeze '
                    'attempt found that the mutant ignoring as-of eligibility survived, so a dedicated comparator-eligibility case was '
                    'added. v1.1 keeps those worlds byte for byte and adds the issuer-concentrated world, the split world and the '
                    'few-comparator case for the review of v1.0, choosing their parameters on fixtures only. A first issuer-'
                    'concentrated draft (60% of the v1.0 raise clusters from iss[0], drift 0.030 after its raises) was supported in '
                    '3 of 4 seeds, because trades of other issuers held through iss[0] drift; v1.1 therefore keeps other issuers\' '
                    'raises more than 30 days from every iss[0] raise. Case '
                    "digests compared across interpreters exclude the stored 008-M metadata file's sha256 and the capture record's "
                    'sha256 and time, which carry the generating interpreter\'s runtime stamp and the wall clock.')}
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
                and tally['single_issuer']['supported'] == 0 and tally['reverse_causality']['supported'] == 0
                and tally['issuer_concentrated']['supported'] == 0,
        'rule': ('null 0/4 supported; planted 0.020 >= 3/4 supported; attention-only, single-issuer, issuer-concentrated and '
                 'reverse-causality 0/4 supported; planted 0.010 reported only'),
        'note': 'See design.history: the planted 0.020 threshold was set after runs 1-2 of the v1.0 suite; engineering illustration only.'}
    conc = [results['issuer_concentrated-s%d' % sd].get('criteria') or {} for sd in seeds]
    only9 = [c.get('C9_not_one_issuer') is False and all(v is True for k, v in c.items() if k != 'C9_not_one_issuer') for c in conc]
    rep['checks']['c9_bites_when_flow_is_one_issuer'] = {
        'pass': all(c.get('C9_not_one_issuer') is False for c in conc) and sum(only9) >= 3,
        'c9_false_by_seed': [c.get('C9_not_one_issuer') is False for c in conc], 'only_c9_fails_by_seed': only9,
        'rule': 'C9 fails in every seed, and in at least 3 of 4 seeds it is the only criterion that fails'}
    few = results['planted_k0.020_few_comparators-s801']
    nq = (few.get('stats') or {}).get('comparator', {}).get('n_scheduled')
    rep['checks']['c5_unresolved_below_ten_comparators'] = {
        'pass': nq is not None and 5 <= nq <= 9 and few['criteria']['C5_beats_asof_same_issuer_comparator'] is None
                and few['decision'] != SUP and 'ci_minus_comparator' not in few['stats'],
        'comparator_trades': nq, 'decision': few['decision']}
    sp_rows = {}
    for sd in seeds:
        b0, s0 = results['single_issuer-s%d' % sd], results['single_issuer_split-s%d' % sd]
        keys = ('n_scheduled', 'n_companies', 'top_issuer_trades', 'mean_e', 'mean_e_without_top_issuer')
        sp_rows[str(sd)] = {'same': all(b0['stats'].get(k) == s0['stats'].get(k) for k in keys)
                            and b0['stats']['ci_e_without_top_issuer'] == s0['stats']['ci_e_without_top_issuer']
                            and all(b0['criteria'][c] == s0['criteria'][c] for c in ('C1_minimum_events', 'C2_incremental_excess', 'C9_not_one_issuer')),
                            'base': [b0['stats'].get(k) for k in keys[:3]], 'split': [s0['stats'].get(k) for k in keys[:3]]}
    tr_split = [t for sd in seeds for t in read_csv(os.path.join(outs['single_issuer_split-s%d' % sd], 'trades.csv'))
                if t['strategy'] == 'primary' and '|' in t['trigger_ciks']]
    rep['checks']['co_registrant_with_smaller_cik_joins_its_issuer'] = {
        'pass': all(v['same'] for v in sp_rows.values()) and len(tr_split) > 0, 'by_seed': sp_rows,
        'split_primary_trades': len(tr_split)}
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
    em = rep['checks']['event_mapping_and_exclusions']
    em['pass'] = em['pass'] and em['excluded_expected']['comparator_other_issuer_untimed'] > 0     # v1.2: the untimed count is exercised
    rec_ok = []
    for n in results:
        cr = results[n]['gates']['B']['event_counts'].get('capture_record') or {}
        rec_ok.append(cr.get('files', 0) > 0 and cr.get('sha256') == sha_file(os.path.join(work, n, 'data', VDIR, 'capture-record-008M.json')))
    rep['checks']['capture_record_quoted'] = {'pass': all(rec_ok) and len(rec_ok) == len(results)}
    sig_bad, blocked = {}, 0
    for n in outs:
        if os.path.exists(os.path.join(outs[n], 'decisions.csv')):
            b, k = signal_check(outs[n])
            blocked += k
            if b:
                sig_bad[n] = b[:5]
    rep['checks']['signals_exact_with_comparator_clear_window'] = {'pass': not sig_bad and blocked > 0, 'mismatched_days': sig_bad,
                                                                  'comparator_days_blocked_by_recent_primary': blocked}
    rep['checks']['issuer_key_cik_components'] = issuer_key_check(outs, results, tabs)
    rv, rbad, nfull = 0, {}, 0
    for n in outs:
        if 'stats' not in results[n]:
            continue
        k, b, full = replay_case(outs[n], tabs[n])
        rv += k
        nfull += int(full)
        if b:
            rbad[n] = [str(x)[:300] for x in b[:5]]
    rep['checks']['independent_replay_every_case'] = {'pass': not rbad and nfull >= 20, 'values_compared': rv, 'full_replays': nfull,
                                                      'cases': sum(1 for n in outs if 'stats' in results[n]), 'mismatches': rbad}
    rep['diagnostics'] = {'comparator_overlap_with_planted_flow': {n: overlap(outs[n], tabs[n]) for n in sorted(outs)
                                                                   if n.startswith('planted_k0.0') and '_few_' not in n}}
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
    X0 = t8.k_of(2025, 12, 1)
    sim_c = copy.deepcopy(sims[P])
    for t in sim_c['sol_h']:
        if t >= X0:
            sim_c['sol_h'][t] *= 0.7
    for d in sim_c['btc_d']:
        if d >= X0:
            sim_c['btc_d'][d] *= 1.2
    specs_c = [copy.deepcopy(s) for s in ws[P]['specs'] if dkey(s['fd']) + DAY < X0]
    for s in specs_c:
        s.pop('adsh', None)
    late = next(d for d in fx.bd if kd(d) >= X0 + 3 * DAY)
    specs_c.append(fx.tp.spec('LATE', [fx.tp.cik(990)], late.isoformat(), P2, late.isoformat() + ' 13:00:00', docs=1))
    w_c = fx.world('causality', specs_c)
    root_c, cpath_c, st_c, _ = fx.case('causality', w_c, sim_c)
    fx.run(root_c, cpath_c, os.path.join(work, 'causality', 'out'))
    A = read_csv(os.path.join(outs[P], 'decisions.csv'))
    Bc = read_csv(os.path.join(work, 'causality', 'out', 'decisions.csv'))
    dcols = ['sol_mom7', 'btc_mom7', 'feature_valid', 'sig_primary', 'sig_comparator', 'sched_primary', 'sched_comparator', 'ols_rows', 'yhat_status', 'yhat']
    xday = t8.day(X0)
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
        'capture_tool_swapped': ('DATA GATE', {'capture_tool_swapped': True}, None),
        'record_names_another_capture_tool': ('MEASUREMENT GATE', {'record_edit': lambda r: r['tools_sha256'].update({'capture_008m.py': '0' * 64})}, None),
        'record_names_another_list': ('MEASUREMENT GATE', {'record_edit': lambda r: r.update({'sha256_list': '0' * 64})}, None),
        'record_stopped_before_metadata': ('MEASUREMENT GATE', {'record_stopped_at': 'phase2 refused (exit 3)'}, None),
        'record_digest_field_edited': ('MEASUREMENT GATE', {'record_edit': lambda r: r.update({'metadata_results_canonical_sha256': '0' * 64})}, None),
        'json_status_tampered': ('MEASUREMENT GATE', {'json_status_tampered': True}, 'all_unresolved'),
        'denominators_tampered': ('MEASUREMENT GATE', {'denominators_tampered': True}, None),
        'phase1_body_tampered': ('MEASUREMENT GATE', {'phase1_body_tampered': True}, None),
        'capture_record_missing': ('DATA GATE', {'capture_record_missing': True}, None),
        'runs_forged_outputs_regenerated': ('MEASUREMENT GATE', {'runs_forged': True}, None),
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
    fg = rep['checks']['gate_runs_forged_outputs_regenerated']
    fg['pass'] = fg['pass'] and fg['metadata_status'] == 'METADATA_ACCEPTED_ASSUMED_LAG_SCREEN_ONLY'    # only the record can catch it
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
        'pass': mz['pass'] and bool(mz['excluded_expected']['comparator_same_issuer_not_eligible'])
                and tz[adz['ZC1']]['asof_comparator'] == 'UNRESOLVED_AVAILABILITY' and tz[adz['ZC2']]['asof_comparator'] == 'INELIGIBLE_NO_EARLIER_RESOLVED_PRIMARY'
                and tz[adz['ZP1']]['availability'] == REG and adz['ZP1'] in evz and adz['ZC1'] not in evz and adz['ZC2'] not in evz and adz['ZP2'] not in evz,
        'mapping': mz, 'planted': {k: (tz[v]['role'], tz[v]['availability'], tz[v]['asof_comparator']) for k, v in adz.items() if k.startswith('Z')}}
    # v1.2 (F4): a non-3.02 filing co-filed by the two smallest traded issuers of the reference case joins them into one issuer
    trP = [t for t in read_csv(os.path.join(outs[P], 'trades.csv')) if t['strategy'] == 'primary']
    evP = {r['adsh']: r for r in read_csv(os.path.join(outs[P], 'events.csv'))}
    keyP = components(tabs[P])
    traded = sorted({keyP[c] for t in trP for a in t['trigger_adsh'].split('|') for c in evP[a]['ciks'].split('|')})
    spk = [dict(x) for x in ws[P]['specs']]
    for x in spk:
        x.pop('adsh', None)
    spk.append(fx.tp.spec('K000', traded[:2], fx.bd[200].isoformat(), C2, fx.bd[200].isoformat() + ' 13:00:00', docs=1))
    wk = fx.world('cofiled-comparator', spk)
    root_k, cpath_k, st_k, tab_k = fx.case('cofiled-comparator', wk, sims[P])
    ok_dir = os.path.join(work, 'cofiled-comparator', 'out')
    rk = fx.run(root_k, cpath_k, ok_dir)
    whole, prim_only = components(tab_k), components([r for r in tab_k if r['role'] == 'PRIMARY_PROXY_3_02'])
    trk = [t for t in read_csv(os.path.join(ok_dir, 'trades.csv')) if t['strategy'] == 'primary'] if 'stats' in rk else []
    evk = {r['adsh']: r for r in read_csv(os.path.join(ok_dir, 'events.csv'))} if 'stats' in rk else {}
    cs_k = [c for t in trk for a in t['trigger_adsh'].split('|') for c in evk[a]['ciks'].split('|')]
    n_whole, n_prim = len({whole[c] for c in cs_k}), len({prim_only[c] for c in cs_k})
    rep['checks']['cofiled_comparator_joins_two_issuers'] = {
        'pass': len(traded) >= 2 and 'stats' in rk and [t['decision_day'] for t in trk] == [t['decision_day'] for t in trP]
                and rk['stats']['n_companies'] == n_whole == len(traded) - 1 and n_prim == len(traded),
        'issuers_traded_without_it': len(traded), 'n_companies': (rk.get('stats') or {}).get('n_companies'),
        'components_whole_table': n_whole, 'components_primaries_only': n_prim, 'co_filers': traded[:2]}
    rep['checks']['cash_and_return_replay'] = t8.cash_replay(outs[P], results[P])
    rep['checks']['bootstrap_replay'] = t8.boot_replay(outs[P], results[P])
    rep['checks']['ols_numpy_crosscheck'] = t8.ols_crosscheck(outs[P])
    rep['all_pass'] = all(v['pass'] for v in rep['checks'].values() if 'pass' in v)
    rep['checks_counted'] = sum(1 for v in rep['checks'].values() if 'pass' in v)
    rep['runtime']['suite_wall_seconds'] = round(time.time() - t_start, 1)
    open(outp, 'x').write(json.dumps(rep, indent=1, sort_keys=True) + '\n')
    print(json.dumps({'all_pass': rep['all_pass'], 'tally': {k: (v['supported'], v['incomplete'], v['not_supported']) for k, v in tally.items()},
                      'checks': {k: v.get('pass', v) for k, v in rep['checks'].items()}, 'seconds': rep['runtime']['suite_wall_seconds']},
                     sort_keys=True, default=str))


if __name__ == '__main__':
    main()
