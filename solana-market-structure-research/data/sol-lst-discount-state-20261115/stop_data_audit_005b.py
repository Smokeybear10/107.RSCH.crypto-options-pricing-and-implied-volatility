#!/usr/bin/env python3
"""Timestamp/metadata-only coverage audit of the 005b data gate (stdlib only). Reads no response bodies, prices, sizes,
targets or forecasts: every record is reduced to seq, stream, label, send/recv times, HTTP status and the schedule fields
of meta (cyc, lst, dir, sz, kind) before anything else happens; 'text', 'url', 'body' and meta.amount are discarded unread.

usage: python3 -I stop_data_audit_005b.py <study_dir> <instance_id> [--now-ms N] [--terminal] [--out file.json]
Without --now-ms the bound is computed generously from the end of the exported prefix: every scheduled cycle or state slot
after the last exported record counts as if it will be perfect. With --terminal (recording stopped at --now-ms) nothing after
the stop can be collected: final counts are the observed ones over the full, unshrunk post-T_b denominators.
"""
import datetime, gzip, hashlib, json, os, sys

T_B_MS = 1794721088000            # 2026-11-15T05:38:08Z, from protocol-005b.frozen
END_MS = 1794806309558            # rec24 configured end_ms (start + 24 h), unchanged
Q_PERIOD, Q_OFFSET = 300000, 10000
S_PERIOD, S_OFFSET = 60000, 2000
REQ_Q_FRAC, REQ_S_FRAC, MAX_GAP_MIN = 0.90, 0.95, 30
LSTS = ['JitoSOL', 'JupSOL', 'bbSOL']


