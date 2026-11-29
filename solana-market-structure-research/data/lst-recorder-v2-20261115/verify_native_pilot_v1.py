#!/usr/bin/env python3
"""Prospective native dq003 receipt audit; no network or writes to the run.

Adds label-derived stream and direct receipt checks to the pinned 2.1.1 verifier.
This is data-quality evidence, not signal, execution-fill or alpha validation.
Usage: python3 -B -I verify_native_pilot_v1.py RUN_DIR CONFIG_JSON
"""
import importlib.util
import json
import sys
import urllib.parse
from pathlib import Path


def audit(run_dir, config_path):
    cfg = json.loads(Path(config_path).read_text())
    spec = importlib.util.spec_from_file_location('pinned_verifier', Path(__file__).with_name('verify_run_v2_1_1.py'))
    verifier = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(verifier)
    _, records, _, _, _, _ = verifier.load_journal(str(run_dir))
    receipts = [r for r in records if r.get('kind') == 'req']
    collection = [r for r in receipts if r.get('phase') == 'collection']
    preflight = [r for r in receipts if r.get('phase') == 'preflight']
    checks = {}
    allowed = {
        'rpc': 'solana-rpc.publicnode.com', 'jup': 'lite-api.jup.ag',
        'cb': 'api.exchange.coinbase.com', 'gt': 'api.geckoterminal.com',
    }
    rpc_methods = {'getEpochInfo', 'getRecentPerformanceSamples', 'getBlockTime', 'getMultipleAccounts'}
    derived = []
    dispatch = []
    endpoint_ok = []
    cached_rpc = []
    for r in receipts:
        label = r['label']
        if r.get('phase') == 'preflight' or label in ('state_gma', 'state_epoch', 'clock_blocktime'):
            stream = 'rpc'
        elif label == 'cb_ticker':
            stream = 'cb'
        elif label.startswith('jup:'):
            stream = 'jup'
        elif label.startswith('gt:'):
            stream = 'gt'
        else:
            stream = None
        dispatch.append(stream is not None and stream == r.get('stream'))
        url = urllib.parse.urlsplit(r['url'])
        ok = stream is not None and url.scheme == 'https' and url.hostname == allowed.get(stream) and not url.username and not url.password and url.port in (None, 443)
        if stream == 'rpc':
            req = json.loads(r.get('req_body') or '{}')
            ok = ok and r['method'] == 'POST' and req.get('method') in rpc_methods
            cached, _, _ = verifier.header_check(cfg['clock_rule']['server_date'], r)
            cached_rpc.append(cached)
        else:
            ok = ok and r['method'] == 'GET'
        endpoint_ok.append(ok)
        derived.append((r['send_mono_ns'], stream))
    checks['label_derived_stream_matches_recorded'] = all(dispatch)
    checks['anonymous_https_hosts_and_read_methods'] = all(endpoint_ok)
    checks['all_receipts_http_200'] = all(r.get('status') == 200 and not r.get('err') and not r.get('truncated') for r in receipts)
    checks['no_cached_rpc_receipts'] = not any(cached_rpc)
    ordered = sorted(derived)
    checks['derived_global_spacing'] = all((b[0] - a[0]) / 1e6 >= cfg['spacing_ms']['global'] for a, b in zip(ordered, ordered[1:]))
    by_stream = {}
    for stamp, stream in ordered:
        by_stream.setdefault(stream, []).append(stamp)
    checks['derived_stream_spacing'] = all(stream in cfg['spacing_ms'] and all((b-a) / 1e6 >= cfg['spacing_ms'][stream] for a,b in zip(stamps,stamps[1:])) for stream,stamps in by_stream.items())
    checks['read_split_and_byte_caps'] = len(preflight) <= 8 and len(collection) == 52 and len(receipts) <= 60 and sum(r['bytes'] for r in receipts) <= 5000000 and sum(r['bytes'] for r in preflight) <= 100000
    rep = verifier.verify(str(run_dir), frozen_config=cfg)
    checks['pinned_verifier_pass'] = rep['verdict'].startswith('DATA-QUALITY PASS') and not rep['problems'] and all(rep['checks'].values())
    return {'audit': 'native-pilot-v1', 'checks': checks, 'verifier': rep, 'accepted': all(checks.values()), 'scope': 'Data quality only; label-derived dispatch required before relying on verifier shape/header/spacing decisions.'}


if __name__ == '__main__':
    print(json.dumps(audit(Path(sys.argv[1]), Path(sys.argv[2])), indent=2, sort_keys=True))
