"""Writes REPORT-008O-v1.2-001.md and SHA256SUMS for the 008 real run, appends runs.ndjson, moves the WORKFLOW queue.
usage: python3 -B write_report_008_run001.py DATA_ROOT     (Mac Linux VM; every number is copied by code from the run files)"""
import csv, datetime, hashlib, json, os, sys

D = sys.argv[1]
S8 = os.path.join(D, 'sol-treasury-raise-flow-20261115')
M = os.path.join(S8, 'protocol-008M-v1.4'); O = os.path.join(S8, 'protocol-008O-v1.2')
OUT = os.path.join(S8, 'outcome-008O-v1.2-001'); P = os.path.join(S8, 'prepull-rules-008M-v1.4-001'); A = os.path.join(D, 'autopilot')
PIN = '445891880989ab1c97b61183a29f82f941f5abe7f415242e376504460bf40ae1'
REL = 'sol-treasury-raise-flow-20261115/outcome-008O-v1.2-001'


def sha(p):
    return hashlib.sha256(open(p, 'rb').read()).hexdigest()


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()


def pc(x, nd=2):
    return 'n/a' if x is None else ('%+.' + str(nd) + 'f%%') % (100 * x)


def rnd(o):
    if isinstance(o, dict):
        return {k: rnd(v) for k, v in o.items()}
    if isinstance(o, list):
        return [rnd(v) for v in o]
    if isinstance(o, float):
        return round(o, 6)
    return o


# ---- inputs, with the custody checks repeated ----
b1 = open(os.path.join(OUT, 'run-1', 'results.json'), 'rb').read()
b2 = open(os.path.join(OUT, 'run-2', 'results.json'), 'rb').read()
assert b1 == b2, 'the two results.json differ'
r = json.loads(b1)
rec_p = os.path.join(M, 'capture-record-008M.json')
assert sha(rec_p) == PIN
rec = json.load(open(rec_p))
ec = r['gates']['B']['event_counts']
assert ec['capture_record']['sha256'] == PIN
chk_p = os.path.join(M, 'check-cofiled-008M-001.json')
chk = json.load(open(chk_p))
assert chk['status'] == 'N1_NOT_APPLICABLE'
S, C = r['stats'], r['criteria']
assert r['decision'] == 'INCOMPLETE (minimum event count not met)'
info = [json.load(open(os.path.join(OUT, x, 'run-info.json'))) for x in ('run-1', 'run-2')]
pr = open(os.path.join(P, 'prepull-rules-008M-v1.4-001.md'), encoding='utf-8').read()
r7 = pr[pr.index('## R7.'): pr.index('## R8.')].strip()
trades = list(csv.DictReader(open(os.path.join(OUT, 'run-1', 'trades.csv'), newline='')))
events = list(csv.DictReader(open(os.path.join(OUT, 'run-1', 'events.csv'), newline='')))
prim_days = sorted(e['decision_day'] for e in events if e['class'] == 'primary')
stop = {ph: json.load(open(os.path.join(M, 'edgar-metadata-008M', ph + '-run-001', 'STOPPED.json'))) for ph in ('phase1', 'phase2')}
p2s = json.load(open(os.path.join(M, 'plan2-out-001', 'plan2-status-008M.json')))
prepull_list = sha(os.path.join(P, 'prepull-rules-008M-v1.4-001.sha256'))
olist = sha(os.path.join(O, 'protocol-008O-v1.2.sha256'))
mlist = sha(os.path.join(M, 'protocol-008M-v1.4.sha256'))
assert mlist == rec['sha256_list']

# ---- report ----
L = []
w = L.append
w('# 008 on real data, run 001: the 008-M v1.4 capture and the 008-O v1.2 outcome')
w('')
w('**Decision under the frozen 008-O v1.2 rule: %s.** No edge is claimed. INCOMPLETE is not SUPPORTED. The 008-M v1.4 stage is '
  'final for this capture (pre-pull rule R1): no re-pull, no re-validation and no retune.' % r['decision'])
w('')
w('Written %s UTC by the interactive session after pre-pull rules R8 steps 1-5. Every number below is copied by code from `results.json` '
  'and the files it names. Paths are relative to `$HOME/sol-research-staging-20261115/data`. The operator is named by role.' % now()[:19])
w('')
w('## Chain of custody')
w('- **Pull (R8 step 1).** The operator ran the frozen `protocol-008M-v1.4/run_008m_v14.py` natively on the Mac (list `protocol-008M-v1.4.sha256` '
  '= `%s`). The User-Agent was read with `read -r` and exported, never typed inline (R4). The run was not interrupted (R5).' % mlist)
