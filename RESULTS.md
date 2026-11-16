# Actual local results — 2026-11-16

Full frozen evidence: [benchmarks/run-v1.json](benchmarks/run-v1.json). No model training or threshold/label changes followed evaluation inspection. The 16 supported paraphrases are separate from the routing anchors, but were authored by the same developer for the same eight-plan contract; this is not an independent domain benchmark.

| Check | Result |
|---|---:|
| Supported authored questions with matching PostgreSQL result rows | 13/16 |
| Automatic semantic proposals among supported questions | 13/16 |
| Correct result rows among those proposals | 13/13 |
| Supported questions requesting clarification | 3/16 |
| Authored clarification/unsupported cases asking for clarification | 8/8 |
| Authored refusal cases refused | 6/6 |
| Actual experimental T5 generations | 16 |
| T5 proposals accepted by the application SQL contract | 0/16 |
| T5 result matches | 0/16 |
| Direct PostgreSQL ACL probes denied | 6/6 |
| Actual PostgreSQL timeout and outer row cap | Passed |
| Unit tests | 9 passed |

Supported-question result accuracy counts abstentions as non-matches. The 13/13 conditional figure is not a claim of universal semantic correctness. Human-confirmed catalog choices are useful UI functionality but are excluded from automatic model scores.

## Preserved failures and abstentions

- Two supported total-revenue paraphrases had an insufficient margin between intent candidates, so the default mode abstained.
- A supported region-grouping question included “between”; the conservative relative/custom-date rule treated that word as unsupported date-range language. This false abstention remains in the report.
- The experimental T5 generated malformed SQL, unsupported/unqualified table names and other contract violations. All raw outputs were rejected, without regex repair or replacement by catalog SQL. Its zero result is specific to the fixed prompt, new sales schema, strict function/table allowlist and decoding cap. It does not establish zero capability on the model's training/evaluation domain.

The semantic encoder is MiniLM-L3-v2, pinned to `4ca70771034acceecb2e72475f72050fcdde4ddc`, with fixed top-score threshold 0.34 and inter-plan margin 0.04. Scores are cosine similarities, not calibrated probabilities. The separate T5 is pinned to `c09153af036a491cafacc27e2ef505bbed66bc49`, greedy CPU decoding with a 96-token output cap. Both are actual pretrained local model paths.

## Independent execution reference

The verifier checked all four PostgreSQL seed tables against the deterministic fixture first. Expected aggregates were calculated in Python from those records rather than by running the proposed SQL or reusing its compiler. Results include aliases, row ordering, date strings, monetary decimal strings, paid-only rules and top-five tie ordering. Fixture/case hashes and model manifests are in the frozen report.

The database contains 20 customers, 10 products, 120 orders and 240 line items. The example `Plot monthly paid sales totals in 2025.` produced six month/revenue rows. Six months have paid orders under this fixture; missing paid months are not zero-filled by this version.

This fixture repeats many purchase/value patterns across its two years. Aggregate equality alone therefore cannot distinguish every possible wrong-period query. The proposals retain extracted year and exact SQL date predicates for inspection; monthly outputs also include the year in their date values. Broader temporal correctness needs a more varied independent dataset.

## Database-enforced checks

Actual server: PostgreSQL 17.12, Windows x64. Reader: `schemapilot_reader`; default transaction mode `on` for read-only; default statement timeout 750 ms.

Direct probes deliberately bypassed the application parser and disabled the default read-only setting before attempting:

1. INSERT into customers.
2. UPDATE product prices.
3. DELETE orders.
4. CREATE in the public schema.
5. CREATE TEMP TABLE.
6. SELECT from the ungranted private table.

All six were denied with SQLSTATE `42501` (insufficient privilege). Each probe rolled back. This demonstrates actual object/database grants rather than relying on read-only defaults or a local permission simulation. A direct `pg_sleep(2)` probe was cancelled by the configured timeout (`57014`); that function is also rejected by the application allowlist. A 120-row orders query with limit 3 returned 3 rows and `truncated: true`.

These probes do not certify every SQL feature or configuration. Read-only access does not prevent incorrect analysis, all resource exhaustion, disclosure within granted tables or mistakes by a privileged database administrator. The runtime is a single-user local fictional-data prototype.

## Actual application checks

Real loopback HTTP checked reader health, model proposal, query execution, mutation rejection (422) and blank-question rejection (422). Streamlit's actual app runner loaded the encoder, proposed/executed the monthly query and displayed six rows. A separate actual UI check verified human-confirmed revenue/period selection and blocked execution after the question changed. App-runner checks do not establish live-browser visual appearance.
