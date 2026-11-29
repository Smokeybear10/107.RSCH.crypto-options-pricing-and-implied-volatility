# Probe 001 self-test (synthetic, no network)

`run_selftest.js` runs the frozen worker (`../morpho_probe_001_worker.js`) under a virtual clock against mocked API and RPC responses built from `fixture.json`. The fixture holds market codes built with `keccak_abi.encode_market`.

Variants:
- `normal`
- `trunc`
- `mismatch`
- `cors`

Outcomes are in `selftest-results.json`. This is synthetic data only and says nothing about Morpho.

Run it from the study folder:
- `node selftest-001/run_selftest.js normal <dir>`
- `python3 -I decode_probe_001.py <dir2> <dir>/part0.txt`
