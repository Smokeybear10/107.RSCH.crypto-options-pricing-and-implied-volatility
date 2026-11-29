#!/usr/bin/env python3
"""Builds the synthetic probe-002 self-test fixture (no network): synthetic upcoming markets with real CREATE2-style ids and codes."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from keccak_abi import encode_market, market_id  # noqa: E402

MID = '0xAdedD8ab6dE832766Fedf0FaC4992E5C4D3EA18A'; USDC = '0x833589fCD6eDb6E08f4c7C32D4f71b54bdA02913'; WETH = '0x4200000000000000000000000000000000000006'
CBBTC = '0xcbB7C0000aB88B473b1f5aFd9ef808440eed33Bf'; Z = '0x' + '0' * 40
WO = '0xFEa2D58cEfCb9fcb597723c6bAE66fFE4193aFE4'; UO = '0x4429112b3C00b40Cf295db81cfcdE39d7d5ADC1d'; BO = '0x663BECd10daE6C4A3Dcd89F1d76c1174199639B9'
T = 1794762000
LISTED = [('0x24c79f39854ce0e9c6030006459a86ce00f1d32f3820254e67c27b08212234db', 1793372400),
          ('0xbaee1733b9287b3b25e94f792d23097ae3b54f15d01dfbe8ee47fd5e9a4a9f83', 1790780400),
          ('0x5fa5df81fc38dc1b8970cfdb5125c9e9b84a7e5f75ce25dbdfc1ab98ef009730', 1790694000)]


def mk(maturity, cols, rcf=3000000000, listed=False):
    m = {'chain_id': 8453, 'midnight': MID, 'loan_token': USDC, 'maturity': maturity, 'rcf_threshold': rcf, 'enter_gate': Z, 'liquidator_gate': Z,
         'collaterals': [{'token': t, 'lltv': l, 'liquidation_cursor': c, 'oracle': o} for t, l, c, o in cols]}
    mid = market_id(m); code = '0x' + encode_market(m).hex()
    api = {'chain_id': 8453, 'market_id': mid, 'loan_token': USDC, 'maturity': maturity, 'rcf_threshold': str(rcf), 'enter_gate': Z, 'liquidator_gate': Z,
           'total_units': '123', 'listed': listed, 'collaterals': [{'token': t, 'lltv': str(l), 'liquidation_cursor': str(c), 'oracle': o} for t, l, c, o in cols]}
    return {'api': api, 'code': code}


WU = (WETH, 860000000000000000, 300000000000000000, WO); UU = (USDC, 980000000000000000, 300000000000000000, UO)
W1 = (WETH, 915000000000000000, 300000000000000000, WO); BB = (CBBTC, 860000000000000000, 300000000000000000, BO)
U = [mk(T + 2 * 86400, [WU, UU], listed=True), mk(T + 2 * 86400, [W1]), mk(T + 3 * 86400, [WU, BB]), mk(T + 9 * 86400, [WU, UU], listed=True), mk(T + 40 * 86400, [W1])]
EXTRA = [mk(T + (10 + i) * 86400, [WU, UU]) for i in range(10)]
L = []
for mid, mat in LISTED:
    m = {'chain_id': 8453, 'midnight': MID, 'loan_token': USDC, 'maturity': mat, 'rcf_threshold': 3000000000, 'enter_gate': Z, 'liquidator_gate': Z,
         'collaterals': [{'token': t, 'lltv': l, 'liquidation_cursor': c, 'oracle': o} for t, l, c, o in (WU, UU)]}
    assert market_id(m) == mid.lower(), 'listed id mismatch'
    L.append({'market_id': mid, 'code': '0x' + encode_market(m).hex()})
json.dump({'U': U, 'EXTRA': EXTRA, 'L': L}, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'fixture.json'), 'w'), indent=1)
print('fixture ok', len(U), len(EXTRA), len(L))
