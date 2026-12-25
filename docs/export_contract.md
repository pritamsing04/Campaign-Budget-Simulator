# Historical experiment export contract

Regenerate both UTF-8, headered CSVs with `python -m campaign_budget experiment`. Version 1 uses the pinned Phase 1 snapshot. The population value `full_experiment` means each comparison uses every assigned row in its named email and control arms, across both analysis splits. It does not pool email arms. Both rows reuse the same control customers.

## `exports/experiment_results.csv`

Exactly two rows in this version, one per campaign versus no email, ordered men’s then women’s. The listed order is the CSV column order. All fields are required.

| Column | Type and supported value or unit |
| --- | --- |
| `schema_version` | Integer `1` |
| `evidence_id` | Unique stable string `exp:{campaign}:conversion_lift_pp` |
| `campaign` | `mens_email` or `womens_email` |
| `reference_arm` | `control` |
| `population` | `full_experiment` |
| `metric` | `conversion_lift_pp` |
| `confidence_level` | Fraction `0.95` |
| `interval_method` | `newcombe_wilson_method_10`, two-sided and pointwise |
| `n_email`, `n_control` | Positive integer, all assigned customers in each arm |
| `conversions_email`, `conversions_control` | Integer, purchasers in the two-week window, between zero and the arm denominator |
| `conversion_rate_email`, `conversion_rate_control` | Fraction in [0, 1], conversions divided by assigned customers |
| `estimate` | Percentage points, 100 × (email rate − control rate) |
| `ci_lower`, `ci_upper` | Endpoints in percentage points, lower first |

To calculate the interval, obtain ordinary 95% Wilson score limits `L_e, U_e` and `L_c, U_c` for the two arm proportions `p_e` and `p_c`, without continuity correction. For `d = p_e − p_c`, the lower bound is `d − sqrt((p_e − L_e)^2 + (U_c − p_c)^2)`. The upper bound is `d + sqrt((U_e − p_e)^2 + (p_c − L_c)^2)`. Multiply each endpoint by 100 for export. The method handles zero events with nonempty denominators. Empty or missing arms stop export. Shared-control intervals are pointwise, with no multiplicity adjustment or simultaneous coverage claim. [Newcombe (1998), method 10](https://pubmed.ncbi.nlm.nih.gov/9595617/)

## `exports/experiment_secondary.csv`

One descriptive row per assigned arm, ordered by `arm` with supported values `control`, `mens_email`, and `womens_email`. This file carries secondary summaries and the arm-level conversion counts needed to reconcile the primary estimates.

| Columns | Type and supported value or unit |
| --- | --- |
| `schema_version`, `population` | Integer `1` and `full_experiment` |
| `arm` | Assignment arm, unique in this export |
| `n_assigned`, `conversions`, `visits`, `zero_spend_count` | Integer customer counts |
| `conversion_rate`, `visit_rate`, `zero_spend_rate` | Fractions with `n_assigned` as the denominator |
| `total_spend` | Dollars summed over all assigned customers during the two-week window |
| `mean_spend` | Dollars per assigned customer, including zeroes |
| `median_spend`, `p95_spend`, `p99_spend`, `max_spend` | Dollars, over all assigned customers. Percentiles use continuous interpolation. |
| `median_positive_spend` | Dollars, conditional on positive spend. Descriptive and blank if there are no positive values. |

These exports are for the historical readout. The predeclared targeting workflow uses the separate Phase 1 development and holdout interfaces.

## `exports/policy_results.csv`

Generate with `python -m campaign_budget policies`. Version 1 has 30 rows, one for each campaign, budget, policy, and comparator. Rows are ordered by ascending budget, followed by `uplift`, `recency`, and `random` each versus `no_send`, then `uplift` versus `recency`, `uplift` versus `random`, and `recency` versus `random`. Fields appear in the order below.

| Column | Type and supported values or unit |
| --- | --- |
| `schema_version` | Integer `1` |
| `evidence_id` | Unique stable ID `pol:{campaign}:{budget_pct}:{policy}:{comparator}` |
| `campaign` | `mens_email` |
| `population` | `holdout_mens_email_control` |
| `budget_pct` | Integer percentage 10, 20, 30, 40, or 50 |
| `policy` | `uplift`, `recency`, or `random` |
| `comparator` | `no_send`, `recency`, or `random` in the ordered comparisons above |
| `metric` | `incremental_purchases_per_1000_eligible` |
| `n_eligible`, `n_email`, `n_control` | Integer holdout counts. The same cohort and arm counts apply to all rows. |
| `p_email` | Fraction `n_email / n_eligible` |
| `send_count` | Integer floor of `n_eligible * budget_pct / 100` for the named policy. A targeting comparator uses the same count, and `no_send` uses zero. |
| `realized_send_pct` | Percentage, `100 * send_count / n_eligible` |
| `estimate` | Named policy minus comparator, in incremental purchases per 1,000 eligible customers. Positive favors the named policy. |
| `ci_lower`, `ci_upper` | Pointwise bounds in the same units as `estimate`. Both blank only when `inference_status=unavailable`. |
| `estimated_incremental_purchases` | Signed cohort purchase difference, `estimate * n_eligible / 1000`. Retain fractional and negative values. |
| `confidence_level` | Fraction `0.95` |
| `interval_method` | `neyman_paired_normal`; identical masks can yield a structural zero interval. |
| `inference_status` | `ok`, `sparse`, or `unavailable` |

A negative pairwise value means fewer estimated purchases under the named policy than under the comparator. For `sparse` rows, show the estimate and clearly distinguish the diagnostic bounds from interpretable intervals. For `unavailable` rows, show the estimate with no interval. The aggregate file contains no customer identifiers, scores, or masks. See the [policy methodology](policy_methodology.md) for the working design and status thresholds.