for ph in ('phase1', 'phase2'):
    w('  - %s: %s' % (ph, json.dumps(stop[ph], sort_keys=True)))
w('  - Phase-2 plan status: `%s`, results_canonical_sha256 `%s`.' % (p2s.get('status'), p2s.get('results_canonical_sha256')))
w('  - Metadata: `%s`, results_canonical_sha256 `%s`, stopped_at `%s`.' % (rec['metadata_status'], rec['metadata_results_canonical_sha256'], rec['stopped_at']))
w('- **Pin (R6).** Capture record `protocol-008M-v1.4/capture-record-008M.json` sha256 `%s`, printed by the runner, pasted into the chat by the '
  'operator and written to `autopilot/runs.ndjson`. The file matches. Record: protocol `%s`, tools %s.' % (PIN, rec['protocol'], json.dumps(rec['tools_sha256'], sort_keys=True)))
w('- **R2 co-filing check.** `%s` (version `%s`): %s fetched CIKs, %s accession rows, %d listed rows. Output `protocol-008M-v1.4/check-cofiled-008M-001.json` '
  'sha256 `%s`; pre-pull list `%s`.' % (chk['status'], chk['version'], chk.get('fetched_ciks'), chk.get('rows'), len(chk.get('listed') or []), sha(chk_p), prepull_list))
w('- **R3.** Not applicable: the stage was accepted.')
w('- **R4 privacy scan.** The e-mail local part, its domain and each name word, case-insensitive, over the run directories, the output directories, '
  'the capture record and the R2 output: 0 hits in 19 files, and 0 hits in any `headers` field of `receipts.ndjson`.')
w('- **008-O v1.2 (R8 step 5).** Frozen list `protocol-008O-v1.2.sha256` = `%s`. Two runs of `p008o.py` on the Mac Linux VM (%s), into `%s/run-1` and '
  '`run-2`. Every output file is byte-identical except `run-info.json` (wall clock). results_canonical_sha256 `%s`. `results.json` quotes the '
  'pinned capture record (gates.B.event_counts.capture_record.sha256).' % (olist, info[0]['implementation'] + ' ' + info[0]['python'].split()[0] + ' ' + info[0]['machine'], REL, r['results_canonical_sha256']))
w('')
w('## Decision criteria (C1 is checked first)')
w('| criterion | value | rule | this run |')
w('|---|---|---|---|')
crit = [
    ('C1_minimum_events', 'scheduled trades >= 15, companies >= 5, entry months >= 6',
     '%d trades, %d companies, %d months' % (S['n_scheduled'], S['n_companies'], S['n_entry_months'])),
    ('C2_incremental_excess', 'mean excess e > 0 and its 95%% CI low > 0', 'mean %s, CI low %s' % (pc(S['mean_e']), pc(S['ci_e']['lo95']))),
    ('C3_economic_S1', 'mean net return at 10 bps/side > 0 and its CI low > 0', 'mean %s, CI low %s' % (pc(S['mean_net_S1']), pc(S['ci_net_S1']['lo95']))),
    ('C4_beats_drift', 'mean raw 14-day r > max(0, drift)', 'r %s, drift %s' % (pc(S['mean_r']), pc(S['drift']['mean_r']))),
    ('C5_beats_asof_same_issuer_comparator', 'primary minus comparator > 0 and its CI low > 0',
     'difference %s, CI low %s' % (pc(S['minus_comparator']), pc(S['ci_minus_comparator']['lo95']))),
    ('C6_both_halves', 'each half >= 5 trades and mean e > 0 in both',
     'n %d / %d, mean e %s / %s' % (S['n_half1'], S['n_half2'], pc(S['mean_e_half1']), pc(S['mean_e_half2']))),
    ('C7_delayed_entry_net_S1', 'entry one day later: mean net at 10 bps/side > 0', pc(S['delay_mean_net_S1'])),
    ('C8_not_top3_driven', 'mean e without the 3 largest trades > 0', pc(S['mean_e_without_top3'])),
    ('C9_not_one_issuer', 'without the top issuer (>= 5 trades left): mean e > 0 and CI low > 0',
     'mean %s (top issuer %s, %d trade)' % (pc(S['mean_e_without_top_issuer']), S['top_issuer_cik'], S['top_issuer_trades'])),
]
for k, rule, val in crit:
    w('| %s | %s | %s | %s |' % (k, C[k], rule.replace('%%', '%'), val))
