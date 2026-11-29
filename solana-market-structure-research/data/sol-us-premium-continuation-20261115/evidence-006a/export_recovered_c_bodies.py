#!/usr/bin/env python3
"""Addendum 006a: write the 43 protocol-006 Coinbase SOL-USD response bodies, rebuilt from the pre-existing local
capture under rule R1 (see recover_c_from_local_capture.py), and keep a body only if its byte length and sha256 equal
the original receipt. No network. Prints counts only.

usage: python3 -B -I export_recovered_c_bodies.py <study dir> <shared capture dir> <out dir>
"""
import csv, hashlib, json, os, sys

GRID0, STEP, HOUR = 1706745600, 300 * 3600, 3600


def main():
    study, cap, out = sys.argv[1], sys.argv[2], sys.argv[3]
    os.makedirs(out, exist_ok=False)
    rec = {}
    for line in open(os.path.join(study, 'run', 'receipts-001.txt')):
        if line.startswith('#') or not line.strip(): continue
        i, status, nbytes, sha, lm = line.split(); rec[int(i)] = (int(nbytes), sha)
    man = json.load(open(os.path.join(study, 'protocol-006-manifest.json')))['requests']
    rows = {}
    with open(os.path.join(cap, 'coinbase-SOL-USD-1h-2021-12-01_2026-11-15.csv')) as f:
        for r in csv.DictReader(f): rows[int(r['hour_start_unix'])] = r
    listing = []
    for i, m in enumerate(man):
        if m['series'] != 'C': continue
        k = int(m['id'].split('-k')[1]); s = GRID0 + k * STEP; e = s + 299 * HOUR
        ts = sorted((t for t in rows if s <= t <= e), reverse=True)
        b = ('[' + ','.join('[' + ','.join([str(t), rows[t]['low'], rows[t]['high'], rows[t]['open'], rows[t]['close'], rows[t]['volume']]) + ']' for t in ts) + ']').encode('utf-8')
        ok = (len(b), hashlib.sha256(b).hexdigest()) == rec[i]
        if ok: open(os.path.join(out, m['id'] + '.json'), 'wb').write(b)
        listing.append({'i': i, 'id': m['id'], 'url': m['url'], 'bytes': len(b), 'sha256': hashlib.sha256(b).hexdigest(), 'equals_original_receipt': ok, 'written': ok})
    meta = {'what': 'Coinbase SOL-USD protocol-006 response bodies rebuilt from the pre-existing local capture (rule R1); each written only if byte length and sha256 equal the original receipt',
            'provenance': 'byte-identical to the original 2026-11-15T22:35-22:37Z browser responses by sha256; source file shared-coinbase-SOL-USD-1h/coinbase-SOL-USD-1h-2021-12-01_2026-11-15.csv',
            'bodies': listing, 'written': sum(1 for x in listing if x['written']), 'of': len(listing)}
    open(os.path.join(out, 'bodies-manifest.json'), 'w').write(json.dumps(meta, indent=1) + '\n')
    print(json.dumps({'written': meta['written'], 'of': meta['of'], 'bytes': sum(x['bytes'] for x in listing if x['written'])}))


if __name__ == '__main__':
    main()
