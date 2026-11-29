# Native data-quality pilot dq-002

**Result: DATA-QUALITY FAIL.** The single live attempt stopped cleanly after 65.118 seconds with `GUARD_SLOT_RATE_ANOMALY`. It did not complete the frozen 600-second schedule.

Two account-state observations advanced 280 slots over 59.945 seconds: 4.671 slots per second, above the frozen ceiling of 4.0. The cause remains unresolved. This does not establish that the provider is faulty or that the bound is wrong. No threshold was widened and no run was retried.

| Check | Observed |
|---|---:|
| Public reads | 18 of 52 planned; cap 60 |
| Received bytes | 427,661; cap 5,000,000 |
| HTTP responses | All 18 were 200 |
| Journal records | 26, with continuous sequence and hash chain |
| Minimum global start gap | 1,013 ms; required 1,010 ms |
| Minimum Jupiter start gap | 3,011 ms; required 3,010 ms |
| Minimum GeckoTerminal start gap | 4,011 ms; required 4,010 ms |
| Minimum send-deadline slack | 14.973 seconds |

All seven frozen artifact hashes, receipt body hashes, terminal file hashes and counters match. Independent metadata checks found no send-deadline, host, method or spacing violation before the guard. Only the four frozen anonymous sources and read-only RPC methods were used. The unchanged verifier also returns FAIL.

The existing native execution tool maintained an earlier network-free process for 210.037 seconds, beyond Claude's separate 180-second command bridge. It then ran this actual public-data attempt until its explicit guard stopped it. No manual action is needed for the current investigation. This does not establish successful 600-second hosting or long-term recording reliability. No further collector is running.

The original rec24 run is terminal as STOP-DATA: 25 segments and 1,974 continuous records are retained. It was not restarted, extended or repaired. Pilot dq-001 remains NOT RUN; its nine frozen files are unchanged. The 2.0.1 source, config and protocol were separately frozen before this first live attempt, after 34 offline checks passed. No power or security settings were changed.

Boot-clock fields are unavailable on this native route, so independent boot-versus-monotonic sleep detection is not established. This pilot did not evaluate any LST mechanism, alpha or income.

Next work uses already recorded CLOCK, PERF, STATE/epoch metadata and official semantics to diagnose the timing assumption. A future test requires a separate prospective freeze. No replacement or longer run has started.

Evidence: `runs/pilot-dq-002-native/`, `pilot-dq-002-native-verifier.json`, and `pilot-dq-002-native-independent-acceptance.json`.
