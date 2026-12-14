# Superseded: do not run probe 011-P1

Probe 011-P1 was never run. It is superseded by `../probe-011-P2/` (2026-12-02), which has a stricter pool rule and requests no candle inside the study window.

The pre-freeze review of protocol 011 found two problems with P1 (`data/autopilot/reviews/review-011-candidate1-2026-12-02.md`, F1–F3):
- P1 would have requested a few hourly candles inside the window.
- Its pool rule had no fee or liquidity floor.

The P1 files in this folder are kept unchanged as a record.
