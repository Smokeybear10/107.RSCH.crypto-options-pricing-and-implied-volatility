# Addendum 006a: provenance, replay gate and qualified wording (append-only)

## Status
- **Original decision preserved.** Protocol 006 stays **NOT SUPPORTED** for the single frozen continuation rule on the reused 2025-11 … 2026-10 sample.
  - The protocol, code, criteria, intervals and original result files are unchanged.
  - This addendum adds no test and changes no number.
- **Now provisional, under a DATA-PROVENANCE/REPLAY GATE.** The full raw-input → feature → selection pipeline cannot be replayed from local files.
- **Done offline only.** This job made zero data requests: no re-fetch, no retuning and no second statistical test.

## What happened to the original inputs
- **Where they lived.** By the frozen design, the 119 response bodies, the full receipts (with per-request times) and the aligned hourly grid existed only in the browser page's memory (`P6.state`).
- **That page is gone.** I closed its tab after saving the results, shortly after 22:47Z. Checked in this job:
  - the one remaining browser tab has no protocol-006 state;
  - its network log holds no request to either data host.
- **Discrepancy with the protocol.** The protocol said per-response fetch times would be saved. Only the first and last times and batch-level elapsed times survive (`evidence-006a/surviving-run-timing-001.json`).
- **Discrepancy in the results wording.** "raw closes" in `results-006.md` means closes at the 192 trades' hours only.

## Recovered offline (verified)
- **Coinbase SOL-USD bodies, 43 of 119.** They were rebuilt from the pre-existing local capture (`shared-coinbase-SOL-USD-1h`) under one serialization rule, R1, declared in the script before it ran and not varied.
  - 43/43 equal their original receipts in byte length and SHA-256.
  - Saved in `evidence-006a/coinbase-sol-usd-bodies/` (692,860 bytes, with a manifest).
- **C coverage reproduced.** 12,422 grid hours and 12,890 window rows, both equal to the run's reported counts.
- **Trade-hour closes match.** All 576 exported trade-hour Coinbase closes equal the capture.

## Still missing (no local copy exists)
- **Bodies:** the 34 Binance spot zips (SOLUSDT, BTCUSDT) and the 42 Coinbase USDT-USD bodies.
- **Derived inputs:** the aligned B, U and X grid, the canonical input digest `0942f5a2…`, and the per-request receipt times.
- **Not independently reproducible as a result:**
  - zip CRC and member parsing;
  - B, U and X coverage (G3–G5);
  - premiums and trailing medians;
  - training quantiles (τ and the 95th percentiles);
  - every fired or skipped signal;
  - the OLS benchmark fit;
  - B1/B2 baseline selection and the B3 hour means.
- **Replays that cannot run:** unchanged `p006.js` and `p006_check.py` hourly mode, on the original inputs.
- **What the earlier recheck covers.** The trades-mode recheck checks conditional arithmetic on the 192 exported trades, given the supplied thresholds, features, OLS coefficients and baseline tables. It is **not** end-to-end validation.

## Qualified wording
These statements supersede the corresponding ones in `protocol-006.md` and `results-006.md`; those files are not edited.
1. **Archive dates.** Binance Last-Modified dates on the first Monday after each month are metadata only. They do not prove that a file was never revised, and they do not show when the data were available at decision time.
2. **Costs.** At the fixed proxy fills, the mean gross return is negative, so no **nonnegative** per-side cost makes the frozen rule profitable in this window. That says nothing about rebates, other routes, other fills or other strategies.
3. **Power.** The 95% upper bound on the incremental effect is about +40 bps per 24 h. That does not rule out smaller effects that would be economically meaningful at an assumed 20 bps round trip. A failed test of support is not proof that no premium-based edge exists.
4. **Benchmark.** The OLS benchmark was fitted on the evaluation hours. It is an ex-post diagnostic, not a deployable out-of-sample forecast. Because it was held fixed, the bootstrap interval for the excess is conditional on that fit.
5. **Asynchrony.** Candle asynchrony and bid-ask bounce do not automatically bias only toward the null. Stale or bounced closes can create spurious predictability or mechanical reversal in either direction.

- **Nothing recomputed.** No confidence interval was recomputed, and no criterion or primary statistic was changed.

## How the gate could be cleared (root's decision; not done here)
1. **Re-fetch only the missing bodies,** in a separately authorized retrieval of exactly the 76 missing manifest URLs.
2. **Accept only byte-identical bodies.** A body counts as original only if its byte length and SHA-256 equal the original receipt. Any mismatch is replacement data, and the gate stays.
3. **Replay unchanged.** Then run the unchanged `p006.js` offline and `p006_check.py` hourly mode on the full grid, and compare every reported number.

Until then, the NOT SUPPORTED result stays provisional.

## Unchanged elsewhere
- **dq003** is accepted for its narrow data-quality scope only.
- **The other statuses stand:** dq002 FAIL, rec24 STOP-DATA, 005b unavailable.
- **The paused Codex goal is untouched.**
