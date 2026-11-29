# Protocol 008-M: metadata-only source and measurement repair (pre-outcome)

**Status.** Frozen for root review. Metadata only:

- The 008-M author made **zero** target filing or search GETs. Only SEC documentation and closure notices were read (`source-contract-008M.json`).
- No price was read.
- No feature, threshold, coefficient, return or PnL was computed.
- Protocol 008 and every earlier study are preserved unchanged. `protocol-008M-inputs.json` pins four of their files: the 008 freeze record, its request manifest, root's review and root's native audit.

**What 008-M decides.** Whether root's bounded EDGAR metadata capture can establish three things, or which precise DATA GATE stops it:

1. a healthy, complete enumeration of the frozen query in today's index;
2. per-accession acceptance evidence, with explicit availability classes;
3. a causal, as-of same-issuer comparator.

It does **not** rebuild the trading engine.

**Permanent gates.** Every output carries these DATA GATES, whatever the status:

| Gate | Status | Reason |
|---|---|---|
| Verified point-in-time public availability | DATA GATED | No source here gives a per-accession dissemination time. |
| Verified event class | DATA GATED | Needs filing documents; none are requested. |
| Tradable mechanism (mandate-driven open-market SOL buying) | DATA GATED | Not observable from filing metadata. |

## 1. Withdrawn or corrected protocol-008 claims

| 008 claim | Status | Why, and the 008-M replacement |
|---|---|---|
| "T = D + 1 day 00:00 UTC is ≥ 1.5 h after the latest acceptance that can carry filing date D (17:30 ET)" (protocol-008.md; source-contract-008 `timing`) | **WITHDRAWN** | Rule 13(a)(2)'s 5:30 p.m. cutoff concerns transmission *commencement*, not acceptance. Filing dates can be adjusted (Rule 13(b)) while the acceptance time stays unchanged. Acceptance is not dissemination. **Replacement:** per-accession acceptance classes (§4) with an explicitly ASSUMED lag. |
| "Filings are immutable public records with official dates" (source-contract-008 `point_in_time`) | **WITHDRAWN** | Filing dates can be adjusted. Current-vintage removals and corrections are invisible. Today's index is not proof of historical availability. |
| "Same-issuer placebo 8-Ks" (C5, §§1–2) | **WITHDRAWN** | p008.py used every matching non-3.02 filing and enforced no issuer match. **Replacement:** the as-of same-issuer rule (§7). Other issuers' filings are counted, not timed. |
| Event = "capital about to be deployed into SOL by mandate" (hypothesis; p008.py docstring) | **RELABELLED** | **New label:** `PHRASE_MATCHED_ITEM_3_02_8K`, a weaker proxy. Item 3.02 can report a conditional enforceable agreement, and the phrase may sit in an unrelated exhibit. Verified classes are DATA GATED (§6). |
| "Only effects of roughly +10–15% per 14-day trade pass every criterion … A NOT SUPPORTED result rejects large effects only" (protocol-008.md fixture power; inventory `fixture_power_note`) | **WITHDRAWN** | The fixtures check arithmetic against the author's own simulated assumptions. They do not establish that NOT SUPPORTED excludes any particular real effect size. |
| "Decision instant T … entry …" (one instant in 008 prose) | **CORRECTED** | Two separate times. **Decision (information cutoff):** 00:00 UTC. **Entry proxy:** the close of the 00:00–01:00 UTC candle, observed at 01:00 UTC, one hour after the decision. |
| "Root supplies its existing declared EDGAR User-Agent" (008 manifest `anonymous`) | **WITHDRAWN** | No root User-Agent is assumed. See prerequisite P0 (§3). |
| Completeness = exact stable total + full pages + unique ids | **AMENDED** | Search health (`timed_out`, shards) is checked first. Completeness covers only the frozen literal query in the EFTS index on the capture date. |

## 2. Source contract (details in `source-contract-008M.json`)

### Sources

**EDGAR full-text search** (`efts.sec.gov/LATEST/search-index`)

- It is the observed public backend of the EDGAR full-text search page. It is not a documented or guaranteed schema.
- Its schema was observed once, in the 008 probe on unrelated 2001 filings. Any deviation gates.
- It gives `file_date`, `adsh`, `ciks`, `items` and `file_type` per document.
- It gives no acceptance, dissemination or indexing time.

