# Data and metric definitions

## Population and observation window

Kevin Hillstrom describes randomly selecting roughly one third of recent buyers for each merchandise email and one third for no email. Customers had purchased in the previous year. The response window covers the two weeks after assignment. Exact quotas, blocking, delivery and compliance remain unverified. [Original challenge](https://blog.minethatdata.com/2008/03/minethatdata-e-mail-analytics-and-data.html?m=0) · [Acquisition and pinned bytes](setup.md)

The original grain is one record per assigned customer according to the publisher. The CSV lacks a customer ID. The release has 64,000 complete rows and 1,072 groups of identical records covering 7,634 rows. Different people may share every recorded value. Retaining all rows preserves the experiment counts. Repeated people or clusters cannot be identified independently. The stable `customer_key` combines the verified SHA-256 with a colon and the 1-based data-row ordinal `source_row`.

## Local snapshot

`data/processed/campaign.duckdb` has one `customers` row and one `customer_splits` row per key. Join on `customer_key` and check matching `arm`. The `data_dictionary` table records types and roles. `data_quality_results` records counts, severity and status. `ingestion_metadata` stores the manifest mirrored in `data/processed/ingestion_manifest.json`. [Schema](../sql/schema.sql) · [Field definitions](../sql/data_dictionary.sql) · [Checks](../sql/data_quality_checks.sql)

| Fields | Interpretation | Use |
| --- | --- | --- |
| `recency`, `history`, `history_segment` | Months since purchase, prior-year dollars and their band | Model inputs |
| `mens`, `womens`, `newbie` | Prior-year merchandise indicators and new-customer flag | Model inputs |
| `zip_code`, `channel` | Area category and prior purchase channel | Model inputs |
| `segment` → `arm` | `Mens E-Mail` → `mens_email`, `Womens E-Mail` → `womens_email`, `No E-Mail` → `control` | Assignment |
| `conversion`, `visit`, `spend` → `post_campaign_spend` | Purchase and site-visit indicators and response-window dollars | Outcomes |
| `customer_key`, `source_row`, `split` | Identity, record order and analysis membership | Workflow and joins |

Only the eight pre-campaign fields above enter the models. The pinned input requires the exact ordered header, arm labels and counts, complete fields, binary flags and responses, and finite nonnegative dollar amounts. Cross-field diagnostics such as purchase without a visit are recorded separately. [Release decisions](../planning/phase-1.md)

## Two analysis populations

Within each arm, sort by SHA-256 of the ASCII string `campaign-budget-split-v1:42:<arm>:<source_row>`, breaking ties by numeric source row. Take the first `floor(4n/5)` for development. The remaining customers form the holdout. Only arm and ordinal affect rank at a fixed seed.

- `historical_experiment()` includes all three arms across both splits. Conversion is the primary outcome. Visits and mean dollars per assigned customer include everyone. Purchaser-only spend conditions on a post-assignment event and serves a descriptive purpose.
- `development_model_input()` supplies pre-campaign features, key, assignment and conversion for men’s email and control. `holdout_scoring_input()` supplies just features and key for the same two arms. The scoring file freezes rankings and masks locally before `holdout_evaluation_data()` exposes assignments and outcomes to the evaluator. These local interfaces depend on researcher discipline. The historical and policy populations overlap. [Access functions](../campaign_budget/access.py)

## Units and uncertainty

| Quantity | Computation and grain |
| --- | --- |
| Conversion rate | Purchasers / assigned, stored as a fraction and displayed as a percentage |
| `conversion_lift_pp` | 100 × (email rate − no-email rate), percentage points per campaign, pointwise 95% Newcombe interval from Wilson scores |
| Requested budget | Integer percent of all eligible holdout customers, 10 through 50 in steps of 10 |
| Sends and realized budget | `k = floor(N × budget_pct / 100)` per policy, `100k/N` percent. This counts simulated selections. |
| Policy contrast | Estimated additional purchasers per 1,000 eligible, first policy minus comparator. Multiply by `N/1000` for estimated cohort purchases. No send selects nobody. |
| Direct comparison | Subtract masks on the same customers before computing uncertainty. Shared sends cancel. Each estimate has its own paired pointwise 95% Neyman normal interval when available. |

Under exchangeable assignment and an approximately random within-arm split, use the conditional probability `p = n_email/N = 0.5`. With purchase indicator `Y` and send-mask difference `a`, the contrast equals 1,000 times the difference in arm means of `aY`. This is the inverse-probability-weighted estimate with the observed arm shares. The denominator includes customers outside the send lists.

An `ok` row supports interpretation subject to the design assumptions. With fewer than five nonzero contributions in either arm or zero arm variance, positive total variance yields `sparse` diagnostic bounds. Insufficient sample size or zero variance for differing masks yields `unavailable` and blank bounds. Identical masks give a structural zero for sufficiently large arms. Pointwise coverage excludes simultaneous claims across budgets and model refitting uncertainty. [Estimator details](policy_methodology.md) · [Exact CSV fields and IDs](export_contract.md) · [Decision rubric](memo.md#decision-rule)
