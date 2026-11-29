#!/usr/bin/env python3
"""Independent offline reconstruction; never imports the frozen engine or fetches data."""
import csv
import datetime as dt
import hashlib
import json
import math
from pathlib import Path

import numpy as np


STUDY = Path(__file__).resolve().parent.parent
DATA = STUDY.parent
BUNDLE = STUDY / 'protocol-007a-v1.1'
RUN = STUDY / 'run-007a-v1.1-001'
OUT = Path(__file__).with_name('independent-raw-review.json')
DAY, HOUR = 86400, 3600
UTC = dt.timezone.utc
START, END = dt.date(2022, 5, 12), dt.date(2026, 11, 14)
FIRST, TRAIN_END = dt.date(2022, 5, 21), dt.date(2023, 5, 20)
EVAL, LAST, HALF = dt.date(2023, 5, 29), dt.date(2026, 11, 6), dt.date(2025, 2, 16)
days = [START + dt.timedelta(days=i) for i in range((END - START).days + 1)]
stamps = [int(dt.datetime.combine(d, dt.time(), UTC).timestamp()) for d in days]
index = {d: i for i, d in enumerate(days)}
first, train_end, ev0, last = (index[d] for d in (FIRST, TRAIN_END, EVAL, LAST))
counts, maxima, mismatches = {}, {}, []


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_text())


def rows(path):
    return list(csv.DictReader(path.open()))


def compare(kind, name, actual, expected):
    counts[kind] = counts.get(kind, 0) + 1
    if actual is None or expected is None or isinstance(actual, (bool, str)):
        ok = actual == expected
    else:
        delta = abs(float(actual) - float(expected)) / max(1.0, abs(float(expected)))
        maxima[kind] = max(maxima.get(kind, 0.0), delta)
        ok = math.isfinite(delta) and delta <= 1e-9
    if not ok:
        mismatches.append({'kind': kind, 'name': name, 'actual': actual, 'expected': expected})


def number(s):
    return None if s == '' else float(s)


def iso(t):
    return dt.datetime.fromtimestamp(t, UTC).strftime('%Y-%m-%dT%H:%M:%SZ')


def mean(x):
    return math.fsum(float(v) for v in x) / len(x)


cfg = load(BUNDLE / 'protocol-007a-v1.1-inputs.json')
result = load(RUN / 'results.json')
freeze = load(BUNDLE / 'protocol-007a-v1.1.frozen.json')
for name, h in freeze['files'].items():
    compare('frozen_pins', name, digest(BUNDLE / name), h)
for name, h in freeze['retained_unchanged'].items():
    compare('retained_pins', name, digest(STUDY / name), h)
for name, h in result['inputs_sha256'].items():
    compare('input_pins', name, digest(DATA / name), h)
for name, h in result['outputs_sha256'].items():
    compare('output_pins', name, digest(RUN / name), h)
compare('source_pins', 'engine', result['code_sha256'], digest(BUNDLE / 'p007a_v1_1.py'))
compare('source_pins', 'config', result['inputs_config_sha256'], digest(BUNDLE / 'protocol-007a-v1.1-inputs.json'))

provider = {}
for series in cfg['provider']['series']:
    raw = load(DATA / series['path'])
    values = {int(r['date']): float(r['totalCirculating']['peggedUSD']) for r in raw}
    assert len(values) == len(raw) and list(values) == sorted(values)
    provider[series['name']] = values