**data.sec.gov submissions API**

- This API is documented.
- The documentation says `CIK##########.json` holds at least one year or 1,000 of the most recent filings, whichever is more, and is updated in real time as submissions are disseminated.
- The fields used here come from the author's prior knowledge and were not verified by any request in this stage: `accessionNumber`, `filingDate`, `acceptanceDateTime`, `form`, `items`, `primaryDocument` and `filings.files`. Any absence or malformation gates.
- The timezone of `acceptanceDateTime` is undocumented (§4.2).

### The times are kept distinct

| Time | Observed? | Role here |
|---|---|---|
| Transmission commencement | No | Decides the deemed filing date. |
| Acceptance | Yes, per accession | The SEC does not adjust it. |
| Filing date | Yes | May be adjusted; it is not a timestamp. |
| Public dissemination | **Not observed** per accession | — |
| EFTS indexing | Not observed | — |
| Current-vintage corrections and removals | Invisible | — |

## 3. Request plan (`edgar-metadata-plan-008M.json`; root executes it, the author never does)

**P0, User-Agent (UNVERIFIED prerequisite).**

- SEC fair access requires a declared User-Agent naming the requester and a contact. The SEC's example is `Sample Company Name AdminContact@<sample company domain>.com`.
- Root must decide and supply its own. The author supplies none, invents none and assumes none exists.
- Without one, no request may be made, and the stage stays at `DATA_GATE_PHASE1_NOT_RETRIEVED`.
- Receipts record only `user_agent_declared: true`, never the header text or any contact detail.

**Combined bounds (Phase 1 + Phase 2):**

- at most 20 GETs, 5,000,000 bytes and 120 s in total;
- at most 600,000 bytes per body;
- at least 1.1 s between any two request starts, including from the last Phase-1 start to the first Phase-2 start;
- no retries and no redirects (any 3xx, or `response_url ≠ url`, is a failure).

Seconds are counted per phase as max(first send → last receive, STOPPED `elapsed_s`) and summed over both phases.

**Allowlisted origins:**

- `https://efts.sec.gov` with path `/LATEST/search-index`, for exactly the 20 Phase-1 URLs;
- `https://data.sec.gov` with path `^/submissions/CIK[0-9]{10}\.json$`, for exactly the plan2 output.

**Phase 1 (exact original query contract).**

- The 20 page requests are those of protocol 008:
  - query `"Solana treasury" OR "SOL treasury"`;
  - `forms=8-K`, `startdt=2025-01-01`, `enddt=2026-10-29`;
  - `from=0…1900`.
- Their canonical sha256 is `93175148…f036ed`, the same as in 008.
- Stop rule:
  - After page 0, if `hits.total.value > 1900`, stop. Phase 1 alone would need all 20 combined GETs.
  - After each page, stop when it holds fewer than 100 hits, or when 100 × pages ≥ the page-0 total.
  - Any failure stops all retrieval, with no retry.

**Phase 2 (deterministic URL selection).**

- Built from the accepted Phase-1 bodies only:
  - keep documents with form exactly `8-K` and `file_date` in the window;
  - group them by `adsh`;
  - an accession is PRIMARY iff one of its items normalizes to `3.02`;
  - for each PRIMARY accession, take its smallest 10-digit CIK;
  - each distinct CIK is requested once, in ascending order: `https://data.sec.gov/submissions/CIK##########.json`.
- Comparator accessions are timed only from these same bodies.
- `p008m.py plan2` writes `phase2-request-plan-008M.json` with:
  - the exact requests and their canonical sha256;
  - the residual caps: 20 − Phase-1 reads; 5 MB − Phase-1 bytes; 120 s − Phase-1 time.
- Root executes that file only when its status is `PHASE2_PLAN_READY`: every request, in order.
- If Phase 1 + Phase 2 would exceed 20 GETs, the status is `DATA_GATE_COMBINED_BUDGET`. It states the exact count needed and executes nothing. No longer collector is launched.

**Not requested in 008-M:**

- filing documents or exhibits;
- older `filings.files` pages;
- filing index pages, daily or full indexes, Feed archives, bulk files and RSS;
- any price, market, on-chain or news source.

**Receipts and terminal status.**