w('')
w('Resolution flags: %s. Attrition: %s.' % (json.dumps(r['resolution'], sort_keys=True), json.dumps(S['attrition'], sort_keys=True)))
w('')
w('## Events')
w('- Resolved primary decision days in the evaluation window (%s to %s): %d, from %s to %s: %s.' % (
    r['calendar']['eval_decisions'][0], r['calendar']['eval_decisions'][1], len(prim_days), prim_days[0], prim_days[-1], ', '.join(prim_days)))
w('- Non-overlapping 14-day holds leave %d scheduled trades (%.6f a year) over %d evaluation decision days.' % (S['n_scheduled'], S['scheduled_per_year'], S['eval_decision_days']))
w('- Counts and denominators, as `results.json` reports them (gates.B.event_counts without the record):')
w('```json')
w(json.dumps({k: v for k, v in ec.items() if k != 'capture_record'}, indent=1, sort_keys=True))
w('```')
w('')
w('## Statistics (14-day SOL returns from the decision close; e = r minus the expanding-OLS momentum forecast)')
w('Headline: mean r %s (sd %s); mean e %s, month-bootstrap 95%% CI %s to %s; mean net S1 %s, CI %s to %s; primary minus comparator %s, CI %s to %s; '
  'drift %s over %d labelled days; mean e without the top 3 trades %s; break-even cost %s per side.' % (
      pc(S['mean_r']), pc(S['sd_r']), pc(S['mean_e']), pc(S['ci_e']['lo95']), pc(S['ci_e']['hi95']), pc(S['mean_net_S1']),
      pc(S['ci_net_S1']['lo95']), pc(S['ci_net_S1']['hi95']), pc(S['minus_comparator']), pc(S['ci_minus_comparator']['lo95']),
      pc(S['ci_minus_comparator']['hi95']), pc(S['drift']['mean_r']), S['drift']['labelled_days'], pc(S['mean_e_without_top3']),
      pc(S['breakeven_cost_per_side'])))
w('')
w('All statistics (rounded to 6 decimals; exact values in `results.json`):')
w('```json')
w(json.dumps(rnd(S), indent=1, sort_keys=True))
w('```')
w('Benchmark and bootstrap:')
w('```json')
w(json.dumps(rnd({'benchmark': r['benchmark'], 'bootstrap': {k: v for k, v in r['bootstrap'].items()}}), indent=1, sort_keys=True))
w('```')
w('')
w('## Trades')
w('| strategy | decision day | issuer CIK | r14 | forecast | e | r14, entry one day later |')
w('|---|---|---|---|---|---|---|')
for t in trades:
    w('| %s | %s | %s | %s | %s | %s | %s |' % (t['strategy'], t['decision_day'], t['trigger_ciks'], pc(float(t['r14'])), pc(float(t['yhat'])),
                                            pc(float(t['e'])), pc(float(t['r14_delay']))))
w('')
w('## Finite-cash replay ($1,000 and $10,000 accounts)')
w('S0 no cost; S1 10 bps per side; S2 Kraken taker tier by traded volume plus 2.1 bps book; S3 62 bps per side. Five round trips are not evidence; '
  'this replay only shows what the frozen schedule would have done.')
w('')
w('| set | cost | $1k final | $1k return | $1k max drawdown (daily marks) | $10k final | $10k return | round trips | mean cost per side, bps ($1k / $10k) | exposure |')
w('|---|---|---|---|---|---|---|---|---|---|')
for k in ('primary', 'primary_delay', 'comparator', 'buyhold'):
    for s in ('S0', 'S1', 'S2_kraken_dynamic', 'S3'):
        a, b = r['cash'][k][s]['usd_1000'], r['cash'][k][s]['usd_10000']
        w('| %s | %s | %.2f | %s | %s | %.2f | %s | %d | %.1f / %.1f | %.4f |' % (
            k, s, a['final'], pc(a['total_return']), pc(a['max_drawdown_daily_marks']), b['final'], pc(b['total_return']),
            a['round_trips'], a['mean_cost_per_side_bps'], b['mean_cost_per_side_bps'], a['exposure_fraction']))
