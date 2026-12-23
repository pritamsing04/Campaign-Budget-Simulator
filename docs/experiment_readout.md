# Historical email experiment

Hillstrom’s randomized experiment tracks purchases, visits, and spend for two weeks after the campaign. The analysis includes all 64,000 assigned customers. Random assignment supports interpreting each email-minus-control contrast as an effect of **assignment** in this experiment’s customer population and response window. The comparison does not identify an effect among customers who opened or received the message, or establish how a new audience would respond. The exact allocation mechanism and delivery compliance are unverified. [MineThatData challenge](https://blog.minethatdata.com/2008/03/minethatdata-e-mail-analytics-and-data.html?m=0)

## Primary outcome · conversion

| Assigned campaign | Email purchases / assigned | No-email purchases / assigned | Email rate | No-email rate | Lift (pp) | Pointwise 95% CI (pp) |
| --- | --- | --- | --- | --- | --- | --- |
| Men’s email | 267 / 21,307 | 122 / 21,306 | 1.253% | 0.573% | +0.681 | [+0.501, +0.864] |
| Women’s email | 189 / 21,387 | 122 / 21,306 | 0.884% | 0.573% | +0.311 | [+0.150, +0.475] |

Both point estimates are positive. Each interval is a pointwise 95% Newcombe interval (method 10, based on the two Wilson score intervals). The comparisons reuse the same control customers, so the estimates are related. The intervals have no simultaneous coverage claim and do not test a difference between the two emails. When an interval spans zero with both negative and positive values, both a decrease and an increase remain compatible with the data at this level. [Newcombe (1998)](https://pubmed.ncbi.nlm.nih.gov/9595617/)

## Secondary outcomes · visits and spend

| Assignment | Visits / assigned | Visit rate | Spend per assigned customer |
| --- | --- | --- | --- |
| No email | 2,262 / 21,306 | 10.617% | $0.653 |
| Men’s email | 3,894 / 21,307 | 18.276% | $1.423 |
| Women’s email | 3,238 / 21,387 | 15.140% | $1.077 |

Mean spend divides total post-campaign spend by everyone assigned to each arm, including customers who spent nothing. The [EDA](experiment_eda.md) breaks down spend by purchase status for description only because purchase occurs after assignment.

The targeting campaign remains the predeclared `mens_email` versus no email regardless of the historical ordering. The featured send budget remains 20%. These full-experiment summaries stay outside feature, model, and policy tuning.

Reproduce from the project root with `python -m campaign_budget experiment`. See the [primary CSV](../exports/experiment_results.csv), [secondary CSV](../exports/experiment_secondary.csv), and [export contract](export_contract.md).