- Receipt contract: `edgar-metadata-plan-008M.json` (`receipt_contract`).
- Each phase writes `receipts.ndjson`, `raw/NN.body` and `STOPPED.json`, with reason `COMPLETED`, `no_retry`, and matching reads and bytes.

## 4. Per-accession timing contract

### 4.1 Availability classes

Classes are evaluated after the EFTS ↔ submissions cross-checks below. Times are ET unless stated otherwise. `dA` is the acceptance date.

| Condition | Class |
|---|---|
| Acceptance missing (`''`) | `UNRESOLVED_MISSING_ACCEPTANCE` |
| `dA` is not an EDGAR business day, or the time is outside 06:00:00–22:00:59 | `UNRESOLVED_OUTSIDE_EDGAR_HOURS` |
| Time ≤ 17:30:00 and filing date = `dA` (transmission necessarily commenced by the cutoff) | **`REGULAR_WINDOW_ASSUMED_LAG`** |
| Time ≤ 17:30:00 and filing date ≠ `dA` (adjusted, or inconsistent) | `UNRESOLVED_FILING_DATE_ADJUSTED_OR_INCONSISTENT` |
| Time > 17:30:00 and filing date ∈ {`dA`, next business day} (commencement unknown; may be disseminated next business day) | `UNRESOLVED_AFTER_1730_DISSEMINATION_AMBIGUOUS` |
| Time > 17:30:00, any other filing date | `UNRESOLVED_FILING_DATE_ADJUSTED_OR_INCONSISTENT` |

The cross-checks run first. Their results are all UNRESOLVED and counted:

| Check | Class |
|---|---|
| Accession not in `filings.recent`, and a `filings.files` page covers its date (the follow-up URL is listed, not fetched) | `UNRESOLVED_NOT_IN_RECENT` |
| Accession not found, and no `filings.files` page covers its date | `UNRESOLVED_NOT_FOUND` |
| None of its CIKs was fetched | `UNRESOLVED_NOT_FETCHED` |
| Two fetched bodies disagree | `UNRESOLVED_SOURCE_CONFLICT` |
| Form differs from `8-K` | `UNRESOLVED_FORM_MISMATCH` |
| Filing date differs between sources | `UNRESOLVED_SOURCE_DATE_MISMATCH` |
| Item set differs between sources | `UNRESOLVED_ITEMS_MISMATCH` |

**EDGAR business days.** Weekdays except:

- the frozen 2024–2026 federal holidays;
- the SEC-announced EDGAR closures of 2025-01-09, 2025-12-24 and 2025-12-26.

A closure announced later cannot create an acceptance on a closed day, so it cannot affect the REGULAR class.

**Only `REGULAR_WINDOW_ASSUMED_LAG` rows carry decision times.** For them:

- **ASSUMED** public availability = acceptance + 90 min. This is unverified. It is the largest lag that keeps 008's decision day for every such row. It is not tuned on any outcome.
- **Decision** = the next 00:00 UTC at or after acceptance + 90 min. This always equals `dA` + 1 day at 00:00 UTC: acceptance by 17:30 ET is at most 22:30 UTC (EST), so the margin is ≥ 90 min.
- **Entry proxy** = the close of the 00:00–01:00 UTC candle, observed at 01:00 UTC.
- `p008m.py calendar-check` verifies the decision mapping on every business day of the window. The minimum margin is exactly 5,400 s.

### 4.2 Reading `acceptanceDateTime` (undocumented timezone)

There are two candidate readings:

- **ET_LOCAL_DIGITS:** ET wall-clock digits, with the trailing `Z` ignored.
- **TRUE_UTC.**

The decision rule is outcome-blind:

1. **Calibration rows.** Use every registrant filing in the fetched bodies with:
   - a frozen form list;
   - filing date 2024-01-01..2026-12-31;
   - a non-empty acceptance that is not exactly midnight;
   - no conflict between bodies.
2. **Inside count.** For each reading, count the rows that fall inside the EDGAR window (weekday, 06:00:00–22:00:59 ET). EDGAR accepts filings only then, so the wrong reading shifts 4–5 h worth of morning or evening filings outside it.
3. **Choice.** Choose the reading with more rows inside, if all three hold:
   - at least 50 rows;
   - at least 99 % of rows inside under that reading;
   - a margin of at least max(5, ⌈2 % · n⌉) rows over the other reading.
