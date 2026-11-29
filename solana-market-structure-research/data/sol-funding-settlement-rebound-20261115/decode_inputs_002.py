#!/usr/bin/env python3
"""Lead 2 (protocol 002): decode the compact input encodings saved in raw/ back to
verbatim / canonical CSVs and verify them against the digests recorded at export time.

Inputs  (raw/): binance-SOLUSDT-fundingRate-2021-11_2026-10.encoded.txt
                coinbase-SOL-USD-1h-opens-used.encoded.txt
                provenance-inputs.json
Outputs (raw/decoded/): SOLUSDT-fundingRate-YYYY-MM.csv (60 verbatim monthly files)
                        coinbase-SOL-USD-1h-opens-used.csv (hour_start_unix,open)
Standard library only. Usage: python3 decode_inputs_002.py [study_dir]
"""
import hashlib, json, os, sys

def js_num(x):
    """JavaScript Number->String for the finite magnitudes used here (1e-6 <= |x| < 1e21)."""
    if x == int(x):
        return str(int(x))
    return repr(x)

def decode_funding(path):
    with open(path, encoding='utf-8', newline='') as f:
        lines = f.read().split('\n')
    if lines and lines[-1] == '':
        lines.pop()
    months, cur, prev_ms, i = [], None, None, 0
    while i < len(lines):
        ln = lines[i]
        if ln.startswith('#file '):
            parts = ln.split(' ')
            meta = dict(p.split('=', 1) for p in parts[2:])
            cur = {'name': parts[1], 'meta': meta, 'rows': [lines[i + 1]]}
            months.append(cur)
            i += 2
            continue
        d, iv, rate = ln.split(',')
        ms = int(d) if prev_ms is None else prev_ms + int(d)
        prev_ms = ms
        cur['rows'].append(f'{ms},{iv},{rate}')
        i += 1
    out = []
    for m in months:
        nl = '\r\n' if m['meta'].get('crlf') == 'true' else '\n'
        tail = nl if m['meta'].get('trailing_newline') == 'true' else ''
        out.append((m['name'], m['meta'], nl.join(m['rows']) + tail))
    return out

def decode_opens(path):
    with open(path, encoding='utf-8') as f:
        lines = f.read().split('\n')
    assert lines[0].startswith('#unit 1e-3 USD'), lines[0]
    h = u = 0
    rows = []
    for ln in lines[1:]:
        if not ln:
            continue
        dh, du = ln.split(',')
        h += int(dh) * 3600
        u += int(du)
        rows.append((h, u))
    text = 'hour_start_unix,open\n' + ''.join(f'{hh},{js_num(uu / 1000)}\n' for hh, uu in rows)
    return rows, text

def main(study):
    raw = os.path.join(study, 'raw')
    prov = json.load(open(os.path.join(raw, 'provenance-inputs.json')))
    dec = os.path.join(raw, 'decoded')
    os.makedirs(dec, exist_ok=True)
    fund = decode_funding(os.path.join(raw, 'binance-SOLUSDT-fundingRate-2021-11_2026-10.encoded.txt'))
    for name, meta, text in fund:
        with open(os.path.join(dec, name), 'w', encoding='utf-8', newline='') as g:
            g.write(text)
    nul = hashlib.sha256('\x00'.join(t for _, _, t in fund).encode('utf-8')).hexdigest()
    nrec = sum(len(t.strip().split('\n')) - 1 for _, _, t in fund)
    ok_f = (nul == prov['funding']['digest_of_verbatim_csvs_joined_by_NUL'] and len(fund) == prov['funding']['months']
            and nrec == prov['funding']['records'] and all(m.get('published_checksum_match') == 'true' for _, m, _ in fund))
    rows, text = decode_opens(os.path.join(raw, 'coinbase-SOL-USD-1h-opens-used.encoded.txt'))
    with open(os.path.join(dec, 'coinbase-SOL-USD-1h-opens-used.csv'), 'w', encoding='utf-8', newline='') as g:
        g.write(text)
    sh = hashlib.sha256(text.encode('utf-8')).hexdigest()
    ok_o = sh == prov['coinbase_hourly']['canonical_opens_csv_sha256'] and len(rows) == prov['coinbase_hourly']['opens_saved_hours']
    print(f'funding: {len(fund)} monthly CSVs, {nrec} records, NUL-joined digest {nul[:16]}..., all published checksums matched at export: {ok_f}')
    print(f'opens: {len(rows)} hours, canonical CSV sha256 {sh[:16]}..., matches export: {ok_o}')
    if not (ok_f and ok_o):
        sys.exit('DECODE CHECK FAILED')
    print('DECODE CHECK PASSED')

if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.abspath(__file__)))
