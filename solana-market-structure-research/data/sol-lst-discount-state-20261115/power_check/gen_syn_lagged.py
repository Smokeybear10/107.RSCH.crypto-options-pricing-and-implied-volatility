# Synthetic 24h dataset built from real pilot record templates (test only; never part of the study data).
import base64, gzip, json, math, os, random, struct, sys, copy
src, out_study, inst, effect = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4])
recs = [json.loads(l) for l in gzip.open(src, 'rt')]
cfgrec = next(r for r in recs if r['label'] == 'config'); conf = json.loads(cfgrec['text'])
g0 = next(r for r in recs if r['label'] == 'state_gma'); e0 = next(r for r in recs if r['label'] == 'state_epoch')
q0 = next(r for r in recs if r['stream'] == 'jup'); gt0 = next(r for r in recs if r['stream'] == 'gt')
random.seed(7)
cfg = conf['cfg']; sizes = conf['sizes']; U = cfg['universe']; n = len(U)
start = 1795000000000 - (1795000000000 % 300000) + 300000 + 20000
cfg = copy.deepcopy(cfg); cfg['instance_id'] = inst; cfg['mode'] = 'synthetic'; cfg['start_ms'] = start; cfg['end_ms'] = start + 24 * 3600000
gj = json.loads(g0['text']); ej = json.loads(e0['text'])
pools = [bytearray(base64.b64decode(gj['result']['value'][i]['data'][0])) for i in range(n)]
mints = [bytearray(base64.b64decode(gj['result']['value'][n + i]['data'][0])) for i in range(n)]
sup = [struct.unpack('<Q', pools[i][266:274])[0] for i in range(n)]
lam = [struct.unpack('<Q', pools[i][258:266])[0] for i in range(n)]
R = [lam[i] / sup[i] for i in range(n)]
seq = [0]; out = []
def add(stream, label, send, recv, text, meta=None, url=None, body=None, status=200):
    seq[0] += 1; out.append({'seq': seq[0], 'inst': inst, 'stream': stream, 'label': label, 'url': url, 'body': body, 'send_ms': send, 'recv_ms': recv,
                             'perf_send_ms': send, 'perf_ms': recv, 'status': status, 'err': None, 'bytes': len(text), 'meta': meta, 'text': text})
