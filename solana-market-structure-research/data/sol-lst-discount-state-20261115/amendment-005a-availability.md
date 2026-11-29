# Amendment 005a — availability audit of protocol 005 (written before any 005 outcome was computed)

Protocol 005 (`protocol-005.md`, sha256 2d79971d…) and the code frozen in `protocol-005-analysis.frozen` are preserved unchanged. The protocol-004 rejection is preserved. This amendment adds rules; it edits nothing.

## 1. Verified problems (review claims checked against the code and the frozen text)
1. **DEX features use data not yet received.**
   - In `analysis_005.py`, `dex()` merges trades and coverage from every poll, whenever it was received.
   - `build()` then sums trades with block time in (t − 60 min, t].
   - Protocol 005 §7 makes this rule explicit: "a trade's `block_timestamp` marks when it was public on-chain; recorder fetch lag is … not used to gate".
   - A block timestamp is not availability through our feed. With a poll every 120 minutes, those trades usually reach us after the prediction time.
2. **The state lookup can select a future receipt.** `nearest_state()` (protocol §8: "STATE samples within ±90 s") takes the receipt nearest to the reference time, which may come after it. In the data so far the earlier sample always existed, so 0 of 21 lookups chose a future receipt. The rule still allows it whenever a sample is missing.
3. **Rows carry the nominal cycle time, not the time the data arrived.** Quote pairs arrive sequentially, 3–34 s after the nominal stamp (1k pairs: JitoSOL +3.1–3.3 s, JupSOL +15.1–15.4 s, bbSOL +27.2–27.5 s; 10k pairs +9 to +33 s).
4. **Training admits labels that have not arrived.** The cutoff `s + 60 min ≤ t` (cycle index) admits the s = t − 12 labels of the same LST, which arrive at the prediction instant, and of LSTs quoted later in the same cycle, which arrive after it.

A second implementation that copies these rules (`replay_005.py`) reproduces the leak; it does not remove it.

## 2. Timestamp-only evidence (`availability_audit_005a.py`, output `availability-audit-005a.json`)
No quote amount was read, so no discount, move or target was computed.

| Measure | Pilot (4 cycles) | rec24 prefix to 05:33Z (3 cycles) | Full 24h, same cadence (synthetic timeline) |
|---|---|---|---|
| Exact trailing-60-min DEX window covered by polls received by the prediction time | 0 of 12 | 0 of 9 | 0 of 864 |
| Frozen code computes d60 / at least one trade first seen after prediction | 0 / 0 | 0 / 0 (no later poll yet) | 741 / 412 |
| Training labels admitted from s = t − 12 / received strictly before prediction | — | — | 2,484 / 828 |
| Lagged DEX window available (ends 5 min before the latest poll received) | 12 of 12 | 9 of 9 | 864 of 864 |
| Age of that lagged window at prediction (min) | 7.4–22.6 | 5.7–15.9 | 8.9–124.3 (median 66.6) |
| State known as of prediction, at most 120 s old | 12 of 12 | 9 of 9 | — |

At the start of rec24, the newest trade of at least $1k in each poll was 0.4–76.9 minutes old (JupSOL pools 76.9). The busiest pool's 300-trade response spans about 8 h; the others span 24 h.

## 3. Availability rules (version 005a; they replace §7–§9 timing for any forecast use)
- **A1 Prediction time.** τ(c, i, s) is the later receipt time of the buy and sell quote at cycle c, LST i and size s.
- **A2 State, last known.** Use the latest valid STATE received at or before τ, and only if it is at most 120 s old. For a reference time τ − 60 min, use the latest valid STATE received at or before that time, also at most 120 s old. Nothing received after the reference time is used.
- **A3 DEX first-seen and coverage.**
  - A trade becomes known at the receipt of the first poll whose response contains its id.
  - A poll received at p covers block times [oldest trade in it, p − 5 min], or [p − 24 h, p − 5 min] when it returns fewer than 300 trades.
  - A DEX feature at τ may use only trades and coverage from polls received at or before τ.
- **A4 Labels.** The label of observation (c, i) is known at τ(c + 12, i). Training at τ uses only labels known strictly before τ.
- **A5 Missing stays missing.** An input that is absent or arrives too late is missing. Nothing is backfilled, interpolated or carried over beyond the stated age limits.
- **A6 Target alignment.** A 60-minute target needs |τ(c + 12, i) − τ(c, i) − 60 min| ≤ 150 s.

## 4. Consequence for protocol 005 as frozen
Under A3, protocol 005's exact trailing-60-min DEX flow d60 cannot be known at any prediction time with the frozen 120-minute DEX cadence: 0 of 21 observed, 0 of 864 projected. Both 005 models need d60, and the selling-episode count needs SP = max(−F60, D60). So the 005 forecast test cannot be computed with causal inputs.

**Protocol 005 is labelled DATA/IMPLEMENTATION GATE.** This is not a forecast result and not evidence for or against the mechanism. The frozen `analysis_005.py` must not be run on rec24 data for any decision or claim. It stays in the folder unchanged for audit. d60 is not deleted: it stays defined and is recorded as unavailable.

## 5. Recorded prefix
Data recorded by `rec24-20261115T0518Z` before the protocol 005b freeze are development-only. They were inspected for timestamps only. They cannot count as test evidence or be described as untouched.

The DEX cadence (120 min), all thresholds, the recorder and its guards are unchanged. The collector keeps running under its original bounds, with no restart and no extension.