4. **Consistency.** Under the chosen reading, at least 20 rows must have business-day acceptances ≤ 17:30, and at least 98 % of them must have filing date = acceptance date.

Otherwise the status is `DATA_GATE_TIMEZONE`.

## 5. Enumeration health contract (Phase 1; all checks before any total is accepted)

**Health checks:**

- `timed_out` is exactly `false` on every page. Missing counts as a failure.
- `_shards` is an object with integer `total`, `successful` and `failed`:
  - `failed` = 0;
  - `failures` is absent or empty;
  - `total`, `successful` ≥ 1;
  - `successful` + `skipped` = `total`.
- `hits.total.relation` = `eq`.
- The total is stable across pages.
- Pages before the last hold exactly 100 hits. Pages fetched = ⌈total/100⌉, or one more if that page is empty.
- There are no duplicate `_id` values. The unique count equals the total.

**Malformed responses** gate as `DATA_GATE_ENUMERATION_SCHEMA`. This covers:

- the JSON itself;
- the hits or `_source` structure (`adsh`, `ciks`, `file_date`, `form`, `items`);
- documents of one accession that disagree on file date, filer CIKs or items.

**A zero-hit search is valid.** It gives `NO_PHASE2_NEEDED_EMPTY_PRIMARY_SET` and then `METADATA_ACCEPTED_EMPTY_PRIMARY_SET`.

**Exclusions** are counted:

- form `8-K/A` and any form other than `8-K`;
- `file_date` outside the window.

**Scope.** Completeness is only of the frozen literal query in today's index. It does not cover:

- all SOL-treasury financings;
- historical searchability;
- removed or corrected filings.

The `query` echo is recorded with `from` removed. It is not a gate, because its per-page fields are undocumented.

## 6. Event label and decision-time classification gate

**Label.** Every primary row is `PHRASE_MATCHED_ITEM_3_02_8K` with class `UNVERIFIED_DATA_GATED`.

Its returns would test an association with phrase-matched Item 3.02 filings, **not** verified mandate-driven market buying. Phase-1 items and file descriptions never upgrade a row. A fixture plants a "securities purchase agreement (closing subject to conditions)" and a "token purchase agreement, in-kind locked SOL via OTC"; both stay unverified proxies.

**Codebook.** It is frozen here and not executed: it needs one document GET per matched primary document. `metadata` reports the exact `documents_needed` and the URL rule `https://www.sec.gov/Archives/edgar/data/{int(cik)}/{adsh without dashes}/{name after the colon in the EFTS _id}`.

**Evidence scope.** Only the documents of the accession itself, as accepted. Earlier accessions of the same issuer may be used only if their own decision time precedes this one. Never used:

- later 8-Ks, including closing announcements;
- 10-Q, 10-K or later prospectuses;
- press, on-chain data or prices.

A past trade is never conditioned on a closing or purchase learned later.

**Classes**, for the Item 3.02 sale reported in the accession:

| Class | Rule |
|---|---|
| `AGREEMENT_PENDING` | An executed purchase or subscription agreement with closing pending ("expected to close", "subject to … closing conditions"), and no closing reported. |
| `CLOSED_CASH` | A past-tense closing with stated cash proceeds, and no digital-asset consideration in that sale. |
| `IN_KIND_OTC_LOCKED` | Consideration includes SOL or other tokens (in-kind, locked or staked); or proceeds or assets are tied to OTC or locked-token purchases from named counterparties. |
| `MIXED` (cash + in-kind) and `UNKNOWN` | Everything else, including phrase matches only in boilerplate, risk factors or unrelated exhibits. Treated as unknown. |

**Independent flags.**

- `SOL_USE_STATED`: proceeds are explicitly to acquire SOL.
- `OPEN_MARKET_STATED`: open-market or exchange purchases are stated explicitly.

The strongest decision-time subset is `CLOSED_CASH ∧ SOL_USE_STATED`. Even then, venue (unless `OPEN_MARKET_STATED`), dollar size, market impact and the absence of a speed race remain hypotheses.

**Execution**, if root ever approves a document stage:

