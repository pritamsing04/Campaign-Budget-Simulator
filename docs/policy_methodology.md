# Held-out policy methodology

## Fixed training and rankings

The campaign is men’s merchandise email and the outcome is purchase in the two-week response window. The two logistic pipelines train on the development portion of their own assignment arms. The pipelines independently standardize recency and historical spend, one-hot encode historical spend band, ZIP-area category and channel, and pass the three binary historical flags through. Unseen category levels are ignored. The source contract requires complete predictors. The split, allowlist, and original historical readout come from earlier phases.

Both pipelines use scikit-learn 1.7.2 and L2-regularized logistic regression with `lbfgs`, `C=1`, an intercept, no class weights, tolerance `1e-8`, at most 2,000 iterations and `random_state=42`. Fitting and prediction use one numerical thread and a sparse encoded design. The [frozen decision log](../planning/phase-3.md) records these choices before holdout outcome access. [scikit-learn 1.7.2 logistic regression](https://scikit-learn.org/1.7/modules/generated/sklearn.linear_model.LogisticRegression.html)

| Policy | Fixed ranking |
| --- | --- |
| `uplift` | Predicted purchase probability under men’s email minus predicted purchase probability under control, descending. Ascending customer key breaks exact ties. |
| `recency` | Months since last purchase, ascending. Ascending customer key breaks ties. The sorter places missing recency last; the pinned release rejects missing values. |
| `random` | Sort stable keys ascending, then permute their positions using NumPy 2.2.6 `Generator(PCG64(1729)).permutation(N)`. |

A common budget sends to the first `floor(N * budget_pct / 100)` customers in each policy ranking. Tiers are 10%, 20%, 30%, 40%, and 50%. The featured tier is 20%. Each customer has one row, one rank per policy, and one decision per policy and tier. The masks are nested by construction and checked at evaluation.

The ignored local file `data/processed/policy_scores.csv` contains keys, recency, two predicted probabilities, their difference, 1-based ranks, and Boolean send masks. The command writes it before calling the evaluator-only interface. The score artifact includes no realized assignment or outcome. Probability predictions describe the fitted arm-specific response models. An individual difference is a ranking score. Causal performance is evaluated separately using randomized outcomes.

## Assignment and estimator

Hillstrom reports selecting approximately thirds at random for two emails and no email. The source does not specify exact quotas, stratification, clustering, or delivery compliance. The working design assumes exchangeable customer assignment to men’s email or no email, consistency of the assigned treatment, and no interference. The audience excludes the women’s arm. [Original MineThatData challenge](https://blog.minethatdata.com/2008/03/minethatdata-e-mail-analytics-and-data.html)

Condition on the eligible holdout customers, the development data and fitted rankings, and the realized arm counts. Phase 1 sorted each arm by a separate deterministic hash ordering of source row and took a fixed number from that ordering. Under the approximation that these orderings behave as independent uniform permutations, each compatible holdout allocation has the same within-arm split probability, so conditional exchangeability follows from the original exchangeable design. Exact exchangeability with the fixed hash orders is unverified and compatible allocations can be constrained if those orders are held fixed. The propensity and intervals use the random-permutation approximation. The source gives no contradictory evidence about the original design.

Set `T=1` for men’s email, `T=0` for control, `Y=1` for a purchase, and `d=1` for a policy send. Use the same `N`, `p=n_email/N`, and `1-p=n_control/N` for every comparison. The inverse-probability-weighted estimates are:

```text
policy value      = mean(d*T*Y/p + (1-d)*(1-T)*Y/(1-p))
no-send value     = mean((1-T)*Y/(1-p))
policy increment  = mean(d*(T*Y/p - (1-T)*Y/(1-p)))
A minus B rate    = mean((d_A-d_B)*(T*Y/p - (1-T)*Y/(1-p)))
```

The rate denominator is the eligible cohort, including people outside the send set. Multiply the contrast rate by 1,000 for purchases per 1,000 eligible or by `N` for the estimated difference in cohort purchases. Estimates can be negative and cohort totals can be fractional.

## Paired pointwise interval

For A minus B use `a=d_A-d_B`. The rate estimate equals the treated mean of `aY` minus its control mean. Compute `s_email²/n_email + s_control²/n_control` using within-arm sample variances of `aY`, with degrees of freedom `n_arm-1`. The paired contrast makes overlapping decisions cancel before computing variance. Center a two-sided normal interval on the rate using the 0.975 normal quantile, then scale both endpoints by 1,000. Under complete randomization the exact variance also subtracts the finite-population variance of the transformed individual effects `a(Y(1)-Y(0))` divided by `N`. That term is nonnegative and unidentifiable from observed outcomes. Omitting it gives a variance estimate conservative in expectation under that design. Normal coverage is approximate and can be poor with few contributing events. [Finite-population Neyman variance](https://arxiv.org/abs/1702.08615)

The interval addresses assignment uncertainty for the fixed audience and rankings under the working design. It excludes refitting, future audiences, and budget selection after seeing results. Differences between targeting policies are evaluated with the direct paired intervals.

- `ok` means each arm has at least five nonzero observed `aY` values and positive sample variance, or that identical masks give a structural zero with [0, 0] bounds and sufficient arm sizes.
- `sparse` means the total estimated variance is positive but either arm has fewer than five nonzero observed `aY` values or zero sample variance. Keep the estimate and display the bounds as diagnostic, with a visible sparse label.
- `unavailable` means either arm has fewer than two customers or nonidentical masks have zero estimated variance. Keep the estimate and leave both bounds blank. A missing arm prevents evaluation altogether.

## Worked arithmetic fixture

In key order, use `T=(1,1,0,0)`, `Y=(1,0,1,0)`, `N=4`, and `p=0.5`. A sends to rows 1 and 4; B sends to rows 2 and 3. No-send value is `2/4 = 0.5`. Under A, the treated purchaser in row 1 and control purchaser in row 3 both contribute, so its value is `4/4 = 1.0`. Under B, neither purchaser contributes, so its value is zero. A’s increment is +0.5 and B’s is −0.5. The A-minus-B difference is +1.0 purchases per eligible customer, or +1,000 per 1,000 eligible. This fixture checks arithmetic. A separate unequal-arm fixture checks the paired sample variance and interval.