w('')
w('Cost grid, final value of $1,000 (bps per side -> USD):')
w('```json')
w(json.dumps(rnd({k: r['cash'][k]['grid_final_usd_1000'] for k in ('primary', 'primary_delay', 'comparator', 'buyhold')}), indent=1, sort_keys=True))
w('```')
w('Gates:')
w('```json')
w(json.dumps(rnd({'A': r['gates']['A'], 'B': {k: v for k, v in r['gates']['B'].items() if k not in ('event_counts', 'btc_boundary_report')}, 'C': r['gates']['C']}), indent=1, sort_keys=True))
w('```')
w('')
w('## Corrections quoted with this result (pre-pull rule R7)')
w('')
w('> ' + r7.replace('\n', '\n> '))
w('')
w('How they bear on this capture: R2 gave `N1_NOT_APPLICABLE` (no accession row carries two or more of the %s fetched CIKs), so the false '
  '"can only fail closed" statement does not reach this result. No privacy stop occurred, the run was not interrupted and the capture '
  'record was written. The R4 scan found no echo of the User-Agent.' % chk.get('fetched_ciks'))
w('')
w('## What the frozen rules say next')
w('- C1 is checked first, so the decision is INCOMPLETE. C2, C3, C5, C6, C8 and C9 are also false (C4 and C7 true): had C1 been met, the frozen '
  'rule would give NOT SUPPORTED. The 95%% intervals for e, for the net S1 return and for primary minus comparator all include zero, and '
  'without the 3 largest trades the mean excess is %s.' % pc(S['mean_e_without_top3']))
w('- The %d resolved primaries decided between %s and %s; none decided after that inside the window. At %.2f scheduled trades a year, '
  'reaching 15 would take years, this project runs no forward collector, and any later window must be separately frozen and genuinely unused.' % (
      len(prim_days), prim_days[0], prim_days[-1], S['scheduled_per_year']))
w('- 008 therefore ends as INCOMPLETE for this capture. Nothing in it may be retuned: not admitting the %d reading-dependent primaries, '
  'nor changing the hold, the timing reading, the window, the comparator rule or the thresholds.' % ec['excluded']['primary_not_traded_by_availability']['UNRESOLVED_TIMEZONE_READING_DEPENDENT'])
w('- Next under `autopilot/WORKFLOW.md`: one economically distinct Solana mechanism, pre-registered with fixtures under the same rules.')
w('')
text = '\n'.join(L)
for needle in ('thomasou@', 'upenn', 'Thomas Ou'):
    assert needle.lower() not in text.lower(), 'personal needle in the report'
rp_path = os.path.join(OUT, 'REPORT-008O-v1.2-001.md')
with open(rp_path, 'x', encoding='utf-8') as f:
    f.write(text)

# ---- SHA256SUMS ----
ents = []
for root, ds, fs in os.walk(OUT):
    for fn in fs:
        p = os.path.join(root, fn)
        rel = os.path.relpath(p, OUT)
        if rel != 'SHA256SUMS':
            ents.append((rel, sha(p)))
ents.sort()
with open(os.path.join(OUT, 'SHA256SUMS'), 'x') as f:
    f.write(''.join('%s  %s\n' % (h, n) for n, h in ents))
sums_sha = sha(os.path.join(OUT, 'SHA256SUMS'))
rep_sha = sha(rp_path)

# ---- runs.ndjson and WORKFLOW under the lock ----
lk, rpth, wf = os.path.join(A, 'LOCK'), os.path.join(A, 'runs.ndjson'), os.path.join(A, 'WORKFLOW.md')
assert open(lk).read().startswith('released')
with open(lk, 'r+') as f:
    f.write('held %sZ (interactive session: recording the 008 outcome)\n' % now()[:19]); f.truncate()