provider_receipts = [json.loads(s) for s in (DATA / cfg['provider']['receipts']['path']).read_text().splitlines()]
tail = dt.datetime.fromisoformat(provider_receipts[0]['send_utc'].replace('Z', '+00:00')).date() - dt.timedelta(days=2)
unsettled = int(dt.datetime.combine(tail, dt.time(), UTC).timestamp())
sol_rows = rows(DATA / cfg['sol']['path'])
sol = {int(r['hour_start_unix']): float(r['close']) for r in sol_rows}
assert len(sol) == len(sol_rows) == cfg['sol']['rows']
manifest = load(DATA / cfg['btc']['manifest_path'])
btc_run = DATA / cfg['btc']['run_dir']
receipts = [json.loads(s) for s in (btc_run / 'receipts.ndjson').read_text().splitlines()]
btc, boundary = {}, []
for n, request in enumerate(manifest['requests']):
    path = btc_run / 'raw' / f'{n:02d}.body'
    receipt = receipts[n]
    compare('btc_receipt_pins', f'{n}:body', digest(path), receipt['raw_response_sha256'])
    compare('btc_receipt_pins', f'{n}:url', receipt['url'], request['url'])
    body = load(path)
    seen, extras = set(), 0
    for row in body:
        t = int(row[0])
        assert t not in seen and len(row) == 6 and t % DAY == 0
        seen.add(t)
        if t < request['window_start_unix']:
            extras += 1
            continue
        assert t <= request['window_end_unix'] and t not in btc
        btc[t] = float(row[4])
    boundary.append({'body': n, 'rows': len(body), 'pre_start_excluded': extras})

q, entry, feature, bclose, valid_share, flat, jump = [], [], [], [], [], [], []
for t in stamps:
    s, a = provider['solana'].get(t), provider['global'].get(t)
    v = s / a if t < unsettled and s is not None and a is not None and a > 0 and s >= 0 else None
    q.append(v)
    valid_share.append(v is not None and 0 < v <= 1)
    flat.append(t < unsettled and any(t in p and t - DAY in p and p[t] == p[t - DAY] for p in provider.values()))
    entry.append(sol.get(t))
    feature.append(sol.get(t + 23 * HOUR))
    bclose.append(btc.get(t))
for i in range(len(days)):
    jump.append(i > 0 and valid_share[i] and valid_share[i - 1] and (q[i] > 1.5 * q[i - 1] or q[i - 1] > 1.5 * q[i]))

features, labels, delayed = {}, {}, {}
for i in range(first, last + 1):
    pv = all(valid_share[j] for j in range(i - 9, i - 1)) and not any(jump[i - 8:i - 1]) and not flat[i - 9] and not flat[i - 2]
    s = q[i - 2] / q[i - 9] - 1 if pv else None
    m = feature[i - 1] / feature[i - 8] - 1 if feature[i - 1] is not None and feature[i - 8] is not None else None
    b = bclose[i - 1] / bclose[i - 8] - 1 if bclose[i - 1] is not None and bclose[i - 8] is not None else None
    features[i] = (pv, s, m, b, pv and m is not None and b is not None)
    labels[i] = entry[i + 7] / entry[i] - 1 if entry[i] is not None and entry[i + 7] is not None else None
    delayed[i] = entry[i + 8] / entry[i + 1] - 1 if entry[i + 1] is not None and entry[i + 8] is not None else None

thresholds = []
train = [i for i in range(first, train_end + 1) if features[i][4]]
for k, name in enumerate(('tau_s', 'tau_sol_mom7', 'tau_btc_mom7'), 1):
    vals = sorted(features[i][k] for i in train)
    threshold = vals[math.ceil(.9 * len(vals)) - 1]
    thresholds.append(threshold)
    compare('training', name, threshold, result['training'][name])
compare('training', 'valid_days', len(train), result['training']['valid_days'])
signals, schedules = {}, {}
for k, name in enumerate(('primary', 'solmom', 'btcmom'), 1):
    signals[name] = {i for i in range(first, last + 1) if features[i][4] and features[i][k] >= thresholds[k - 1]}
    occupied_until, chosen = ev0, []
    for i in range(ev0, last + 1):
        if i in signals[name] and i >= occupied_until:
            chosen.append(i)
            occupied_until = i + 7
    schedules[name] = chosen