def iso(ms): return datetime.datetime.fromtimestamp(ms / 1000, datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def slots(period, offset, lo_excl, hi_excl):
    """Scheduled due times t = k*period + offset with lo_excl < t < hi_excl, as integers k."""
    k0 = (lo_excl - offset) // period + 1
    k1 = (hi_excl - 1 - offset) // period
    return list(range(k0, k1 + 1))


def load_meta(study, inst):
    d = os.path.join(study, 'raw', inst)
    man = json.load(open(os.path.join(d, 'segments.json')))
    ks = sorted(int(k) for k in man)
    recs, seqs = [], []
    for k in ks:
        s = man[str(k)]
        gz = open(os.path.join(d, 'seg-%04d.ndjson.gz' % k), 'rb').read()
        if hashlib.sha256(gz).hexdigest() != s['sha256']: raise SystemExit('segment %d gz sha mismatch' % k)
        raw = gzip.decompress(gz)
        if len(raw) != s['raw_bytes'] or hashlib.sha256(raw).hexdigest() != s['raw_sha256']: raise SystemExit('segment %d raw mismatch' % k)
        for line in raw.split(b'\n'):
            if not line: continue
            r = json.loads(line)
            for f in ('text', 'url', 'body'): r.pop(f, None)
            m = r.get('meta') or {}
            recs.append({'seq': r['seq'], 'stream': r.get('stream'), 'label': r.get('label'), 'send_ms': r.get('send_ms'), 'recv_ms': r.get('recv_ms'),
                         'status': r.get('status'), 'err': bool(r.get('err')),
                         'cyc': m.get('cyc'), 'lst': m.get('lst'), 'dir': m.get('dir'), 'sz': m.get('sz'), 'kind': m.get('kind')})
            seqs.append(r['seq'])
    contiguous = seqs == list(range(seqs[0], seqs[0] + len(seqs))) if seqs else False
    return man, ks, recs, contiguous


def runs(missing_sorted):
    out, cur = [], []
    for k in missing_sorted:
        if cur and k == cur[-1] + 1: cur.append(k)
        else:
            if cur: out.append(cur)
            cur = [k]
    if cur: out.append(cur)
    return out


def main():
    study, inst = sys.argv[1], sys.argv[2]
    now_ms = int(sys.argv[sys.argv.index('--now-ms') + 1]) if '--now-ms' in sys.argv else None
    out_fn = sys.argv[sys.argv.index('--out') + 1] if '--out' in sys.argv else None
    man, ks, recs, contiguous = load_meta(study, inst)
    prefix_end = max(r['recv_ms'] for r in recs)
    horizon = now_ms if now_ms is not None else prefix_end
    q_all = slots(Q_PERIOD, Q_OFFSET, T_B_MS, END_MS)
    s_all = slots(S_PERIOD, S_OFFSET, T_B_MS, END_MS)
    q_req, s_req = -(-int(REQ_Q_FRAC * 1000) * len(q_all) // 1000), -(-int(REQ_S_FRAC * 1000) * len(s_all) // 1000)
    terminal = '--terminal' in sys.argv
    q_remaining = [] if terminal else [k for k in q_all if k * Q_PERIOD + Q_OFFSET > horizon]
    s_remaining = [] if terminal else [k for k in s_all if k * S_PERIOD + S_OFFSET > horizon]
    q_closed = [k for k in q_all if k * Q_PERIOD + Q_OFFSET <= horizon]
    s_closed = [k for k in s_all if k * S_PERIOD + S_OFFSET <= horizon]
    res = {'instance': inst, 'segments_read': len(ks), 'records_metadata_only': len(recs), 'seq_contiguous': contiguous,
           'seq_range': [recs[0]['seq'], recs[-1]['seq']] if recs else None, 'prefix_last_recv_utc': iso(prefix_end),
           'horizon_utc': iso(horizon), 'horizon_basis': ('terminal stop time; nothing after it can be collected' if terminal else 'given now') if now_ms is not None else 'end of exported prefix (generous)',
           'terminal': terminal,
           'T_b_utc': iso(T_B_MS), 'end_utc': iso(END_MS),
           'quote': {'denominator_cycles_after_T_b': len(q_all), 'required_pairs': q_req, 'closed_cycles_at_horizon': len(q_closed), 'remaining_cycles_after_horizon': len(q_remaining), 'per_lst': {}},
           'state': {'denominator_slots_after_T_b': len(s_all), 'required_valid': s_req, 'closed_slots_at_horizon': len(s_closed), 'remaining_slots_after_horizon': len(s_remaining)},
           'reads': 'metadata only (seq, stream, label, times, HTTP status, meta.cyc/lst/dir/sz/kind); no body, url, amount, price, target or forecast was read'}
    jup = [r for r in recs if r['stream'] == 'jup' and r['sz'] == 1 and r['cyc'] is not None]
    for L in LSTS:
        legs = {}
        for r in jup:
            if r['lst'] != L: continue
            legs.setdefault(r['cyc'], {}).setdefault(r['dir'], []).append(r['status'])
        closed_set = set(q_closed)
        observed = sorted(k for k, v in legs.items() if 'buy' in v and 'sell' in v and k in closed_set)
        ok200 = sorted(k for k in observed if 200 in legs[k]['buy'] and 200 in legs[k]['sell'])
        missing = sorted(set(q_closed) - set(observed))
        rr = runs(missing)
        longest = max(rr, key=len) if rr else []
        gaps_over = [[iso(x[0] * Q_PERIOD + Q_OFFSET), iso(x[-1] * Q_PERIOD + Q_OFFSET), len(x)] for x in rr if len(x) >= 6]
        res['quote']['per_lst'][L] = {
            'closed_cycles_with_both_1k_legs_any_status': len(observed), 'closed_cycles_with_both_1k_legs_http200': len(ok200),
            'missing_closed_cycles': len(missing), 'longest_missing_run_cycles': len(longest),
            'longest_missing_run_utc': [iso(longest[0] * Q_PERIOD + Q_OFFSET), iso(longest[-1] * Q_PERIOD + Q_OFFSET)] if longest else None,
            'missing_runs_of_6_or_more_cycles (gap over 30 min)': gaps_over,
            'generous_max_final_pairs': len(observed) + len(q_remaining), 'max_final_fraction': round((len(observed) + len(q_remaining)) / len(q_all), 4),
            'can_still_reach_required': len(observed) + len(q_remaining) >= q_req, 'gap_rule_already_violated': bool(gaps_over)}
    st = [r for r in recs if r['stream'] == 'rpc' and r['label'] == 'state_gma']
    st_slots = {}
    for r in st:
        k = (r['send_ms'] - S_OFFSET) // S_PERIOD
        st_slots.setdefault(k, []).append(r['status'])
    s_obs = sorted(k for k in st_slots if k in set(s_closed))
    s_200 = [k for k in s_obs if 200 in st_slots[k]]
    srr = runs(sorted(set(s_closed) - set(s_obs)))
    res['state'].update({'closed_slots_with_state_record_any_status': len(s_obs), 'closed_slots_with_http200_state_record': len(s_200),
                         'missing_closed_slots': len(s_closed) - len(s_obs), 'longest_missing_run_min': max((len(x) for x in srr), default=0),
                         'generous_max_final_valid': len(s_obs) + len(s_remaining), 'max_final_fraction': round((len(s_obs) + len(s_remaining)) / len(s_all), 4),
                         'can_still_reach_required': len(s_obs) + len(s_remaining) >= s_req})
    complete_possible = [L for L, v in res['quote']['per_lst'].items() if v['can_still_reach_required'] and not v['gap_rule_already_violated'] and res['state']['can_still_reach_required']]
    res['lsts_that_could_still_be_complete'] = complete_possible
    res['decision'] = ('IRRECOVERABLE STOP-DATA: fewer than 2 LSTs can still be complete under the frozen 005b rule (generous bound; recording/data-completeness failure, not an economic result)'
                       if len(complete_possible) < 2 else 'NOT YET IRRECOVERABLE under this bound')
    res['loop_evidence'] = 'recorder_005_worker.js: quotesLoop due = nextAligned(now); stateLoop sleepUntil(nextAligned(now)); missed past cycles are skipped, never backfilled'
    txt = json.dumps(res, indent=1)
    if out_fn: open(out_fn, 'w').write(txt + '\n')
    print(txt)


if __name__ == '__main__':
    main()