- deterministic text rules frozen before retrieval and tested on synthetic texts;
- any conflict gives `UNKNOWN`;
- no manual or model judgement unless separately pre-registered and blind to prices.

## 7. Comparator rule (causal, as-of)

**Roles:**

- `COMPARATOR_SAME_ISSUER_CANDIDATE`: a non-3.02 phrase-matched 8-K sharing a CIK with some primary.
- `COMPARATOR_OTHER_ISSUER_UNTIMED`: every other non-3.02 filing. These are counted, never timed: this is the broad comparator, relabelled honestly.

A candidate is `ELIGIBLE_ASOF` only when both hold:

- it is itself `REGULAR_WINDOW_ASSUMED_LAG`;
- at least one primary of a shared CIK is `REGULAR_WINDOW_ASSUMED_LAG` with a **strictly earlier decision**.

Other outcomes:

- otherwise: `INELIGIBLE_NO_EARLIER_RESOLVED_PRIMARY`;
- a candidate whose own availability is unresolved: `UNRESOLVED_AVAILABILITY`.

**Why this is causal.** An issuer's later primaries never make an earlier comparator eligible. The fetch set (primary CIKs) only decides which filings can be timed. Eligibility at time t uses information up to t.

**Limits.**

- It cannot separate attention from capital causally: comparator 8-Ks may themselves announce SOL purchases.
- Issuers whose first treasury event predates 2025 are truncated by the window.

## 8. Commands, outputs and statuses

```
PY=/Users/thomasou/Github/RSCH/quant-platform/.venv/bin/python
D=/Users/thomasou/sol-research-staging-20261115/data
M=$D/sol-treasury-raise-flow-20261115/protocol-008M
$PY -B -I $M/test_p008m.py --protocol-dir $M --work <NEW_EMPTY_DIR> --out <NEW_DIR>/synthetic-tests-008M-root.json      # fixtures
$PY -B -I $M/mutate_p008m.py --protocol-dir $M --work <NEW_EMPTY_DIR> --out <NEW_DIR>/mutation-sensitivity-008M-root.json # optional
# only after P0 and root review: Phase 1 with root's own capture tool -> $M/edgar-metadata-008M/phase1-run-001
$PY -B -I $M/p008m.py plan2    --data-root $D --inputs $M/protocol-008M-inputs.json --out $M/plan2-out-001
# only if plan2 status is PHASE2_PLAN_READY: run plan2-out-001/phase2-request-plan-008M.json -> $M/edgar-metadata-008M/phase2-run-001
$PY -B -I $M/p008m.py metadata --data-root $D --inputs $M/protocol-008M-inputs.json --out $M/metadata-out-001
```

**Outputs.** Every output directory must be new.

- `plan2` writes `plan2-status-008M.json` and `phase2-request-plan-008M.json`.
- `metadata` writes `metadata-008M.json` and, only when a `METADATA_ACCEPTED_*` status is reached, `accessions-008M.csv`. The CSV has one row per accession with:
  - role, label, CIKs, items, documents and `doc_types`;
  - `phrase_in_8k_body`;
  - the acceptance fields;
  - the availability class;
  - for REGULAR rows only: assumed availability, decision and entry proxy;
  - for comparators: as-of status.

**Status precedence.** Statuses are evaluated in this order:

1. `DATA_GATE_EVIDENCE_PINS`
2. `DATA_GATE_PHASE1_NOT_RETRIEVED` (the current state)
3. `DATA_GATE_UA_PREREQUISITE` (Phase 1 receipts)
4. `DATA_GATE_PHASE1_CAPTURE`
5. `DATA_GATE_ENUMERATION_SCHEMA`
6. `DATA_GATE_ENUMERATION_HEALTH`
7. `DATA_GATE_ENUMERATION_BUDGET`
8. `DATA_GATE_COMBINED_BUDGET`
9. `plan2` ends here, with `PHASE2_PLAN_READY` or `NO_PHASE2_NEEDED_EMPTY_PRIMARY_SET`
10. `DATA_GATE_PHASE2_NOT_RETRIEVED`
11. `DATA_GATE_UA_PREREQUISITE` (Phase 2 receipts)
12. `DATA_GATE_PHASE2_CAPTURE` (receipts must equal the re-derived plan exactly)
13. `DATA_GATE_COMBINED_BUDGET` (actual sums and spacing)
14. `DATA_GATE_SUBMISSIONS_SCHEMA` (including a body `cik` ≠ the requested CIK)
15. `DATA_GATE_TIMEZONE`
16. One of the accepted statuses:
    - `METADATA_ACCEPTED_ASSUMED_LAG_SCREEN_ONLY`
    - `METADATA_ACCEPTED_NO_RESOLVED_PRIMARY`
    - `METADATA_ACCEPTED_EMPTY_PRIMARY_SET`

