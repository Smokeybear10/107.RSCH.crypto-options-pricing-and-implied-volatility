"""Pure-stdlib Keccak-256 and the Midnight market-id / market-code helpers (no third-party packages)."""
RC = [0x0000000000000001, 0x0000000000008082, 0x800000000000808A, 0x8000000080008000, 0x000000000000808B, 0x0000000080000001,
      0x8000000080008081, 0x8000000000008009, 0x000000000000008A, 0x0000000000000088, 0x0000000080008009, 0x000000008000000A,
      0x000000008000808B, 0x800000000000008B, 0x8000000000008089, 0x8000000000008003, 0x8000000000008002, 0x8000000000000080,
      0x000000000000800A, 0x800000008000000A, 0x8000000080008081, 0x8000000000008080, 0x0000000080000001, 0x8000000080008008]
ROT = [[0, 36, 3, 41, 18], [1, 44, 10, 45, 2], [62, 6, 43, 15, 61], [28, 55, 25, 21, 56], [27, 20, 39, 8, 14]]
M64 = (1 << 64) - 1


def _rol(x, n): return ((x << n) | (x >> (64 - n))) & M64 if n else x


def _f(A):
    for rc in RC:
        C = [A[x][0] ^ A[x][1] ^ A[x][2] ^ A[x][3] ^ A[x][4] for x in range(5)]
        D = [C[(x - 1) % 5] ^ _rol(C[(x + 1) % 5], 1) for x in range(5)]
        A = [[A[x][y] ^ D[x] for y in range(5)] for x in range(5)]
        B = [[0] * 5 for _ in range(5)]
        for x in range(5):
            for y in range(5):
                B[y][(2 * x + 3 * y) % 5] = _rol(A[x][y], ROT[x][y])
        A = [[B[x][y] ^ ((~B[(x + 1) % 5][y]) & B[(x + 2) % 5][y]) for y in range(5)] for x in range(5)]
        A[0][0] ^= rc
    return A


def keccak256(data: bytes) -> bytes:
    rate = 136; msg = bytearray(data); msg.append(0x01)
    while len(msg) % rate: msg.append(0)
    msg[-1] |= 0x80
    A = [[0] * 5 for _ in range(5)]
    for off in range(0, len(msg), rate):
        blk = msg[off:off + rate]
        for i in range(rate // 8):
            x, y = i % 5, i // 5
            A[x][y] ^= int.from_bytes(blk[8 * i:8 * i + 8], 'little')
        A = _f(A)
    out = b''.join(A[i % 5][i // 5].to_bytes(8, 'little') for i in range(4))
    return out


SSTORE2_PREFIX = bytes.fromhex('600b380380600b5f395ff3')


def w(x): return int(x).to_bytes(32, 'big')


def wa(a): return bytes(12) + bytes.fromhex(a[2:].lower().rjust(40, '0'))


def encode_market(m):
    """abi.encode(Market) for Market{chainId, midnight, loanToken, CollateralParams[] , maturity, rcfThreshold, enterGate, liquidatorGate}."""
    cps = m['collaterals']
    tup = w(m['chain_id']) + wa(m['midnight']) + wa(m['loan_token']) + w(8 * 32) + w(m['maturity']) + w(m['rcf_threshold']) + wa(m['enter_gate']) + wa(m['liquidator_gate'])
    arr = w(len(cps)) + b''.join(wa(c['token']) + w(c['lltv']) + w(c['liquidation_cursor']) + wa(c['oracle']) for c in cps)
    return w(32) + tup + arr


def decode_market(code: bytes):
    rd = lambda o: int.from_bytes(code[o:o + 32], 'big'); ad = lambda o: '0x' + code[o + 12:o + 32].hex()
    t = rd(0)
    m = {'chain_id': rd(t), 'midnight': ad(t + 32), 'loan_token': ad(t + 64), 'maturity': rd(t + 128), 'rcf_threshold': rd(t + 160),
         'enter_gate': ad(t + 192), 'liquidator_gate': ad(t + 224)}
    ao = t + rd(t + 96); n = rd(ao); cps = []
    for i in range(n):
        o = ao + 32 + 128 * i
        cps.append({'token': ad(o), 'lltv': rd(o + 32), 'liquidation_cursor': rd(o + 64), 'oracle': ad(o + 96)})
    m['collaterals'] = cps
    m['canonical_reencoding_matches'] = encode_market(m) == code
    return m


def market_id(m):
    code = encode_market(m)
    return '0x' + keccak256(b'\xff' + bytes.fromhex(m['midnight'][2:]) + bytes(32) + keccak256(SSTORE2_PREFIX + code)).hex()


def selector(sig): return keccak256(sig.encode()).hex()[:8]
