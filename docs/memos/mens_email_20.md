# Men’s email decision memo · 20% send budget

Provider mode `mock`

**Withhold rollout at this budget.** No targeting policy has a usable interval entirely above zero versus no send. Gather more randomized purchase evidence. Sparse comparisons cannot support the decision, even when both diagnostic bounds are positive.

Decision evidence `pol:mens_email:20:uplift:no_send`, `pol:mens_email:20:recency:no_send`, `pol:mens_email:20:random:no_send`.

## Historical experiment

Men’s email recorded 267 purchases among 21,307 assigned (1.253%). No email recorded 122 among 21,306 (0.573%). Purchase lift was +0.681 percentage points (pointwise 95% interval +0.501 to +0.864). Positive effect supported for this contrast. `exp:mens_email:conversion_lift_pp`.

Randomized assignment to men’s email versus no email over the observed two-week window. The full experiment uses a pointwise Newcombe interval based on Wilson scores.

## Holdout scenario

At a requested 20%, each targeting policy sends to 1,704 of 8,524 eligible customers (19.99% realized). The holdout has 4,262 men’s-email and 4,262 no-email assignments. `pol:mens_email:20:uplift:no_send`.

Each row shows the policy minus its comparator in purchases per 1,000 eligible customers. Only rows marked `ok` have usable pointwise intervals.

### Incrementality versus no send

| Policy | Comparator | Estimate | 95% bounds | Status | Interpretation | Evidence |
| --- | --- | ---: | ---: | --- | --- | --- |
| Uplift | No send | +1.642 | -0.360 to +3.645 | ok | Positive and negative effects are both compatible with the interval. | `pol:mens_email:20:uplift:no_send` |
| Recency | No send | +1.642 | -0.654 to +3.938 | ok | Positive and negative effects are both compatible with the interval. | `pol:mens_email:20:recency:no_send` |
| Random | No send | +2.816 | +0.979 to +4.653 | sparse | Sparse events. These bounds are diagnostic only. | `pol:mens_email:20:random:no_send` |

### Direct policy comparisons

| Policy | Comparator | Estimate | 95% bounds | Status | Interpretation | Evidence |
| --- | --- | ---: | ---: | --- | --- | --- |
| Uplift | Recency | +0.000 | -2.682 to +2.682 | ok | Positive and negative effects are both compatible with the interval. | `pol:mens_email:20:uplift:recency` |
| Uplift | Random | -1.173 | -3.650 to +1.303 | ok | Positive and negative effects are both compatible with the interval. | `pol:mens_email:20:uplift:random` |
| Recency | Random | -1.173 | -3.649 to +1.303 | ok | Positive and negative effects are both compatible with the interval. | `pol:mens_email:20:recency:random` |

## Method and limitations

Fixed, development-trained uplift and prespecified recency and random rankings. The men’s-email/control holdout uses inverse-probability weighted effects and paired Neyman normal intervals under the working exchangeability and split assumptions.
Intervals are pointwise. They do not give joint coverage across comparisons or budgets.

- The holdout intervals condition on the frozen rankings. They exclude model refitting uncertainty.
- Future audiences may respond differently. Check transportability in a fresh randomized campaign.
