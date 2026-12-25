# Men’s email targeting · held-out policy comparison

The three policies rank the same 8,524 eligible holdout customers
(4,262 assigned men’s email and 4,262 assigned control).
The estimated no-send value is 5.40 purchases per 1,000 eligible customers.

## Featured budget · 20%

Each policy selects 1,704 customers (19.99% realized).
Effects and intervals are in purchases per 1,000 eligible customers. Cohort purchases
are the estimated difference over all 8,524 customers.

| Policy | Comparator | Estimate | Pointwise 95% interval | Cohort purchases | Inference |
| --- | --- | ---: | ---: | ---: | --- |
| `uplift` | `no_send` | +1.64 | [-0.36, +3.64] | +14.0 | ok |
| `recency` | `no_send` | +1.64 | [-0.65, +3.94] | +14.0 | ok |
| `random` | `no_send` | +2.82 | [+0.98, +4.65] | +24.0 | sparse |
| `uplift` | `recency` | +0.00 | [-2.68, +2.68] | +0.0 | ok |
| `uplift` | `random` | -1.17 | [-3.65, +1.30] | -10.0 | ok |
| `recency` | `random` | -1.17 | [-3.65, +1.30] | -10.0 | ok |

No interpretable no-send interval at this budget excludes zero. No interpretable pairwise interval at this budget excludes zero. The no-send comparisons estimate incrementality.
The direct pairwise rows estimate the effect of switching between policies at the
same send count.

## Budget grid

The grid is a pointwise sensitivity display. It uses fixed rankings and no
adjustment for looking across tiers. The full output has 5 sparse and
0 unavailable comparisons. Sparse effects remain visible, with their
intervals treated as diagnostics. See the [full export](../exports/policy_results.csv)
for the bounds at every tier.

| Budget | Sends | Uplift − no send | Recency − no send | Random − no send | Uplift − recency | Uplift − random | Recency − random |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 10% | 852 | +1.17 (sparse) | +0.47 | +0.47 (sparse) | +0.70 | +0.70 (sparse) | +0.00 |
| 20% | 1,704 | +1.64 | +1.64 | +2.82 (sparse) | +0.00 | -1.17 | -1.17 |
| 30% | 2,557 | +2.11 | +1.88 | +3.52 (sparse) | +0.23 | -1.41 | -1.64 |
| 40% | 3,409 | +2.11 | +3.05 | +4.69 | -0.94 | -2.58 | -1.64 |
| 50% | 4,262 | +3.99 | +4.22 | +5.16 | -0.23 | -1.17 | -0.94 |

Positive interpretable no-send intervals appear at 40% (random), 50% (uplift, recency, random). No interpretable pairwise interval excludes zero across the grid.

The two fitted probability predictions feed the individual uplift ranking.
Causal policy effects are estimated separately from the randomized holdout
outcomes under the working allocation and split assumptions. The intervals
cover assignment uncertainty for the fixed audience and rankings under that
approximation. They do not account for refitting, new audiences, or selecting
a budget from the grid.

Reproduce with `python -m campaign_budget policies`. See the [methodology](policy_methodology.md),
[export contract](export_contract.md), and [separate historical readout](experiment_readout.md).
