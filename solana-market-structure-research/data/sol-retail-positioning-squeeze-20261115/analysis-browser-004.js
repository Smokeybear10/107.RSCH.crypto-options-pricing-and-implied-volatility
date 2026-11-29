// analysis-browser-004.js — browser steps for protocol 004 (no statistics in the browser).
// Minute candles for the 177 traded signal hours h, fetched 2026-11-15 ~04:16-04:18Z from the built-in browser pane (public GETs):
//   GET https://api.exchange.coinbase.com/products/SOL-USD/candles?granularity=60&start=<t>&end=<t+60s>
//   for t = h+15min (entry) and t = h+15min+48h (exit); keep the candle whose start equals t; record sha256 of each response body;
//   up to 4 attempts per request with 0.8s backoff; 120 ms between requests. Exported as JSON (csv, request log), 14-bit-per-char
//   encoded and verified by sha256 in Python. Execution-route snapshots: see ../sol-execution-routes-20261115/ (raw gzip JSON).
