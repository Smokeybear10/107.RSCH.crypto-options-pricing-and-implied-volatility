# Leak-trap synthetic data from real pilot templates (test only). mode: leak | lagctrl | null
import base64, gzip, json, math, os, random, struct, sys, copy, datetime
src, out_study, inst, mode = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
K = float(sys.argv[5]) if len(sys.argv) > 5 else 3.0
recs = [json.loads(l) for l in gzip.open(src, 'rt')]
conf = json.loads(next(r for r in recs if r['label'] == 'config')['text'])
g0 = next(r for r in recs if r['label'] == 'state_gma'); e0 = next(r for r in recs if r['label'] == 'state_epoch')
q0 = next(r for r in recs if r['stream'] == 'jup'); gt0 = next(r for r in recs if r['stream'] == 'gt')
random.seed(11)
cfg = copy.deepcopy(conf['cfg']); sizes = conf['sizes']; U = cfg['universe']; n = len(U)
start = 1795000000000 - (1795000000000 % 300000) + 300000 + 20000
cfg['instance_id'] = inst; cfg['mode'] = 'synthetic-' + mode; cfg['start_ms'] = start; cfg['end_ms'] = start + 24 * 3600000
gj = json.loads(g0['text']); ej = json.loads(e0['text'])
pools = [bytearray(base64.b64decode(gj['result']['value'][i]['data'][0])) for i in range(n)]
mints = [bytearray(base64.b64decode(gj['result']['value'][n + i]['data'][0])) for i in range(n)]
sup = [struct.unpack('<Q', pools[i][266:274])[0] for i in range(n)]
R = [struct.unpack('<Q', pools[i][258:266])[0] / sup[i] for i in range(n)]
S10 = sizes['S10'] / 1e9
seq = [0]; out = []
def add(stream, label, send, recv, text, meta=None):
    seq[0] += 1; out.append({'seq': seq[0], 'inst': inst, 'stream': stream, 'label': label, 'url': None, 'body': None, 'send_ms': send, 'recv_ms': recv,
                             'perf_send_ms': send, 'perf_ms': recv, 'status': 200, 'err': None, 'bytes': len(text), 'meta': meta, 'text': text})
