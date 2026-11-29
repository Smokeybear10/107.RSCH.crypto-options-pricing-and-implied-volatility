# Correction to protocol 005 §1 (protocol text unchanged; it is frozen)

Protocol 005 §1 said, as a reason for choosing the LST mechanism over RAY, that nothing approved enumerates Raydium pools. That is wrong for pool discovery:
- Raydium's documented API v3 `/pools/info/list-v2` (cursor pagination) answered an anonymous request on 2026-11-15 at about 07:09Z with 100 pools and a `nextPageId`. See `../ray-fee-conversion-feasibility-20261115/pilot-001-results.md`.
- The docs also describe `getProgramAccounts` on the program IDs (not tested).
- The RPC's 10-account limit applies to state reads, not to discovery.

Still true: no free route provides historical pool-fee state, and RAY conversions are small and continuous. The choice of LST for protocol 005 and all 005/005a/005b/005c labels are unchanged.
