# Campaign decision memo

Run these commands at the repository root with the project's Python environment active.

```sh
python -m campaign_budget memo --campaign mens_email --budget 20 --provider mock --out docs/memos/mens_email_20.md
python -m campaign_budget memo --campaign mens_email --budget 40 --provider mock --out /tmp/campaign-budget-memo-40.md
```

The CLI defaults to `mock` and works offline. Select `mens_email` and an integer
budget of 10, 20, 30, 40 or 50. Supply a Markdown file path for `--out`. For
`example.md` the companion is `example.json`. For a filename without the
`.md` suffix, the CLI writes Markdown to the exact path and appends `.json`
for the companion.

## Reading and checking the result

1. Open the [featured mock memo](memos/mens_email_20.md). Read the action and
   its evidence IDs first. The historical purchase lift uses the full experiment,
   in percentage points. The targeting comparisons use the held-out men's
   email and control customers, in purchases per 1,000 eligible customers.
   The two analyses share customers and answer different questions.
2. Open the [JSON result](memos/mens_email_20.json). Read
   `result.proposed_action`, then match `result.historical` and each
   `result.comparisons` entry to a record in `evidence_packet` by `evidence_id`.
   Each claim lists its exact field keys, effect unit and interval interpretation.
   The packet supplies the values, units per field, status and method.
   Counts are integers. Decimal strings preserve the full CSV precision.
   Missing bounds are JSON null and a dash in the table.
3. Match each ID to [experiment_results.csv](../exports/experiment_results.csv)
   or [policy_results.csv](../exports/policy_results.csv). Compare the signed
   policy-minus-comparator effects and bounds to three decimal places. Multiply
   historical rate fractions by 100 to display percentages. Historical lift is
   already in percentage points and realized budget is already a percentage.
   Decisions use the unrounded bounds.
4. For the default scenario expect 1,704 sends among 8,524 eligible customers.
   Uplift and recency both have intervals spanning zero versus no send. Random
   has sparse diagnostic bounds, so the memo withholds rollout. At 40%, expect
   3,409 sends among the same 8,524 eligible. Random has a usable positive
   interval versus no send and both direct comparisons with random span zero.
   Check the [Phase 4 reconciliation](../powerbi/reconciliation.md) for every
   displayed contrast at both budgets.
5. Compare `shasum -a 256 exports/experiment_results.csv exports/policy_results.csv`
   with `evidence_packet.sources` and `shasum -a 256 docs/memos/mens_email_20.md`
   with `markdown_sha256`. These hashes identify the source snapshots and
   matching Markdown. Regenerate the memo when the canonical inputs change.

## Decision rule

Only an `ok` pointwise 95% interval is usable. A strictly positive lower
bound supports the named policy over its comparator. A strictly negative
upper bound supports the comparator. Reverse a contrast by negating the
estimate and replacing [L, U] with [−U, −L]. A bound equal to zero fails
the strict test. Sparse bounds serve as diagnostics. Unavailable rows
retain their estimates with empty bounds.

- **Choose a policy** (`recommend_uplift`, `recommend_recency`, or
  `recommend_random`) when all three oriented lower bounds are positive
  for that policy versus no send and versus each competitor.
- **Consider a simple baseline** (`option_random` or `option_recency`) when
  no policy qualifies as a winner and a baseline has supported incremental
  purchases versus no send. Report the unresolved choice and all paired
  contrasts. Random takes precedence if both qualify because it needs no
  purchase-history ranking.
- **Withhold rollout** (`withhold_rollout`) in all remaining cases, including
  a positive uplift-versus-no-send interval with unresolved direct evidence
  and no supported baseline. Gather more randomized evidence.

The historical result cannot establish a targeting winner. Each contrast
has its own interval, without a simultaneous coverage guarantee. The
outcome is purchases. Profit requires send costs and margin inputs.
See the [export contract](export_contract.md) and [policy methodology](policy_methodology.md).

## Optional paid provider

Only `--provider openai` sends an API request. Use it with authorization for
the expense and access to a model that supports strict JSON Schema on the
[Responses API](https://developers.openai.com/api/docs/guides/structured-outputs/).
The adapter uses Python's standard library. In macOS zsh, provide the model
identifier and enter the key at a hidden prompt in the current shell.
[OpenAI API key setup](https://developers.openai.com/api/docs/quickstart/)

```zsh
export CAMPAIGN_BUDGET_OPENAI_MODEL="your-available-structured-output-model"
read -rs "OPENAI_API_KEY?OpenAI API key: "
export OPENAI_API_KEY
python -m campaign_budget memo --campaign mens_email --budget 20 --provider openai --out /tmp/campaign-budget-openai.md
unset OPENAI_API_KEY
```

Only the evidence packet, instructions, output schema, model and request
settings go in the request body. The key is sent in the authorization header.
The request sets `store: false`. The generator saves validated references and
approved limitation codes, excluding credentials, raw replies and request
headers. Keep secrets in environment variables.

Each attempt uses a 15-second socket timeout. Transient connection failures
and HTTP 408, 409, 429, 500, 502, 503 or 504 can trigger two retries after
one and two seconds. A retry can incur another charge. Credential problems,
TLS verification failures, other HTTP errors, incomplete responses, refusals,
responses over 256 KiB, malformed JSON and invalid claims stop the command.
Check the CLI exit code before using an artifact. Validation finishes before
publication, so a failed validation leaves any previous pair in place.
To recover, check the input contract and model configuration. Run mock
explicitly to reproduce the local decision.

## Offline checks

```sh
python -m unittest discover -s tests -p 'test_memo.py' -v
python -m unittest discover -s tests -v
```

These tests simulate the HTTPS transport. They check claims against the CSVs,
byte repeatability, policy winners in both contrast directions, unsupported
inference, incorrect claims and response errors.