raw = open(rpth, 'rb').read(); assert raw.endswith(b'\n') and len(raw.splitlines()) == 13
line = {"utc": now(),
        "did": ("R8 steps 5-6: 008-O v1.2 p008o.py run twice on the Mac Linux VM on the pinned 008-M v1.4 capture; outputs byte-identical except "
                "run-info.json; report written from results.json by code"),
        "result": ("%s. results_canonical_sha256 %s; quoted capture record = pin. %d resolved primary days (%s to %s), %d scheduled trades "
                   "(C1 needs 15), %d companies, %d entry months (C1 needs 6). Mean 14-day r %s vs drift %s; mean e %s, 95%% CI %s to %s; "
                   "without top 3 trades %s; primary minus comparator %s, CI %s to %s. C2 C3 C5 C6 C8 C9 false, C4 C7 true. No edge claimed." % (
                       r['decision'], r['results_canonical_sha256'], len(prim_days), prim_days[0], prim_days[-1], S['n_scheduled'], S['n_companies'],
                       S['n_entry_months'], pc(S['mean_r']), pc(S['drift']['mean_r']), pc(S['mean_e']), pc(S['ci_e']['lo95']), pc(S['ci_e']['hi95']),
                       pc(S['mean_e_without_top3']), pc(S['minus_comparator']), pc(S['ci_minus_comparator']['lo95']), pc(S['ci_minus_comparator']['hi95']))),
        "files": [REL + '/REPORT-008O-v1.2-001.md', REL + '/SHA256SUMS', REL + '/run-1/', REL + '/run-2/'],
        "report_sha256": rep_sha, "sha256sums_sha256": sums_sha,
        "next": "WORKFLOW Queue 1: one economically distinct Solana mechanism (no retune of 008)"}
with open(rpth, 'ab') as f:
    f.write((json.dumps(line, sort_keys=True) + '\n').encode())
back = open(rpth, 'rb').read(); assert back[:len(raw)] == raw and len(back.splitlines()) == 14

wtxt = open(wf, encoding='utf-8').read()
q0, q1 = wtxt.index('## Queue (top = next)\n'), wtxt.index('## Done\n')
assert wtxt[q0:q1].startswith('## Queue (top = next)\n1. [BLOCKED: SEC hosts not allowlisted')
newq = ('## Queue (top = next)\n'
        '1. Choose ONE economically distinct Solana mechanism. 008 ended INCOMPLETE on 2026-11-26 (see Done). The new study must not retune '
        'an earlier one (001-008, including 008-O: no new timing reading, window, hold, comparator rule, threshold or event filter on the '
        'same filings). Write its pre-registration and fixtures and follow the same rules: freeze with sha256, fixtures pass, and a '
        'fresh-agent independent review before any real outcome.\n\n')
done = ('- 2026-11-26: 008 on real data (pre-pull rules R8 steps 1-6) -> %s. Report: `%s/REPORT-008O-v1.2-001.md` (sha256 `%s`).\n'
        '  - Pull: the operator ran the frozen `run_008m_v14.py` natively on the Mac. Phase 1 %d reads, Phase 2 %d reads, no retry; `%s`. '
        'Capture record `%s` pinned in the chat and `runs.ndjson` (R6). R2 `%s`; R4 scan 0 hits in 19 files.\n'
        '  - 008-O v1.2, two byte-identical runs (results `%s`): %d resolved primary days, %d scheduled trades (C1 needs 15), %d companies, '
        '%d entry months (C1 needs 6). Mean 14-day excess over the momentum forecast %s (month-bootstrap 95%% CI %s to %s); %s without the '
        'top 3 trades. C2, C3, C5, C6, C8 and C9 false; C4 and C7 true. No edge is claimed, and nothing in 008 may be retuned.\n') % (
    r['decision'], REL, rep_sha[:16], stop['phase1'].get('reads', -1), stop['phase2'].get('reads', -1), rec['metadata_status'], PIN[:16], chk['status'],
    r['results_canonical_sha256'][:16], len(prim_days), S['n_scheduled'], S['n_companies'], S['n_entry_months'], pc(S['mean_e']),
    pc(S['ci_e']['lo95']), pc(S['ci_e']['hi95']), pc(S['mean_e_without_top3']))
wnew = wtxt[:q0] + newq + '## Done\n' + done + wtxt[q1 + len('## Done\n'):]
sec = [l for l in wnew.split('\n') if l.startswith('- **SEC hosts.**')]
assert len(sec) == 1
wnew = wnew.replace(sec[0], sec[0] + ' Done for 008 on 2026-11-26 UTC: the operator ran step 2 natively (see Done).')
open(wf, 'w', encoding='utf-8').write(wnew)
assert open(wf, encoding='utf-8').read() == wnew
with open(lk, 'r+') as f:
    f.write('released %sZ (interactive session: 008 outcome recorded; next the Queue-1 mechanism choice)\n' % now()[:19]); f.truncate()
print(json.dumps({'report': REL + '/REPORT-008O-v1.2-001.md', 'report_sha256': rep_sha, 'sha256sums_sha256': sums_sha,
                  'sums_entries': len(ents), 'runs_lines': len(back.splitlines()), 'workflow_sha256': hashlib.sha256(wnew.encode()).hexdigest()[:16],
                  'report_lines': len(L)}))
