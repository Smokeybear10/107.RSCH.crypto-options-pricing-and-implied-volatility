#!/usr/bin/env python3
"""Availability audit for protocol 005 (amendment 005a). Timestamps only.

Reads send/receive times, cycle indices, state receipt times, GeckoTerminal poll receipts, trade ids and
block timestamps. It never reads quote amounts, so it computes no discount, move or target.
usage: python3 -I availability_audit_005a.py <study_dir> <instance> [<instance> ...]
"""
import datetime, gzip, glob, json, math, os, sys

H = 3600000
L_MS = 5 * 60000          # amendment 005a indexing margin for a poll's coverage end


def load(study, inst):
    recs = []
    for fn in sorted(glob.glob(os.path.join(study, 'raw', inst, 'seg-*.ndjson.gz'))):
        recs += [json.loads(l) for l in gzip.open(fn, 'rt') if l.strip()]
    recs.sort(key=lambda r: r['seq'])
    cfg = json.loads(next(r for r in recs if r['label'] == 'config')['text'])['cfg']
    return recs, cfg


def iso_ms(s):
    return int(datetime.datetime.fromisoformat(s.replace('Z', '+00:00')).timestamp() * 1000)


def q(xs, p):
    xs = sorted(xs)
    if not xs: return None
    k = (len(xs) - 1) * p; f = math.floor(k); c = math.ceil(k)
    return xs[f] + (xs[c] - xs[f]) * (k - f)


def summ(xs, scale=1000.0):
    return None if not xs else {'n': len(xs), 'min': round(min(xs) / scale, 3), 'median': round(q(xs, 0.5) / scale, 3), 'max': round(max(xs) / scale, 3)}