**Best possible outcome.** `METADATA_ACCEPTED_ASSUMED_LAG_SCREEN_ONLY` admits only one next target: a **current-vintage association screen with an ASSUMED lag**. This is a different exploratory target, not verified point in time. It needs a separately frozen, root-approved outcome stage, which is not prepared here. The tradable mechanism stays DATA GATED.

**Likely gate.** The number of distinct primary CIKs is unknown until Phase 1, so a budget gate is plausible: for example, 5 pages + 16 issuers > 20. plan2 then states the exact GETs needed and nothing more is fetched.

## 9. Fixtures (synthetic only; not evidence about real data or power)

`test_p008m.py`: 47 checks across 34 synthetic cases. p008m.py runs in fresh processes, in the same order root would run it (plan2, then metadata).

**Availability classes.** All 52 planted baseline accessions (31 targeted cases plus 21 other-issuer comparators) get exactly their planted role, class and as-of status. Cases covered:

- regular-window rows, including both DST edges and the 17:30:00 boundary;
- late transmission or acceptance after 17:30 with a same-day or next-day date;
- an adjusted date;
- a before-cutoff acceptance with a next-day date;
- an EDGAR closure day and an acceptance at 05:30;
- missing acceptance; not in recent; not found; not fetched (co-registrant);
- conflicting co-registrant bodies;
- form, date and item mismatches.

**Comparators.** Before the first primary, the same decision day and after it. An earlier primary that was unresolved does not qualify.

**Timezone reading.** The same world encoded as true UTC is detected, and its table is identical apart from the raw acceptance field. An ambiguous world gates, and so does a world with too few calibration rows.

**Search health.** Each of these gates:

- `timed_out` true, or missing;
- a failed shard, listed shard failures, an inconsistent shard sum, or missing `_shards`;
- relation `gte`;
- a changing total;
- a duplicate id or a missing hit;
- a malformed `_source`;
- documents that disagree on filer.

A valid zero-hit search and a no-primary universe pass. An unplanned Phase-2 retrieval gates.

**Budget and capture.**

- 1 page + 19 CIKs = 20 passes; 1 + 20 gates before Phase 2.
- An over-time combined capture gates.
- So do: a missing phase; a partial capture (run directory without receipts); user-agent attestation; short spacing; a redirect; swapped order; an extra request; an issuer mismatch; malformed acceptance; evidence pins.

**Invariants.**

- Permanent gates are always DATA GATED.
- No outcome-like keys appear.
- Unresolved rows never carry a decision.
- Fresh-process outputs are identical.
- The calendar margin is ≥ 5,400 s.
- The ET conversion equals zoneinfo at 3,920 classifier points and at every hour of 2024–2026.
- The validator contains no network import.

**Sensitivity.** `mutate_p008m.py` applies 8 seeded one-line mutants; every one fails at least one check, and the unmodified code passes all checks:

- as-of from any primary;
- `timed_out` ignored;
- shards ignored;
- cutoff at 22:00;
- date consistency ignored;
- timezone always ET;
- fetching every issuer;
- UA attestation ignored.

**Runtimes.** See `synthetic-tests-008M-001.json` and the freeze record. None of these is native macOS 3.13.5; root's native replay decides.

## 10. What 008-M cannot show, and what comes later

**It cannot show:**

- dissemination or indexing times;
- verified event classes;
- that proceeds bought SOL, or where;
- dollar size, impact or a speed race;
- any return, cost or PnL.

**SOL stays the traded asset.** There is no equities or prediction-market pivot.

**Any later confirmation window must:**

- be separately frozen;
- be genuinely unused;
- be backed by decision-time evidence.

Previously inspected SOL and BTC prices remain exposed. Root owns real metadata retrieval and any later financial execution.