decisions = rows(RUN / 'decisions.csv')
compare('denominators', 'decision_rows', len(decisions), last - first + 1)
fits, fit_counts = {}, {}
for i in range(ev0, last + 1):
    history = [j for j in range(first, i - 7) if features[j][4] and labels[j] is not None]
    fit_counts[i] = len(history)
    assert all(stamps[j + 7] + HOUR < stamps[i] for j in history)
    if not features[i][4] or len(history) < 300:
        continue
    x = np.array([[1., features[j][2], features[j][3]] for j in history])
    y = np.array([labels[j] for j in history])
    beta, _, rank, _ = np.linalg.lstsq(x, y, rcond=None)
    assert rank == 3
    fits[i] = float(np.array([1., features[i][2], features[i][3]]) @ beta)

for i, row in zip(range(first, last + 1), decisions):
    compare('decision_keys', str(i), row['day'], days[i].isoformat())
    values = features[i]
    for key, value in zip(('provider_valid', 's', 'sol_mom7', 'btc_mom7', 'feature_valid'), values):
        compare('features', f'{row["day"]}:{key}', float(value) if isinstance(value, bool) else value, number(row[key]))
    for name in schedules:
        compare('signals', f'{row["day"]}:{name}', float(i in signals[name]), number(row['sig_' + name]))
        compare('schedules', f'{row["day"]}:{name}', float(i in schedules[name]), number(row['sched_' + name]))
    compare('labels', row['day'], labels[i], number(row['r7']))
    compare('delayed_labels', row['day'], delayed[i], number(row['r7_delay']))
    if i >= ev0:
        compare('ols_counts', row['day'], fit_counts[i], number(row['ols_rows']))
        compare('ols_yhat', row['day'], fits.get(i), number(row['yhat']))

trades = rows(RUN / 'trades.csv')
for name, scheduled in schedules.items():
    exported = [t for t in trades if t['strategy'] == name]
    compare('trade_denominators', name, len(exported), len(scheduled))
    for i, row in zip(scheduled, exported):
        for col, value in {'decision_day': days[i].isoformat(), 'entry_utc': iso(stamps[i] + HOUR), 'exit_utc': iso(stamps[i + 7] + HOUR),
                           'entry_price': entry[i], 'exit_price': entry[i + 7], 'r7': labels[i], 'yhat': fits[i], 'e': labels[i] - fits[i],
                           'delay_entry_utc': iso(stamps[i + 1] + HOUR), 'delay_exit_utc': iso(stamps[i + 8] + HOUR),
                           'delay_entry_price': entry[i + 1], 'delay_exit_price': entry[i + 8], 'r7_delay': delayed[i]}.items():
            compare('trade_fields', f'{name}:{row["decision_day"]}:{col}', value, row[col] if isinstance(value, str) else number(row[col]))

primary = schedules['primary']
raw_returns = [labels[i] for i in primary]
excess = [labels[i] - fits[i] for i in primary]
net = [(1. - .001) ** 2 * (1. + r) - 1. for r in raw_returns]
summary = {'n_scheduled': len(primary), 'n_entry_months': len({days[i].strftime('%Y-%m') for i in primary}),
           'mean_r': mean(raw_returns), 'mean_e': mean(excess), 'mean_net_S1': mean(net),
           'mean_e_half1': mean([e for i, e in zip(primary, excess) if days[i] < HALF]),
           'mean_e_half2': mean([e for i, e in zip(primary, excess) if days[i] >= HALF]),
           'mean_e_without_top3': mean(sorted(excess)[:-3]),
           'delay_mean_r': mean([delayed[i] for i in primary]),
           'delay_mean_net_S1': mean([(1. - .001) ** 2 * (1. + delayed[i]) - 1. for i in primary])}
for key, value in summary.items():
    compare('summary', key, value, result['stats'][key])
