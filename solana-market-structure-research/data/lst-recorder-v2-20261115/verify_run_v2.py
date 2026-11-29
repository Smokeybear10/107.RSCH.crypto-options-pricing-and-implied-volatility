#!/usr/bin/env python3
"""Offline verifier for LST recorder v2 runs (standard library only). Reads only the run directory.

usage: python3 -I verify_run_v2.py <run_dir> [--out report.json] [--close-crashed]
Checks: exclusive files present; every journal line parses, is ASCII, ends with a newline, has seq = previous + 1 and
prev = sha256(previous line); torn tails are reported, never repaired; STOPPED.json file hashes, sizes, last seq and
chain head match; reads, bytes, spacing, lateness and per-unit outcomes are recomputed from the receipts and compared
with STOPPED.json; caps and guards; data-quality counts (expected vs observed), server-time offsets and slot rates.
Response bodies are not interpreted beyond what the recorder itself recorded (valid flag, slot).
--close-crashed: only for a run with no STOPPED.json; writes CLOSED_AFTER_CRASH.json (exclusive create) with the
findings so the study's duplicate-start guard can admit a new run. It never edits or truncates the journal.
"""
import hashlib, json, math, os, sys

GENESIS = 'GENESIS'


def load_journal(run_dir):
    files = sorted(f for f in os.listdir(run_dir) if f.startswith('journal-') and f.endswith('.ndjson'))
    recs, problems, prev, seq, torn = [], [], GENESIS, 0, None
    for fi, fn in enumerate(files):
        data = open(os.path.join(run_dir, fn), 'rb').read()
        lines = data.split(b'\n')
        tail = lines.pop()  # b'' when the file ends with a newline
        if tail:
            if fi == len(files) - 1: torn = {'file': fn, 'bytes': len(tail), 'offset': len(data) - len(tail)}
            else: problems.append('non-final file %s has an unterminated line' % fn)
        for ln in lines:
            try: line_ascii = ln.decode('ascii')
            except UnicodeDecodeError: problems.append('non-ASCII line at seq %d' % (seq + 1)); break
            try: r = json.loads(line_ascii)
            except Exception: problems.append('unparseable line after seq %d in %s' % (seq, fn)); break
            if r.get('seq') != seq + 1: problems.append('seq jump %s -> %s' % (seq, r.get('seq')))
            if r.get('prev') != prev: problems.append('chain break at seq %s' % r.get('seq'))
            prev = hashlib.sha256(ln).hexdigest(); seq = r.get('seq', seq + 1); recs.append(r)
    return files, recs, problems, prev, seq, torn


def unit_of(r):
    s, occ, lab = r['series'], r['occ'], r['label']
    if s == 'state': return ('state', occ)
    if s == 'clock': return ('clock', occ)
    if s == 'dex': return ('dex', occ, lab)
    if lab == 'cb_ticker': return ('cb', occ)
    _, L, d, sz = lab.split(':')
    return ('pair_%s_%sk' % (L, sz), occ)


