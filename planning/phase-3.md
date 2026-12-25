# Phase 3 decisions

## Workspace and freeze

Use the project root identified by `campaign_budget/access.py` and the relative `planning/` directory established in Phase 1. No path overrides or applicable repository instructions were found. The Phase 1 embedded and sidecar manifests agreed, the data dictionary matched the feature allowlist, and the split counts and hard quality checks passed. The Phase 2 historical export and its contract were reviewed separately. The choices below were recorded before accessing any holdout conversion labels in Phase 3.

## Models and send decisions

- Fit separate men’s email and control logistic models using only their respective development customers, sorted by ascending customer key. Each pipeline standardizes `recency` and `history` with an arm-specific StandardScaler and one-hot encodes `history_segment`, `zip_code`, and `channel` with all levels and `handle_unknown="ignore"`. Pass `mens`, `womens`, and `newbie` through as binary features. The pinned release allows no missing predictor values.
- Use scikit-learn 1.7.2, L2-regularized `LogisticRegression` with `solver="lbfgs"`, `C=1.0`, an intercept, no class weights, `tol=1e-8`, `max_iter=2000`, and `random_state=42`. Use one numerical thread for fitting and prediction. No tuning or alternative models.
- Score only the combined men’s email and control holdout features. Rank `uplift` by predicted men’s email purchase probability minus predicted control purchase probability, descending. Rank `recency` by increasing months since purchase. Break both ties by ascending customer key. For `random`, sort keys ascending, then permute positions with NumPy `Generator(PCG64(1729)).permutation(N)`. This seed is dedicated to the random policy.
- Freeze one ranking per policy. At budgets 10, 20, 30, 40, and 50 percent, take the first `(N * budget_pct) // 100` customers. The featured budget is 20 percent. Persist probabilities, ranks, and all masks in the ignored local score artifact before reading evaluation labels. Each key has one decision per policy and budget, with nested send masks.

## Evaluation design and uncertainty

Hillstrom describes randomly choosing approximately one third of customers for each of the men’s email, women’s email, and no-email arms. This supports randomized assignment. The source gives no details about allocation quotas, blocks, clustering, or the randomization mechanism. Working assumptions are exchangeability across individual customers within the eligible pair conditional on counts, no interference, consistent assignment and outcome measurement, and an effectively uniform within-arm Phase 1 split. No documented source detail contradicts those assumptions. [Original MineThatData challenge](https://blog.minethatdata.com/2008/03/minethatdata-e-mail-analytics-and-data.html)

Phase 1 used independent arm-specific hash orderings of source-row position with a fixed seed. It used no outcomes or predictors to split. If the orderings are treated as independent uniform random permutations, conditioning on the development rows and labels, remaining audience, and realized holdout arm counts preserves exchangeability of the remaining assignments under an originally exchangeable design. With a fixed deterministic hash ordering, exact conditional exchangeability is not guaranteed. The analysis uses the random-permutation approximation for the split and labels the resulting inference as approximate. This assumption is not established by arm-size balance. Selection decisions use individual customer keys, and the source has no cluster identifier.

Use realized `p_email = n_email / N` and the same audience and probabilities for all comparisons. Compare each policy to no-send, then compare each pair as one contrast on the same customers. Use the Horvitz–Thompson inverse-probability estimate and a 95 percent pointwise Neyman normal interval with arm-specific sample variances of the paired contrast outcome. No adjustment for searching the grid, refitting, or extrapolating to other audiences. [Neyman variance under complete randomization](https://arxiv.org/abs/1702.08615)

Freeze the sparse rule at fewer than **five nonzero contrast outcomes** `a_i * Y_i` in either observed assignment arm, or zero sample variance in either arm, when total estimated variance is positive. Such rows are `sparse` and retain their numeric bounds as approximate diagnostics. Use `unavailable` with blank bounds when either arm has fewer than two customers or the variance is zero for a nonidentical mask comparison. Identical masks with at least two customers per arm have a structural zero effect and exact [0, 0] bounds. Missing arms stop evaluation.

## Numerical implementation verification

The first run emitted NumPy dense matrix-product warnings on this Apple Silicon host. The warnings reproduced on synthetic finite inputs. The same feature design is now passed to the same frozen solver as a sparse matrix. This was a numerical implementation correction after the first run. The maximum absolute prediction changes were below `5e-11`, all ranks and masks were identical, and the aggregate CSV was byte-identical. The corrected command passes with runtime warnings promoted to errors. [NumPy macOS matrix-product issue](https://github.com/numpy/numpy/issues/28687)

## Observed results and acceptance

Development used 17,045 men’s email customers and 17,044 control customers, with 208 and 99 conversions respectively. The score-only and evaluator interfaces matched exactly on 8,524 holdout keys, with zero overlap with development. The holdout contained 4,262 customers in each eligible arm (`p_email=0.5`), with 59 observed men’s email purchases and 23 observed control purchases. The budget counts were 852, 1,704, 2,557, 3,409, and 4,262 sends in increasing tier order.

| 20% policy | Comparator | Purchases per 1,000 eligible | Pointwise 95% interval | Cohort purchase difference | Status |
| --- | --- | ---: | ---: | ---: | --- |
| `uplift` | `no_send` | +1.642 | [−0.360, +3.645] | +14 | ok |
| `recency` | `no_send` | +1.642 | [−0.654, +3.938] | +14 | ok |
| `random` | `no_send` | +2.816 | [+0.979, +4.653] | +24 | sparse |
| `uplift` | `recency` | 0.000 | [−2.682, +2.682] | 0 | ok |
| `uplift` | `random` | −1.173 | [−3.650, +1.303] | −10 | ok |
| `recency` | `random` | −1.173 | [−3.649, +1.303] | −10 | ok |

The real export contains 25 `ok`, five `sparse`, and zero `unavailable` rows. The sparse rows are 10% uplift versus no-send, 10% random versus no-send, 10% uplift versus random, 20% random versus no-send, and 30% random versus no-send. No direct pairwise interval with `ok` status excludes zero in the grid.

- `python -m campaign_budget policies` and `python -W error::RuntimeWarning -m campaign_budget policies` produced byte-identical local scores and masks, aggregate CSV, and readout on rerun. The input database, manifest, and historical readout artifacts matched their pre-run digests.
- Independently joined the saved outcome-free masks to DuckDB holdout assignments and outcomes. Verified scope, customer grain, coverage, nesting, common send counts, 30 unique stable IDs, all signed differences and scales, and paired bounds using the sum-of-squares form of sample variance. Refit from reversed input rows and verified exact matches in all scores and rankings.
- `python -m unittest discover -s tests -v` passed 16 tests, including the worked example, larger unequal-arm paired interval fixture, zero outcomes, zero and all sends, identical masks, sign reversal, ties, input order, arm failures, and sparse/unavailable propagation. `python -m pip check` and `git diff --check` passed.
- Local score CSV SHA-256 `a76dd37b291b4b13edeae2b7dfbe55a3e2f65871ab0d469269b347a9181a4234`. Aggregate policy CSV SHA-256 `ba1a2aba446ad1d5ae90331d149e0900dc6d1e7d001a608974f1dd7aa7a11619`.