ev_valid = [i for i in range(ev0, last + 1) if features[i][4]]
compare('baseline', 'drift', mean([labels[i] for i in ev_valid if labels[i] is not None]), result['stats']['drift']['mean_r'])
for name in ('solmom', 'btcmom'):
    ref = result['stats']['baseline_' + name]
    compare('baseline', name + ':count', len(schedules[name]), ref['n_scheduled'])
    compare('baseline', name + ':mean', mean([labels[i] for i in schedules[name]]), ref['mean_r'])
    compare('baseline', name + ':mean_e', mean([labels[i] - fits[i] for i in schedules[name]]), ref['mean_e'])

months = sorted({days[i].strftime('%Y-%m') for i in range(ev0, last + 1)})
moindex = {m: n for n, m in enumerate(months)}
cluster = np.array([moindex[days[i].strftime('%Y-%m')] for i in primary])
state, draw = 7007, []
for _ in range(10000 * len(months)):
    state = (state + 0x6D2B79F5) & 0xffffffff
    t = ((state ^ (state >> 15)) * (state | 1)) & 0xffffffff
    t ^= (t + (((t ^ (t >> 7)) * (t | 61)) & 0xffffffff)) & 0xffffffff
    draw.append(int((((t ^ (t >> 14)) & 0xffffffff) / 4294967296.) * len(months)))
draw = np.array(draw).reshape(10000, len(months))
denom = np.bincount(cluster, minlength=len(months))[draw].sum(axis=1)
intervals = {}
for key, values in (('ci_r', raw_returns), ('ci_e', excess), ('ci_net_S1', net)):
    sums = np.bincount(cluster, weights=values, minlength=len(months))
    reps = np.sort(sums[draw].sum(axis=1)[denom > 0] / denom[denom > 0])
    bounds = {'lo95': float(reps[math.floor(.025 * (len(reps) - 1) + .5)]), 'hi95': float(reps[math.floor(.975 * (len(reps) - 1) + .5)])}
    intervals[key] = bounds
    for bound, value in bounds.items():
        compare('bootstrap', key + ':' + bound, value, result['stats'][key][bound])

report = {'scope': 'Independent offline implementation from saved raw input bytes. Does not import or execute the frozen engine. Outcomes are exposed, not untouched.',
          'all_pass': not mismatches, 'mismatch_count': len(mismatches), 'mismatches': mismatches,
          'comparison_counts': counts, 'max_relative_to_max_1_abs_reference_error': maxima, 'tolerance': 1e-9,
          'denominators': {'aligned_calendar_days': len(days), 'training_days': train_end - first + 1, 'training_valid': len(train),
                           'evaluation_calendar_days': last - ev0 + 1, 'evaluation_feature_valid': len(ev_valid), 'defined_ols': len(fits),
                           'primary_trades': len(primary), 'solmom_trades': len(schedules['solmom']), 'btcmom_trades': len(schedules['btcmom']),
                           'bootstrap_months': len(months), 'bootstrap_reps': 10000, 'bootstrap_zero_trade_draws': int((denom == 0).sum())},
          'reconstructed_summary': summary, 'reconstructed_intervals': intervals, 'btc_boundary': boundary,
          'raw_input_hashes': result['inputs_sha256'], 'source_sha256': digest(Path(__file__)), 'frozen_engine_sha256': digest(BUNDLE / 'p007a_v1_1.py'),
          'qualification': 'NOT SUPPORTED remains the frozen decision. Current-vintage provider history and assumed 2-day lag are not point-in-time evidence; close proxies and scenario costs do not establish execution. Negative result applies to this frozen rule, not every possible signal.'}
with OUT.open('x') as f:
    json.dump(report, f, indent=2, sort_keys=True, allow_nan=False)
    f.write('\n')
print(json.dumps({'all_pass': report['all_pass'], 'mismatches': len(mismatches), 'comparisons': sum(counts.values()), 'report': str(OUT), 'sha256': digest(OUT)}))
