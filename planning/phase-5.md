# Phase 5 · Traceable decision memos

## Scope and design

The implementation directory is the repository root resolved by
`campaign_budget.access.PROJECT_DIR`. The planning directory is `planning/`.
This phase consumes the existing [version 1 contract](../docs/export_contract.md)
and the [Power BI reconciliation](../powerbi/reconciliation.md). The canonical
experiment and policy facts remain the source, so the memo can run offline
without a Power BI installation, database, customer list or ranking files.

- Extract the existing Phase 4 schema, ID, cohort, contrast, arithmetic and
  interval checks into a shared aggregate reader. Validate both whole files
  before invoking a provider. Preserve source precision and hash the same
  bytes that were parsed. Keep one historical row and six selected policy
  rows with denominators, methods, status and units. A historical Wilson-based
  interval has a derived usable status. Policy status is copied from the CSV.
- Keep the provider response restricted to references, interpretations, action
  and approved limitation codes. Normalize comparison order and check every
  field against local evidence. A provider can choose approved limitations.
  It cannot introduce a new quantity or write factual narrative. Generate
  the Markdown locally and embed the packet, result and Markdown digest in
  the matching JSON. Mock is deterministic and requires no network.
- Follow the [decision rule](../docs/memo.md#decision-rule) at the requested
  tier. Require usable positive lower bounds versus no send and both rivals,
  including reversed contrasts. Random, then recency, are the simple fallback
  options when their no-send evidence qualifies and the choice remains open.
  Otherwise withhold rollout. Keep pointwise evidence separate from joint
  certainty, profit and extrapolation to fresh audiences.

## Verification

The [featured 20% mock memo](../docs/memos/mens_email_20.md) and
[companion](../docs/memos/mens_email_20.json) use the checked-in snapshots.

- At 20%, the decision is `withhold_rollout`. The no-send intervals for
  `pol:mens_email:20:uplift:no_send` and `pol:mens_email:20:recency:no_send`
  span zero. The positive bounds for `pol:mens_email:20:random:no_send`
  are sparse diagnostics. The full-experiment lift comes from
  `exp:mens_email:conversion_lift_pp` and plays no role in policy selection.
- At 40%, the decision is `option_random`. The random increment has a usable
  positive interval. Both `pol:mens_email:40:uplift:random` and
  `pol:mens_email:40:recency:random` span zero. The budget was chosen for
  reconciliation with Phase 4.
- Ran both documented mock commands and repeated each in a temporary
  directory. Both pairs reproduced byte for byte. Reconciled the evidence IDs,
  signed estimates and bounds for all seven claims in each run to the exports
  and checked both source hashes and the Markdown digest. The CLI rejected
  25%, women's email, and missing OpenAI configuration with nonzero exit
  codes and no newly published files.
- The shared reader initially left a stale Power BI row-count reference.
  Updated it to count the validated budget groups. The full offline suite
  then passed all 29 tests, including the 10 memo checks and Phase 4 parity.
- Exercised the OpenAI adapter with simulated HTTP responses, including
  request inspection, refusal/error handling, malformed output, retry caps
  and redaction. The 7-record packet includes aggregate fields and source
  hashes. The fixture token appears only in the authorization header.
  A live request needs separate paid authorization. Live model availability,
  schema acceptance, latency, service behavior and cost remain unverified.