add('cfg', 'config', start, start, json.dumps({'cfg': cfg, 'sizes': sizes}))
slot0 = gj['result']['context']['slot']; si0 = ej['result']['slotIndex']
res = [random.uniform(50, 600) for _ in range(n)]
# DEX trades (LST sold) on the pools that get trades; poll schedule identical to the recorder
trade_pool = {'JitoSOL': 'orca', 'JupSOL': 'orca', 'bbSOL': 'byreal'}
trades = []  # (t, i, amt)
polls_t = [start + 60000 + k * 7200000 for k in range(13) if start + 60000 + k * 7200000 < cfg['end_ms']]
poll_recv = [t + 900 for t in polls_t]
rs_store = {}; mstar_noise = {}
minute = 0; T = start
while True:
    tm = (T - 2000) // 60000 * 60000 + 60000 + 2000
    if tm >= cfg['end_ms']: break
    minute += 1
    for i in range(n):
        sup[i] += int(random.gauss(0, 3) * 1e9 / R[i])
        res[i] = min(1500.0, max(0.0, res[i] + random.gauss(0, 20)))
        if random.random() < 0.03:
            for _ in range(3): trades.append((tm - random.randint(0, 55000), i, random.uniform(100, 800)))
    v = copy.deepcopy(gj); v['result']['context']['slot'] = slot0 + minute * 150
    for i in range(n):
        lam = int(sup[i] * R[i]); struct.pack_into('<Q', pools[i], 258, lam); struct.pack_into('<Q', pools[i], 266, sup[i]); struct.pack_into('<Q', mints[i], 36, sup[i])
        v['result']['value'][i]['data'][0] = base64.b64encode(bytes(pools[i])).decode(); v['result']['value'][n + i]['data'][0] = base64.b64encode(bytes(mints[i])).decode()
        v['result']['value'][2 * n + i]['lamports'] = int(res[i] * 1e9)
    add('rpc', 'state_gma', tm, tm + 150, json.dumps(v), {'kind': 'state'})
    e = copy.deepcopy(ej); e['result']['slotIndex'] = si0 + minute * 150; add('rpc', 'state_epoch', tm + 200, tm + 300, json.dumps(e), {'kind': 'epoch'})
    if (tm - 2000) % 300000 == 0:
        tq = tm + 8000; cyc = (tq - 10000) // 300000
        for i, u in enumerate(U):
            tau_i = tq + 3005 + 400
            Dtrue = sum(a for (t, ii, a) in trades if ii == i and tau_i - 3600000 < t <= tau_i) * R[i]
            pr = [p for p in poll_recv if p <= tau_i]
            if pr:
                E = pr[-1] - 300000; Dlag = sum(a for (t, ii, a) in trades if ii == i and E - 3600000 < t <= E) * R[i]
            else: Dlag = 0.0
            Ecut = (pr[-1] - 300000) if pr else -10**15
            Dfut = sum(a for (t, ii, a) in trades if ii == i and max(tau_i - 3600000, Ecut) < t <= tau_i) * R[i]
            rs_store[(cyc, i)] = (Dfut / (res[i] + S10), Dlag / (res[i] + S10))
            prev = rs_store.get((cyc - 12, i))
            drive = 0.0 if (prev is None or mode == 'null') else (prev[0] if mode == 'leak' else prev[1])
            ms = -K * drive + random.gauss(0, 0.4)
            phi = (si0 + minute * 150) / 432000; mid = ms + 1e4 * 1.38e-4 * phi; rt = 2.0
            for dirn, sz in (('buy', 1), ('sell', 1), ('buy', 10), ('sell', 10)):
                amt = sizes['S%d' % sz] if dirn == 'buy' else sizes[u['sym']]['L%d' % sz]
                outa = int(amt / (R[i] * (1 + (mid + rt / 2) / 1e4))) if dirn == 'buy' else int(amt * R[i] * (1 + (mid - rt / 2) / 1e4))
                qq = json.loads(q0['text']); qq['inAmount'] = str(amt); qq['outAmount'] = str(outa); qq['contextSlot'] = slot0 + minute * 150
                add('jup', '%s_%s_%dk' % (u['sym'], dirn, sz), tq, tq + 400, json.dumps(qq), {'cyc': cyc, 'lst': u['sym'], 'dir': dirn, 'sz': sz, 'amount': amt})
                tq += 3005
    T = tm
tpl = json.loads(gt0['text'])['data'][0]
for k, tp in enumerate(polls_t):
    for p in cfg['dex_pools']:
        i = [u['sym'] for u in U].index(p['lst']); data = []
        if trade_pool[p['lst']] == p['dex']:
            for j, (tt, ii, a) in enumerate(trades):
                if ii != i or not (tp - 86400000 < tt <= tp): continue
                d = copy.deepcopy(tpl); at = d['attributes']; d['id'] = 'syn_%d' % j
                at['block_timestamp'] = datetime.datetime.fromtimestamp(tt / 1000, datetime.timezone.utc).isoformat().replace('+00:00', 'Z')
                at['from_token_address'] = U[i]['mint']; at['to_token_address'] = 'So11111111111111111111111111111111111111112'; at['from_token_amount'] = str(a); at['to_token_amount'] = str(a * R[i])
                data.append(d)
        add('gt', 'gt_trades_%s_%s' % (p['lst'], p['dex']), tp, tp + 900, json.dumps({'data': data[-299:]}), {'poll': k, 'lst': p['lst'], 'pool': p['id'], 'dex': p['dex']})
out.sort(key=lambda r: r['seq'])
d = os.path.join(out_study, 'raw', inst); os.makedirs(d, exist_ok=True)
with gzip.open(os.path.join(d, 'seg-0000.ndjson.gz'), 'wt') as f:
    for r in out: f.write(json.dumps(r) + '\n')
print(inst, mode, len(out), 'records', len(trades), 'trades')
