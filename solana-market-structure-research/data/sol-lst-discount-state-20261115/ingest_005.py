#!/usr/bin/env python3
"""Protocol 005: verify and unpack recorder exports (stdlib only).

usage: python3 -I ingest_005.py <study_dir> <export_file> [<export_file> ...]
An export file is either a saved tool-result JSON array or a plain text file holding the exported string.
Writes <study_dir>/raw/<instance>/seg-<k>.ndjson.gz and segments.json; refuses sha mismatches and
overlap between distinct non-pilot instances.
"""
import gzip, hashlib, json, math, os, struct, sys


def dec14(s):
    acc = bits = 0
    out = bytearray()
    for ch in s:
        v = ord(ch) - 0x4E00
        if not 0 <= v < 16384:
            raise ValueError('bad symbol')
        acc = (acc << 14) | v
        bits += 14
        while bits >= 8:
            bits -= 8
            out.append((acc >> bits) & 0xFF)
        acc &= (1 << bits) - 1
    return bytes(out)


def load_value(path):
    raw = open(path, encoding='utf-8').read()
    if raw.startswith('LST5'):
        return raw
    arr = json.loads(raw)
    t = arr[0]['text']
    i, j = t.find('"'), t.rfind('"')
    return json.loads(t[i:j + 1])


def unpack(value):
    head, body = value.split('\n', 1)
    parts = head.split(' ')
    if parts[0] == 'LST5PROBE':
        nbytes, blob_sha, body_sha = int(parts[1]), parts[2], parts[3]
        inst, ks = 'probe', None
    elif parts[0] == 'LST5':
        inst, ks, nbytes, blob_sha, body_sha = parts[1], parts[2], int(parts[3]), parts[4], parts[5]
    else:
        raise ValueError('not an LST5 export: ' + head[:40])
    n_sym = math.ceil(nbytes * 8 / 14)
    text = body[:n_sym]
    if hashlib.sha256(text.encode('utf-8')).hexdigest() != body_sha:
        raise ValueError('body sha mismatch')
    blob = dec14(text)[:nbytes]
    if hashlib.sha256(blob).hexdigest() != blob_sha:
        raise ValueError('blob sha mismatch')
    return inst, ks, blob, blob_sha


def collect(paths):
    """Yield complete export values; LST5C parts are reassembled by export id."""
    parts = {}
    for path in paths:
        v = load_value(path)
        if v.startswith('LST5C '):
            head, body = v.split('\n', 1)
            h = head.split(' ')
            eid, i, n, plen = h[1], int(h[2]), int(h[3]), int(h[4])
            parts.setdefault(eid, {'n': n, 'hdr': h[5:], 'p': {}})['p'][i] = body[:plen]
        else:
            yield v
    for eid, e in parts.items():
        if len(e['p']) != e['n']:
            raise ValueError('export %s incomplete: %d of %d parts' % (eid, len(e['p']), e['n']))
        yield 'LST5 ' + ' '.join(e['hdr']) + '\n' + ''.join(e['p'][i] for i in range(e['n']))


def main():
    study = sys.argv[1]
    for value in collect(sys.argv[2:]):
        inst, ks, blob, blob_sha = unpack(value)
        if inst == 'probe':
            d = os.path.join(study, 'raw', 'probe')
            os.makedirs(d, exist_ok=True)
            fn = os.path.join(d, 'probe-raw.json.gz')
            open(fn, 'wb').write(blob)
            rows = json.loads(gzip.decompress(blob))
            print('probe', len(rows), 'rows', len(blob), 'bytes sha', blob_sha[:16])
            continue
        mlen = struct.unpack('<I', blob[:4])[0]
        meta = json.loads(blob[4:4 + mlen].decode('utf-8'))
        gz = blob[4 + mlen:]
        d = os.path.join(study, 'raw', inst)
        os.makedirs(d, exist_ok=True)
        man_fn = os.path.join(d, 'segments.json')
        man = json.load(open(man_fn)) if os.path.exists(man_fn) else {}
        off = 0
        for s in meta:
            data = gz[off:off + s['gz_bytes']]
            off += s['gz_bytes']
            if hashlib.sha256(data).hexdigest() != s['sha256']:
                raise ValueError('segment %s gz sha mismatch' % s['k'])
            rawb = gzip.decompress(data)
            if len(rawb) != s['raw_bytes'] or hashlib.sha256(rawb).hexdigest() != s['raw_sha256']:
                raise ValueError('segment %s raw mismatch' % s['k'])
            key = str(s['k'])
            if key in man and man[key]['sha256'] != s['sha256']:
                raise ValueError('segment %s already ingested with different content' % key)
            open(os.path.join(d, 'seg-%04d.ndjson.gz' % s['k']), 'wb').write(data)
            man[key] = s
        if off != len(gz):
            raise ValueError('trailing bytes in export')
        # overlap guard between distinct non-pilot instances
        if not inst.startswith('pilot-'):
            lo = min(v['t_from'] for v in man.values()); hi = max(v['t_to'] for v in man.values())
            for other in os.listdir(os.path.join(study, 'raw')):
                if other in (inst, 'probe') or other.startswith('pilot-'):
                    continue
                ofn = os.path.join(study, 'raw', other, 'segments.json')
                if not os.path.exists(ofn):
                    continue
                om = json.load(open(ofn))
                olo = min(v['t_from'] for v in om.values()); ohi = max(v['t_to'] for v in om.values())
                if lo < ohi and olo < hi:
                    raise ValueError('instance %s overlaps %s' % (inst, other))
        with open(man_fn, 'w') as f:
            json.dump(dict(sorted(man.items(), key=lambda kv: int(kv[0]))), f, indent=1)
            f.write('\n')
        print(inst, 'segments', [s['k'] for s in meta], 'records', sum(s['n'] for s in meta),
              'gz bytes', len(gz), 'blob sha', blob_sha[:16], 'total segments', len(man))


if __name__ == '__main__':
    main()