def verify(run_dir, close_crashed=False):
    rep = {'run_dir': os.path.basename(os.path.normpath(run_dir)), 'checks': {}, 'problems': []}
    present = sorted(os.listdir(run_dir))
    rep['files_present'] = present
    files, recs, problems, head, last_seq, torn = load_journal(run_dir)
    rep['problems'] += problems
    rep['journal'] = {'files': files, 'records': len(recs), 'last_seq': last_seq, 'head_sha256': head, 'torn_tail': torn}
    start = next((r for r in recs if r.get('kind') == 'start'), None)
    stop = next((r for r in recs if r.get('kind') == 'stop'), None)
    stopped = json.load(open(os.path.join(run_dir, 'STOPPED.json'))) if 'STOPPED.json' in present else None
    cfg = (start or {}).get('config') or {}
    reqs = [r for r in recs if r.get('kind') == 'req']
    misses = [r for r in recs if r.get('kind') == 'miss']
    guards = [r for r in recs if r.get('kind') == 'guard']
    # ---- file and stop-marker consistency
    c = rep['checks']
    c['run_lock_present'] = 'RUN.lock' in present
    c['start_record_first'] = bool(recs) and recs[0].get('kind') == 'start'
    c['journal_integrity'] = not problems
    c['no_torn_tail'] = torn is None
    c['stopped_marker_present'] = stopped is not None
    if stopped:
        ok = True
        for f in stopped['files']:
            p = os.path.join(run_dir, f['file'])
            b = open(p, 'rb').read() if os.path.exists(p) else b''
            if len(b) != f['bytes'] or hashlib.sha256(b).hexdigest() != f['sha256']: ok = False; rep['problems'].append('file mismatch ' + f['file'])
        c['stopped_file_hashes_match'] = ok
        c['stopped_seq_and_head_match'] = stopped['journal_last_seq'] == last_seq and stopped['journal_head_sha256'] == head
        c['stop_record_present'] = stop is not None and stop.get('reason') == stopped['reason']
    # ---- recomputed counters
    rx = sum(r['bytes'] for r in reqs)
    sends = sorted((r['send_rel_ms'], r['stream']) for r in reqs)
    gaps_g = [b[0] - a[0] for a, b in zip(sends, sends[1:])]
    by_stream = {}
    for t, s in sends: by_stream.setdefault(s, []).append(t)
    gaps_s = {s: min((b - a for a, b in zip(v, v[1:])), default=None) for s, v in by_stream.items()}
    caps, spacing = cfg.get('caps', {}), cfg.get('spacing_ms', {})
    rep['run'] = {'reads': len(reqs), 'bytes_rx': rx, 'min_gap_global_ms': min(gaps_g) if gaps_g else None, 'min_gap_by_stream_ms': gaps_s,
                  'max_lateness_ms': max((r['lateness_ms'] for r in reqs), default=None), 'max_request_ms': max((r['dur_ms'] for r in reqs), default=None),
                  'status_counts': {}, 'stop_reason': (stopped or {}).get('reason') or (stop or {}).get('reason'),
                  'elapsed_s': (stop or {}).get('rel_ms', 0) / 1000 if stop else None, 'guards': [g.get('guard') for g in guards]}
    for r in reqs: rep['run']['status_counts'][str(r['status'])] = rep['run']['status_counts'].get(str(r['status']), 0) + 1
    if stopped:
        c['reads_match_stopped'] = stopped['reads'] == len(reqs)
        c['bytes_match_stopped'] = stopped['bytes_rx'] == rx
    if caps:
        c['reads_within_cap'] = len(reqs) <= caps['reads']
        c['bytes_within_cap'] = rx <= caps['bytes_rx']
    if spacing:
        c['global_spacing_ok'] = (not gaps_g) or min(gaps_g) >= spacing['global']
        c['stream_spacing_ok'] = all(v is None or v >= spacing[s] for s, v in gaps_s.items())
    if stop and cfg:
        c['wall_within_cap'] = stop['rel_ms'] / 1000 <= cfg['wall_cap_s'] + cfg.get('timeout_s', 0)
    # ---- per-unit outcomes from receipts (independent of the recorder's own accounting)
    expected = (start or {}).get('expected') or {}
    units = {}
    for s in cfg.get('series', []):
        for occ in range(s['count']):
            for idx, lab in enumerate(s['requests']):
                units.setdefault(unit_of({'series': s['name'], 'occ': occ, 'label': lab}), []).append((s['name'], occ, lab))
    outcome = {}
    for r in reqs: outcome[(r['series'], r['occ'], r['label'])] = 'ok' if r.get('valid') else 'invalid'
    for r in misses: outcome[(r['series'], r['occ'], r['label'])] = 'missed'
    metrics = {k: {'expected': v, 'valid': 0, 'invalid': 0, 'missed': 0, 'not_run': 0} for k, v in expected.items()}
    for key, members in units.items():
        outs = [outcome.get(m) for m in members]
        if all(o == 'ok' for o in outs): kind = 'valid'
        elif any(o == 'missed' for o in outs): kind = 'missed'
        elif any(o == 'invalid' for o in outs): kind = 'invalid'
        else: kind = 'not_run'
        if key[0] in metrics: metrics[key[0]][kind] += 1
    rep['data_quality'] = {'metrics': metrics, 'missed_tasks': [{k: r.get(k) for k in ('series', 'occ', 'label', 'reason', 'due_rel_ms', 'deadline_rel_ms', 'now_rel_ms')} for r in misses]}
    if stopped:
        c['metrics_match_stopped'] = all(stopped['metrics'].get(k, {}).get(x) == v[x] for k, v in metrics.items() for x in ('valid', 'missed', 'invalid', 'not_run'))
    offs = {}
    for r in reqs:
        if 'server_offset_ms' in r: offs.setdefault(r['url'].split('/')[2], []).append(r['server_offset_ms'])
    rep['data_quality']['server_offset_ms'] = {h: {'n': len(v), 'min': min(v), 'max': max(v), 'spread': max(v) - min(v)} for h, v in offs.items()}
    st = [r for r in reqs if r['label'] == 'state_gma' and r.get('valid') and isinstance(r.get('slot'), int)]
    rates = []
    for a, b in zip(st, st[1:]):
        dt = (b['send_rel_ms'] - a['send_rel_ms']) / 1000
        if dt > 0: rates.append(round((b['slot'] - a['slot']) / dt, 3))
    rep['data_quality']['slot_rate_per_s'] = {'n': len(rates), 'min': min(rates) if rates else None, 'max': max(rates) if rates else None}
    rep['data_quality']['slots'] = {'first': st[0]['slot'] if st else None, 'last': st[-1]['slot'] if st else None}
    all_valid = bool(metrics) and all(v['valid'] == v['expected'] for v in metrics.values())
    integrity = all(v for k, v in c.items())
    reason = rep['run']['stop_reason']
    if reason in ('FETCH_ERROR', 'HTTP_403', 'HTTP_407', 'HTTP_451'):
        verdict = 'DATA GATE (%s: native public route unavailable under existing no-cost access; no retry)' % reason
    elif integrity and reason == 'COMPLETED' and all_valid and not guards:
        verdict = 'DATA-QUALITY PASS (every expected sample observed valid; no guard; caps and spacing held; journal intact)'
    else:
        verdict = 'DATA-QUALITY FAIL (%s)' % ', '.join([k for k, v in c.items() if not v] + ([reason] if reason and reason != 'COMPLETED' else [])
                                                      + ([] if all_valid else ['expected samples missing or invalid']) + (['guards: ' + ','.join(rep['run']['guards'])] if guards else []))
    rep['verdict'] = verdict
    if close_crashed:
        if stopped: raise SystemExit('run has STOPPED.json; nothing to close')
        closure = {'closed_after_crash': True, 'journal_records': len(recs), 'last_seq': last_seq, 'head_sha256': head, 'torn_tail': torn, 'problems': rep['problems']}
        fd = os.open(os.path.join(run_dir, 'CLOSED_AFTER_CRASH.json'), os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        os.write(fd, json.dumps(closure, indent=1, sort_keys=True).encode() + b'\n'); os.fsync(fd); os.close(fd)
        rep['closed_after_crash'] = True
    return rep


def main():
    run_dir = sys.argv[1]
    out_fn = sys.argv[sys.argv.index('--out') + 1] if '--out' in sys.argv else None
    rep = verify(run_dir, close_crashed='--close-crashed' in sys.argv)
    txt = json.dumps(rep, indent=1, sort_keys=True)
    if out_fn: open(out_fn, 'w').write(txt + '\n')
    print(txt)


if __name__ == '__main__':
    main()
