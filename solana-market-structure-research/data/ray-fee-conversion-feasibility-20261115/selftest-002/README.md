# Pilot 002 self-test (synthetic, no network)

`run_selftest.js` runs the frozen worker function (`../ray_pilot_002_worker.js`) under a virtual clock against a mocked chain and API built from pilot 001's real response shapes. It writes RAYP2 part files in the tool-result format. `../decode_ray_pilot_002.py` then decodes and gates them.

Variants:
- `normal`: expect MEASURED and ESTABLISHED.
- `missing`: one swap is hidden from every list, so R5 fails.
- `budget`: four times the swap rate, so PARTIAL with no totals.
- `rpcerror`: expect stop, then PARTIAL.
- `http429`: expect stop, then INCOMPLETE.

Outcomes are in `selftest-results.json`. All of this is synthetic and says nothing about Raydium.

Run it from this folder:
- `node run_selftest.js normal <dir>`
- `python3 -I ../decode_ray_pilot_002.py <study_dir> <dir>/part*.txt`