def audit(study, inst):
    recs, cfg = load(study, inst)
    U = [u['sym'] for u in cfg['universe']]
    off, per = cfg['quote_offset_ms'], cfg['quote_period_ms']
    # state receipts (HTTP 200 only; the full validity check is not needed for timing)
    st = sorted(r['recv_ms'] for r in recs if r['label'] == 'state_gma' and r['status'] == 200 and not r['err'])
    # quote receipts per (cycle, lst, size)
    qr = {}
    for r in recs:
        if r['stream'] == 'jup' and r['status'] == 200 and not r['err']:
            m = r['meta']; qr.setdefault((m['cyc'], m['lst'], m['sz']), {})[m['dir']] = r['recv_ms']
    tau = {k: max(v.values()) for k, v in qr.items() if len(v) == 2}
    cycles = sorted({k[0] for k in tau})
    out = {'instance': inst, 'quote_cycles': len(cycles)}
    out['prediction_time_minus_nominal_s'] = {
        sz: {lst: summ([tau[(c, lst, sz)] - (c * per + off) for c in cycles if (c, lst, sz) in tau]) for lst in U} for sz in (1, 10)}
    # original nearest_state(+-90 s) around the nominal time vs last-known-as-of the prediction time
    import bisect
    def nearest(t):
        i = bisect.bisect_left(st, t); best = None
        for k in (i - 1, i):
            if 0 <= k < len(st) and abs(st[k] - t) <= 90000 and (best is None or abs(st[k] - t) < abs(st[best] - t)): best = k
        return best
    fut_tau = fut_nom = tot = 0; asof_ok = 0
    for (c, lst, sz), t in tau.items():
        if sz != 1: continue
        tot += 1; tc = c * per + off; i = nearest(tc)
        if i is not None and st[i] > tc: fut_nom += 1
        if i is not None and st[i] > t: fut_tau += 1
        j = bisect.bisect_right(st, t) - 1
        if j >= 0 and t - st[j] <= 120000: asof_ok += 1
    out['original_state_pick'] = {'observations': tot, 'picked_receipt_after_nominal_time': fut_nom, 'picked_receipt_after_prediction_time': fut_tau,
                                  'last_known_as_of_prediction_within_120s': asof_ok}
    # DEX polls: first-seen receipt per trade, coverage as of each poll
    polls = {}
    first_seen = {}
    for r in recs:
        if r['stream'] != 'gt' or r['status'] != 200 or r['err']: continue
        try: data = json.loads(r['text'])['data']
        except Exception: continue
        ts = [iso_ms(x['attributes']['block_timestamp']) for x in data]
        pid = r['meta']['pool']
        lo = (min(ts) if len(ts) >= 300 else r['recv_ms'] - 24 * H)
        polls.setdefault(pid, []).append({'recv': r['recv_ms'], 'n': len(ts), 'lo': lo, 'max_ts': max(ts) if ts else None})
        for x, t in zip(data, ts):
            if x['id'] not in first_seen: first_seen[x['id']] = (pid, t, r['recv_ms'])
    out['dex_polls'] = {pid: [{'recv_utc': datetime.datetime.fromtimestamp(p['recv'] / 1000, datetime.timezone.utc).strftime('%H:%M:%S'), 'trades': p['n'],
                               'span_h': round((p['recv'] - p['lo']) / H, 2), 'newest_trade_age_min': round((p['recv'] - p['max_ts']) / 60000, 1) if p['max_ts'] else None}
                              for p in ps] for pid, ps in polls.items()}
    later = [rv - t for (pid, t, rv) in first_seen.values() if rv != min(p['recv'] for p in polls[pid])]
    out['first_seen_lag_min_after_first_poll'] = summ(later, 60000)
    pools_of = {}
    for p in cfg['dex_pools']: pools_of.setdefault(p['lst'], []).append(p['id'])
    # exact trailing 60-min DEX window (t-60, t] as of the prediction time, using only polls received <= t
    exact_ok = exact_tot = 0; lag_ages = []; lag_ok = 0
    for (c, lst, sz), t in tau.items():
        if sz != 1: continue
        exact_tot += 1
        ok = True; ends = []
        for pid in pools_of.get(lst, []):
            seen = [p for p in polls.get(pid, []) if p['recv'] <= t]
            if not seen: ok = False; ends.append(None); continue
            last = seen[-1]
            cov_end = last['max_ts'] if last['max_ts'] is not None else last['recv']
            if not (min(p['lo'] for p in seen) <= t - H and cov_end >= t): ok = False
            e = last['recv'] - L_MS
            ends.append(e if last['lo'] <= e - H else None)
        exact_ok += ok
        if ends and all(e is not None for e in ends):
            lag_ok += 1; lag_ages.append(t - min(ends))
    out['exact_d60_available_as_of_prediction'] = {'observations': exact_tot, 'available': exact_ok}
    out['lagged_dex_window_available'] = {'observations': exact_tot, 'available': lag_ok, 'age_min': summ(lag_ages, 60000)}
    # what the frozen code would do: coverage from ALL polls, regardless of receipt
    allcov = {pid: [(p['lo'], p['max_ts'] or p['recv']) for p in ps] for pid, ps in polls.items()}
    frozen_cov = frozen_leak = 0
    for (c, lst, sz), t in tau.items():
        if sz != 1: continue
        tc = c * per + off
        if all(any(a <= tc - H and tc <= b for a, b in allcov.get(pid, [])) for pid in pools_of.get(lst, [])):
            frozen_cov += 1
            used = [v for v in first_seen.values() if v[0] in pools_of[lst] and tc - H < v[1] <= tc]
            if any(rv > t for (_, _, rv) in used): frozen_leak += 1
    out['frozen_code_d60'] = {'computed': frozen_cov, 'using_a_trade_first_seen_after_prediction': frozen_leak}
    # label availability: original rule admits label s = t-12 at cycle t; strict rule needs label receipt < prediction time
    adm = strict = 0
    for (c, lst, sz), t in tau.items():
        if sz != 1: continue
        for j in U:
            lab = tau.get((c, j, 1))          # label of (c-12, j) is known when (c, j) quotes arrive
            if lab is None or (c - 12, j, 1) not in tau: continue
            adm += 1; strict += lab < t
    out['labels_from_s_eq_t_minus_12'] = {'admitted_by_frozen_rule': adm, 'received_strictly_before_prediction': strict}
    return out


def main():
    study = sys.argv[1]
    res = [audit(study, i) for i in sys.argv[2:]]
    print(json.dumps(res, indent=1))


if __name__ == '__main__':
    main()