c = {'cfg': cfg, 'sizes': sizes, 'ua': 'synthetic', 'timeOrigin': start}
add('cfg', 'config', start, start, json.dumps(c))
slot0 = gj['result']['context']['slot']; si0 = ej['result']['slotIndex']
res = [random.uniform(0, 300) for _ in range(n)]
flows = {}  # minute -> per-lst SOL flow
supply_hist = []
mstar = [0.0] * n; sp_hist = {i: [] for i in range(n)}
T = start; minute = 0; trades = []
while T < cfg['end_ms']:
    tm = (T - 2000) // 60000 * 60000 + 60000 + 2000
    if tm >= cfg['end_ms']: break
    minute += 1
    for i in range(n):
        burst = random.random() < 0.02
        f = random.gauss(0, 20) - (random.uniform(200, 2000) if burst else 0)
        sup[i] += int(f * 1e9 / R[i]); lam[i] = int(sup[i] * R[i]); flows.setdefault(tm, [0] * n)[i] = f
        res[i] = max(0.0, res[i] + random.gauss(0, 15))
        if burst:
            for _ in range(3): trades.append((tm - random.randint(0, 50000), i, random.uniform(100, 800)))
    v = copy.deepcopy(gj)
    v['result']['context']['slot'] = slot0 + minute * 150
    for i in range(n):
        struct.pack_into('<Q', pools[i], 258, lam[i]); struct.pack_into('<Q', pools[i], 266, sup[i]); struct.pack_into('<Q', mints[i], 36, sup[i])
        v['result']['value'][i]['data'][0] = base64.b64encode(bytes(pools[i])).decode()
        v['result']['value'][n + i]['data'][0] = base64.b64encode(bytes(mints[i])).decode()
        v['result']['value'][2 * n + i]['lamports'] = int(res[i] * 1e9)
    add('rpc', 'state_gma', tm, tm + 150, json.dumps(v), {'kind': 'state'})
    e = copy.deepcopy(ej); e['result']['slotIndex'] = si0 + minute * 150; e['result']['absoluteSlot'] = slot0 + minute * 150
    add('rpc', 'state_epoch', tm + 200, tm + 300, json.dumps(e), {'kind': 'epoch'})
    supply_hist.append((tm, list(sup), list(res)))
    if (tm - 2000) % 600000 == 420000:
        add('rpc', 'clock_blocktime', tm + 30000, tm + 30100, json.dumps({'jsonrpc': '2.0', 'result': (tm + 150) // 1000, 'id': 1}), {'kind': 'clock', 'slot': slot0 + minute * 150})
    if (tm - 2000) % 300000 == 0:
        tq = tm + 8000; cyc = (tq - 10000) // 300000
        for i, u in enumerate(U):
            # trailing-60-min selling and reserve state
            past = [x for x in supply_hist if tq - 3600000 - 90000 <= x[0] <= tq]
            F = (past[-1][1][i] - past[0][1][i]) * R[i] / 1e9 if len(past) > 1 else 0
            SP = max(-F, 0); rs = SP / (res[i] + sizes['S10'] / 1e9)
            sp_hist[i].append(min(rs, 5)); lag = sp_hist[i][-13] if len(sp_hist[i]) > 12 else 0.0
            mstar[i] = 0.94 * mstar[i] + random.gauss(0, 0.4) + effect * 0.2 * (lag - 0.5)
            rt = 2.0 + abs(random.gauss(0, 0.3))
            phi = (si0 + minute * 150) / 432000
            pv = pools[i]; Rp = struct.unpack('<Q', pv[-176 + 0:-168]) if False else None
            mid = mstar[i] + 1e4 * 1.4e-4 * phi
            bid, ask = mid - rt / 2, mid + rt / 2
            for dirn, sz in (('buy', 1), ('sell', 1), ('buy', 10), ('sell', 10)):
                amt = sizes['S%d' % sz] if dirn == 'buy' else sizes[u['sym']]['L%d' % sz]
                outa = int(amt / (R[i] * (1 + ask / 1e4))) if dirn == 'buy' else int(amt * R[i] * (1 + bid / 1e4))
                q = json.loads(q0['text']); q['inAmount'] = str(amt); q['outAmount'] = str(outa); q['contextSlot'] = slot0 + minute * 150
                add('jup', '%s_%s_%dk' % (u['sym'], dirn, sz), tq, tq + 400, json.dumps(q), {'cyc': cyc, 'lst': u['sym'], 'dir': dirn, 'sz': sz, 'amount': amt})
                tq += 3005
    T = tm
# GT polls every 2 h covering the whole day (fewer than 300 trades each)
import datetime
gtt = json.loads(gt0['text'])
tpl = gtt['data'][0]
for k in range(13):
    tp = start + 60000 + k * 7200000
    if tp >= cfg['end_ms']: break
    for p in cfg['dex_pools']:
        i = [u['sym'] for u in U].index(p['lst']); mint = U[i]['mint']
        data = []
        for j, (tt, ii, amt) in enumerate(trades):
            if ii != i or not (tp - 86400000 < tt <= tp) or p['dex'] not in ('orca', 'byreal'): continue
            d = copy.deepcopy(tpl); a = d['attributes']
            d['id'] = 'syn_%d' % j; a['block_timestamp'] = datetime.datetime.fromtimestamp(tt / 1000, datetime.timezone.utc).isoformat().replace('+00:00', 'Z')
            a['from_token_address'] = mint; a['to_token_address'] = 'So11111111111111111111111111111111111111112'; a['from_token_amount'] = str(amt); a['to_token_amount'] = str(amt * R[i])
            data.append(d)
        add('gt', 'gt_trades_%s_%s' % (p['lst'], p['dex']), tp, tp + 900, json.dumps({'data': data[-299:]}), {'poll': k, 'lst': p['lst'], 'pool': p['id'], 'dex': p['dex']})
out.sort(key=lambda r: r['seq'])
d = os.path.join(out_study, 'raw', inst); os.makedirs(d, exist_ok=True)
with gzip.open(os.path.join(d, 'seg-0000.ndjson.gz'), 'wt') as f:
    for r in out: f.write(json.dumps(r) + '\n')
print(inst, len(out), 'records')
