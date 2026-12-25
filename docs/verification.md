# Phase 6 reproduction record

**Pass for the local pipeline and the featured Desktop walkthrough.** A fresh run rebuilt both campaign effects, all 30 targeting contrasts and the 20% mock memo. Two Desktop edge cases are [pending](#desktop). The [isolated run instructions](setup.md#regenerate-in-an-empty-directory) and [independent checker](../scripts/verify_release.py) reproduce the numerical checks.

## Inputs and environment

- Source from Kevin Hillstrom, MineThatData, 2008. Used the previously acquired original `data/raw/hillstrom.csv`, 3,964,977 bytes. SHA-256 `0e5893329d8b93cefecc571777672028290ab69865718020c78c7284f291aece`. The verified bytes matched the release contract and both manifests. [Source post](https://blog.minethatdata.com/2008/03/minethatdata-e-mail-analytics-and-data.html?m=0) · [Original CSV](http://www.minethatdata.com/Kevin_Hillstrom_MineThatData_E-MailAnalytics_DataMiningChallenge_2008.03.20.csv) · [Acquisition history](../planning/phase-1.md)
- The publisher invites analysis and sharing findings. Explicit redistribution rights remain unverified. Phase 6 starts at the verified local bytes. Availability of the HTTP file endpoint remains dependent on the publisher.
- macOS-27.2.1-arm64-arm-64bit, Python 3.11.18. Used the existing activated environment. Dependency pins matched `python -m pip freeze`. `python -m pip install --no-index -r requirements.txt` found all pins installed. `python -m pip check` exited 0. [Pinned versions](../requirements.txt)
- duckdb==1.4.4, numpy==2.2.6, pandas==2.3.3, python-dateutil==2.9.0.post0, pytz==2025.2, six==1.17.0, tzdata==2025.2, scikit-learn==1.7.2, scipy==1.15.3, joblib==1.5.2, threadpoolctl==3.6.0.
- Two separate empty temporary output roots each received the package, SQL, tests and dependency pins. The source was passed by absolute path. Each run regenerated local customer artifacts, aggregate exports, report inputs and the memo. The saved PBIX and earlier screenshots are separately authored assets.

## Execution record

All commands used the repository’s existing CLI and the offline provider. `CSV` denotes the verified source and `RUN` the temporary project root. Run the last command from the original repository with the same environment active.

| Command | Exit | Status | Observed result |
| --- | ---: | --- | --- |
| `python -m campaign_budget ingest --csv "$CSV"` | 0 | Pass | `data/processed/campaign.duckdb` and `ingestion_manifest.json`, 64,000 keys |
| `python -m campaign_budget experiment` | 0 | Pass | [Two contrasts](../exports/experiment_results.csv), [three secondary rows](../exports/experiment_secondary.csv), [EDA](experiment_eda.md), [readout](experiment_readout.md) |
| `python -m campaign_budget policies` | 0 | Pass | Local `data/processed/policy_scores.csv`, [policy facts](../exports/policy_results.csv), [readout](policy_readout.md) |
| `python -m campaign_budget powerbi` | 0 | Pass | [Four aggregate imports](../powerbi/import/) and [reconciliation](../powerbi/reconciliation.md) |
| `python -m campaign_budget memo --campaign mens_email --budget 20 --provider mock --out docs/memos/mens_email_20.md` | 0 | Pass | [Markdown](memos/mens_email_20.md) and [JSON](memos/mens_email_20.json) |
| `python -m unittest discover -s tests -v` | 0 | Pass | All 29 tests, including sparse events, unavailable bounds, import failures and rejected memo claims |
| `python scripts/verify_release.py "$RUN" "$CSV"` | 0 | Pass | All keys, historical counts, policy masks and contrasts, import parity, seven memo claims and 15 byte-for-byte file comparisons |

## Source and split

All 11 required quality checks passed. All fields were complete, conversions and visits were binary, and response spend was finite and nonnegative. Three cross-outcome discrepancy counts were zero. The 1,072 identical-record groups contain 7,634 records. All remain in scope because identity is unobserved.

| Assignment | Development | Holdout | Assigned | Purchasers | Rate |
| --- | ---: | ---: | ---: | ---: | ---: |
| Men’s email | 17,045 | 4,262 | 21,307 | 267 | 1.253% |
| Women’s email | 17,109 | 4,278 | 21,387 | 189 | 0.884% |
| Control | 17,044 | 4,262 | 21,306 | 122 | 0.573% |
| Total | 51,198 | 12,802 | 64,000 | 578 | 0.903% |

The verifier reads the original CSV independently, rebuilds SHA-256 rankings with seed 42, applies the within-arm floor and compares each expected ordinal, key, assignment, split and purchase label by full outer join. Exactly one membership per key, full coverage and zero overlap. All five logical DuckDB tables matched after ordering every column. Physical database bytes differ across builds. [Key definition and ordering](data_dictionary.md)

## Historical arithmetic

The following query on the fresh database reproduces the counts in the preceding table.

```sql
SELECT arm, count(*) AS assigned, sum(conversion) AS buyers,
       100.0 * avg(conversion) AS purchase_pct
FROM customers
GROUP BY arm
ORDER BY arm;
```

- Men’s email gives `100 × (267/21307 − 122/21306)` = **+0.681 pp** [+0.501, +0.864].
- Women’s email gives `100 × (189/21387 − 122/21306)` = **+0.311 pp** [+0.150, +0.475].

The checker rebuilt Wilson limits from the counts and combined opposing distances in quadrature for Newcombe method 10. Counts, rate fractions, signed percentage-point lifts and both pointwise 95% endpoints agree with the [historical export](../exports/experiment_results.csv) to absolute tolerance 1e−10. The control is shared. Each comparison addresses assignment over two weeks.

## Policy arithmetic

Joined frozen masks by key to 4,262 men’s-email and 4,262 control holdout customers with 59 and 23 purchases respectively. All three rankings selected exactly 852, 1,704, 2,557, 3,409 and 4,262 customers at 10%, 20%, 30%, 40% and 50%. The featured 20% uses 1,704 / 8,524 = 19.99% after flooring.

The checker uses each observed purchase times the difference of two send flags, with a zero flag for no send. It computes both arm means and sample variances independently of the application. Equal arm sizes make the 20% uplift estimate `1000 × (13 − 6) / 4262 = 1.642`. The estimated cohort change is 14 purchases. Direct comparisons use signed contributions, so a shared selection cancels. The 95% half-width is `1.960 × 1000 × sqrt(s²_email/n_email + s²_control/n_control)` using the full normal quantile in code.

| Contrast at 20% | Nonzero contributions, email / control | Additional purchases per 1,000 eligible | Pointwise 95% bounds | Status |
| --- | ---: | ---: | ---: | --- |
| Uplift − no send | 13 / 6 | +1.642 | [−0.360, +3.645] | ok |
| Recency − no send | 16 / 9 | +1.642 | [−0.654, +3.938] | ok |
| Random − no send | 14 / 2 | +2.816 | [+0.979, +4.653] | sparse |
| Uplift − recency | 21 / 13 | 0.000 | [−2.682, +2.682] | ok |
| Uplift − random | 23 / 6 | −1.173 | [−3.650, +1.303] | ok |
| Recency − random | 18 / 11 | −1.173 | [−3.649, +1.303] | ok |

All 30 contrasts matched at absolute tolerance 1e−10. There are 25 usable rows, five sparse diagnostics and zero unavailable rows. The sparse random bounds cannot support rollout. Usable intervals versus no send and all direct comparisons span zero at 20%. The intervals are pointwise and condition on the frozen rankings. No joint winner, equivalence, profit or future performance follows. [Full-precision checks](../powerbi/reconciliation.md)

## Desktop

The Windows Desktop guest in UTM ran the [two-page report](../powerbi/Campaign%20Budget%20Simulator.pbix). The guest PBIX snapshot matched the repository file byte for byte. The four rebuilt files comprise two and 30 fact rows plus two campaign and five budget keys. Both fact CSVs exactly matched their canonical counterparts. The CLI validates every relationship key. I decoded the four embedded CSV literals in the available Power Query build model and compared the bytes to the clean imports. All four matched. The PBIX retains its embedded aggregate snapshot.

| Check | Status | Observation |
| --- | --- | --- |
| Experiment Results | Pass | Both campaign rows matched counts, assigned totals, rates, signs and interval endpoints. Keyboard navigation to the last column exposed +0.864 and +0.475 pp. |
| Budget Simulator at 20% | Pass | 19.99%, 8,524 eligible, 1,704 sends. Both tables matched the six comparisons above including the sparse flag. |
| Change to 40% | Pass | 39.99%, 8,524 eligible, 3,409 sends. All six rows matched the [40% table](../powerbi/reconciliation.md) at display precision. Random versus no send was +4.693 [+2.180, +7.205]. All statuses were usable. Every paired interval spanned zero. |
| Clear and restore | Pass | Clearing the selection blanked numeric values, leaving comparison headers and blank cards. Selecting 20% restored both sets of rows and all cards. |
| Explicit multiple selections | Pending | The report uses single selection. A separate copy with multi-select enabled is needed to test this state. |
| Unavailable intervals in Desktop | Pending | The real export has no such rows. The isolated Python fixture passed. The Desktop fixture still needs a disposable copy. |

Use the [Desktop procedure](../powerbi/build_report.md#verify-and-save) for remaining cases. The [historical capture](images/experiment.png) clips the last column at the saved width. The [20% capture](images/budget-20.png) shows both comparison tables. Both are crops of the original Windows Desktop screenshots. The 40% change was checked live. Its separate screenshot transfer failed.

## Memo and walkthrough

The mock result returned `withhold_rollout`. The verifier checked the signed estimates, bounds and field values against the CSVs, the status labels in Markdown, the source digests and Markdown digest, and all seven unique references in the [evidence packet](memos/mens_email_20.json). The historical reference is `exp:mens_email:conversion_lift_pp`. The six policy IDs use `pol:mens_email:20:` followed by `uplift:no_send`, `recency:no_send`, `random:no_send`, `uplift:recency`, `uplift:random` and `recency:random`.

The [demo](demo_script.md) follows both experiment rows, changes the shared budget, returns to 20% and traces the uplift row from [memo](memos/mens_email_20.md) to [CSV](../exports/policy_results.csv) and JSON. Spoken sections have 69, 97, 65 words respectively. At 130 words per minute that leaves about 13 seconds for page switches, slicer changes and the evidence lookup. The timing is a pacing estimate. I also ran the same mock command with `--budget 40` and a temporary destination. It exited 0 with `option_random`. The 20% memo remains the featured decision. The [interview notes](portfolio_notes.md) trace the experiment size, both denominators, fixed rankings, paired evaluation and action to these checks. The optional paid provider received no live request during this run.

## Portfolio checks

| Check | Status | Evidence |
| --- | --- | --- |
| Local navigation | Pass | Resolved relative links, heading fragments and both inline PNGs across the candidate Markdown, including URL-encoded PBIX paths. Inspected the crops at display size. |
| Git exclusions | Pass | Reviewed tracked and non-ignored candidate files using `git ls-files -co --exclude-standard`. No files under `data/` are tracked. `git check-ignore` covered the original CSV, DuckDB, sidecar, scores, environment and secrets files. Checked text for private paths, key patterns and row-key records. Checked visible PBIX members for row-level references. |
| Interview evidence | Pass | Reconciled the 64,000 assignments, 8,524 eligible customers, five budgets, 30 comparisons and seven cited facts with the tables and code. Checked the 40% switch in Desktop and followed the 20% claim through the offline artifacts. |
| Acquisition and sharing | Partial | Original analysis invitation and pinned source confirmed. Fresh download availability and explicit redistribution rights remain unverified. |

## Stable artifacts

The [checker](../scripts/verify_release.py) compares each generated file to its reference by SHA-256 and prints all 15 digests. All matched across the clean runs and working snapshot. The manifest and scores stay local. The scores contain customer-level rankings. The saved Desktop binary has a separate fingerprint since the CLI produces its inputs.

| File | SHA-256 |
| --- | --- |
| `data/processed/ingestion_manifest.json` | `fd3e7d726ae61953e08a9587e46b7adf85e39beaf1a3b0c16150d84f98ae6fa0` |
| `data/processed/policy_scores.csv` | `a76dd37b291b4b13edeae2b7dfbe55a3e2f65871ab0d469269b347a9181a4234` |
| `docs/experiment_eda.md` | `fcebba4fd6a0f0aa6a69ff31e402bafc3d39866c97498612c553088310a8cc55` |
| `docs/experiment_readout.md` | `40cd376d5cced9cf1b6b8df9b16e50560e38f1ed45c863f344698284e3d7e116` |
| `docs/memos/mens_email_20.json` | `b6240049cb3fabccdef4577a7b607fc5dc138ba8e5a900c3b9ed25c62214c8ba` |
| `docs/memos/mens_email_20.md` | `4f2f76afcd37e877adea3084e7a70d9bf4cf8e6d4a912419c516989df359ea11` |
| `docs/policy_readout.md` | `5bbb729eebc6445f9b08c5ae394f84db7de851af72ceee4dacbd3085b65a02a9` |
| `exports/experiment_results.csv` | `7444839a929b53d61e4c308e849ff9bbf563a4182a6ff53d085f7c93ab072ede` |
| `exports/experiment_secondary.csv` | `0dc9f656fa4efadf70baae8bac527240631d4d4dff0661a3cc942f95a0b1674f` |
| `exports/policy_results.csv` | `ba1a2aba446ad1d5ae90331d149e0900dc6d1e7d001a608974f1dd7aa7a11619` |
| `powerbi/Campaign Budget Simulator.pbix` | `cef2ca605f6b2f57572f6e56ebe40118d22bb424eba31d23a1b864f276170a0b` |
| `powerbi/import/dim_budget.csv` | `9f271f18486bcf482611b896d64f345fd9e469fff413e7a87955ed0e7303d67d` |
| `powerbi/import/dim_campaign.csv` | `843f7f9f3295a90e156b790a782550af38e2fa5fd285f2a3bc0ab53a98135b64` |
| `powerbi/import/experiment_results.csv` | `7444839a929b53d61e4c308e849ff9bbf563a4182a6ff53d085f7c93ab072ede` |
| `powerbi/import/policy_results.csv` | `ba1a2aba446ad1d5ae90331d149e0900dc6d1e7d001a608974f1dd7aa7a11619` |
| `powerbi/reconciliation.md` | `14293fa83652c49802a7b67f0f053936777c2d7b9fae6073dcb14c638b69bc59` |
