# Implementation notes for protocol 005 (written before any pilot data)

These notes clarify how the frozen protocol is implemented. Each one was settled before the pilot, and none changes a variable, threshold or decision rule.

1. **One state call.** A Solana `getMultipleAccounts` call cannot apply a data slice to only some accounts. The recorder therefore reads the 3 pools, 3 mints and 3 reserves in a single call with full data (a reserve account is 200 bytes). That keeps all 9 accounts at one context slot. It adds bytes and changes no derived value.
2. **Configuration requests.** At start each instance makes 2 requests (Coinbase ticker, state), retrying up to 3 times. They fix the quote sizes and are recorded in the raw stream as `cfg`. Their cap of 6 is separate from the stream caps: the 24h total is 8,910 + 6, the pilot's 182 = 176 + 6.
3. **Spacing.** Waits add a 5 ms margin so that measured gaps meet the minimum spacing despite timer granularity.
4. **CLOCK slot.** CLOCK uses the latest state context slot that passed the recorder's quick check (9 non-null accounts, slot increasing). Full validation happens offline.
5. **Epoch info.** `getEpochInfo` follows the state call in sequence, so its slot is slightly later. It is used only for the epoch number and epoch progress.
6. **Undocumented pre-probe calls.** Before the saved probe, two debugging calls were made and not saved. One read 2 accounts plus `getSlot`. The other tested account limits with 14, 10, 6 and 4 keys, which is how the 10-account cap was found. Both returned only account data or error text.
7. **Probe record.** The saved probe (`raw/probe/probe-raw.json.gz`, sha256 b3051bfb…) holds 15 responses, including the single JitoSOL quote pair. No discount was computed from it.
8. **Offline test.** The recorder ran offline in Node 22 for 40 s with mocked endpoints and an accelerated schedule. This checked caps (the Jupiter cap stopped that stream), 429 backoff, spacing, segments, the export encoding and ingest sha checks. The test harness is not part of the study data.
9. **Chunked export.** Added before the 24h run, during the pilot: `exportRecorder005c` splits an export into parts of at most 249,000 characters, and ingest reassembles them by export id before checking any sha. It changes transport only; recorded bytes are unchanged. It was tested offline with a 532 KB segment (2 parts, sha verified).
10. **Pilot result.** The pilot passed every gate on the first run with no code change (`pilot-report-005.md`). The analysis, replay, ingest and recorder code were then hashed in `protocol-005-analysis.frozen` before the 24h instance started.
