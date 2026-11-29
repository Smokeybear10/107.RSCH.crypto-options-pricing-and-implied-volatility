#!/usr/bin/env python3
"""Write recorder-status.json from a recorder status snapshot plus the ingest manifests (stdlib only).

usage: python3 -I status_005.py <study_dir> <status_snapshot.json> [--note "..."] [--next "..."]
The snapshot is the JSON returned by the page call documented in recorder-status.json ("how_to_check").
"""
import datetime, json, os, sys


def iso(ms):
    return None if ms is None else datetime.datetime.fromtimestamp(ms / 1000, datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def main():
    study, snap_fn = sys.argv[1], sys.argv[2]
    note = sys.argv[sys.argv.index('--note') + 1] if '--note' in sys.argv else None
    nxt = sys.argv[sys.argv.index('--next') + 1] if '--next' in sys.argv else None
    snap = json.load(open(snap_fn))
    fn = os.path.join(study, 'recorder-status.json')
    prev = json.load(open(fn)) if os.path.exists(fn) else {'instances': {}, 'history': []}
    inst = {}
    for s in snap['instances']:
        man_fn = os.path.join(study, 'raw', s['instance_id'], 'segments.json')
        man = json.load(open(man_fn)) if os.path.exists(man_fn) else {}
        inst[s['instance_id']] = {
            'mode': s['mode'], 'started_utc': iso(s['started_ms']), 'scheduled_end_utc': iso(s['end_ms']),
            'observed_utc': iso(s['now_ms']), 'heartbeat_age_s': s.get('hb_age_s'),
            'running': not s['stopping'], 'stop_reason': s['stop_reason'], 'stopped_utc': iso(s.get('stop_ms')),
            'requests': s['counts'], 'ok': s['ok'], 'failed': s['fail'], 'http429': s['http429'], 'capped_streams': s['capped'],
            'min_gap_ms': s['min_gap_ms'], 'bytes_received': s['bytes_rx'], 'records': s['seq'],
            'state_valid_fraction_last_hour': s['state_valid_last_hour'], 'segments_in_browser': s['n_segs'],
            'segments_ingested_and_verified': len(man), 'ingested_records': sum(v['n'] for v in man.values()),
            'ingested_through_utc': iso(max((v['t_to'] for v in man.values()), default=None)),
            'errors_tail': s.get('errors_tail')}
    prev['instances'].update(inst)
    prev['updated_utc'] = iso(snap['instances'][0]['now_ms']) if snap['instances'] else None
    prev['protocol'] = 'protocol-005.md (sha256 2d79971d58e3611beb3e94c8ee349b9bbb0f920e2dff6e2bea8f5399da78f957)'
    prev['how_to_check'] = ('In the built-in browser tab (kalshi.com/robots.txt), window.__lstrec005_all holds instances; '
                            'await window.__lstrec005.call("status") returns live counters. Start is refused while a live instance '
                            'has a heartbeat under 180 s. Never start a second recorder without checking this file and the page.')
    prev['guards'] = {'24h_request_caps': {'rpc': 4800, 'jup': 3700, 'cb': 320, 'gt': 90, 'cfg': 6},
                      'bytes_received_cap': 150e6, 'segment_memory_cap': 50e6, 'mac_disk_min_free_gb': 5, 'study_folder_max_mb': 300,
                      'wall_time': 'pilot 20 min; 24h instance stops at start + 24h00m; no automatic restart'}
    if note or nxt:
        prev['history'].append({'utc': prev['updated_utc'], 'note': note, 'next': nxt})
    prev['next_action'] = nxt or prev.get('next_action')
    with open(fn, 'w') as f:
        json.dump(prev, f, indent=1, sort_keys=True)
        f.write('\n')
    print(json.dumps({k: (v['running'], v['stop_reason'], v['records'], v['segments_ingested_and_verified']) for k, v in prev['instances'].items()}))


if __name__ == '__main__':
    main()
