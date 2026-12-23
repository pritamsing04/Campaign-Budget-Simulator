# Full-experiment EDA

Run `python -m campaign_budget experiment` after Phase 1 ingestion to regenerate this report. The unit is one assigned customer. All 64,000 Phase 1 records are included.

## Assignment and two-week outcomes

| Assignment | Assigned | Share | Purchases | Purchase rate | Visits | Visit rate |
| --- | --- | --- | --- | --- | --- | --- |
| No email | 21,306 | 33.29% | 122 | 0.573% | 2,262 | 10.617% |
| Men’s email | 21,307 | 33.29% | 267 | 1.253% | 3,894 | 18.276% |
| Women’s email | 21,387 | 33.42% | 189 | 0.884% | 3,238 | 15.140% |

## Pre-campaign characteristics

Recency is months since last purchase. History is dollars spent in the preceding year. Each categorical feature has zero missing values in each arm. The numeric missing counts are shown below.

| Feature | Assignment | Missing | Mean | SD | P25 | Median | P75 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| history | No email | 0 | 240.88 | 252.74 | 65.30 | 156.66 | 325.17 |
| history | Men’s email | 0 | 242.84 | 260.36 | 63.58 | 157.22 | 325.22 |
| history | Women’s email | 0 | 242.54 | 255.33 | 65.04 | 160.09 | 326.82 |
| recency | No email | 0 | 5.75 | 3.50 | 2.00 | 5.00 | 9.00 |
| recency | Men’s email | 0 | 5.77 | 3.51 | 2.00 | 6.00 | 9.00 |
| recency | Women’s email | 0 | 5.77 | 3.51 | 2.00 | 6.00 | 9.00 |

| Feature | Level | No email | Men’s email | Women’s email |
| --- | --- | --- | --- | --- |
| channel | Multichannel | 2,606 (12.23%) | 2,577 (12.09%) | 2,579 (12.06%) |
| channel | Phone | 9,327 (43.78%) | 9,240 (43.37%) | 9,454 (44.20%) |
| channel | Web | 9,373 (43.99%) | 9,490 (44.54%) | 9,354 (43.74%) |
| history_segment | 1) $0 - $100 | 7,612 (35.73%) | 7,724 (36.25%) | 7,634 (35.69%) |
| history_segment | 2) $100 - $200 | 4,836 (22.70%) | 4,691 (22.02%) | 4,727 (22.10%) |
| history_segment | 3) $200 - $350 | 4,044 (18.98%) | 4,090 (19.20%) | 4,155 (19.43%) |
| history_segment | 4) $350 - $500 | 2,124 (9.97%) | 2,097 (9.84%) | 2,188 (10.23%) |
| history_segment | 5) $500 - $750 | 1,652 (7.75%) | 1,597 (7.50%) | 1,662 (7.77%) |
| history_segment | 6) $750 - $1,000 | 622 (2.92%) | 644 (3.02%) | 593 (2.77%) |
| history_segment | 7) $1,000 + | 416 (1.95%) | 464 (2.18%) | 428 (2.00%) |
| mens | 0 | 9,519 (44.68%) | 9,568 (44.91%) | 9,647 (45.11%) |
| mens | 1 | 11,787 (55.32%) | 11,739 (55.09%) | 11,740 (54.89%) |
| newbie | 0 | 10,611 (49.80%) | 10,621 (49.85%) | 10,624 (49.68%) |
| newbie | 1 | 10,695 (50.20%) | 10,686 (50.15%) | 10,763 (50.32%) |
| womens | 0 | 9,638 (45.24%) | 9,558 (44.86%) | 9,622 (44.99%) |
| womens | 1 | 11,668 (54.76%) | 11,749 (55.14%) | 11,765 (55.01%) |
| zip_code | Rural | 3,139 (14.73%) | 3,243 (15.22%) | 3,181 (14.87%) |
| zip_code | Surburban | 9,625 (45.18%) | 9,501 (44.59%) | 9,650 (45.12%) |
| zip_code | Urban | 8,542 (40.09%) | 8,563 (40.19%) | 8,556 (40.01%) |

Mean recency ranges from 5.75 to 5.77 months across arms. Mean historical spend ranges from $240.88 to $242.84. The categorical distributions show small differences in observed shares. Chance imbalances are expected under random assignment. These descriptive checks do not adjudicate individual imbalances or establish the exact assignment mechanism.

## Two-week post-campaign spend

| Assignment | Assigned | $0 count | $0 share | Total | Mean | Median | P95 | P99 | Positive-only median | Max |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| No email | 21,306 | 21,184 | 99.427% | $13,908.33 | $0.65 | $0.00 | $0.00 | $0.00 | $88.37 | $499.00 |
| Men’s email | 21,307 | 21,040 | 98.747% | $30,311.69 | $1.42 | $0.00 | $0.00 | $29.99 | $66.98 | $499.00 |
| Women’s email | 21,387 | 21,198 | 99.116% | $23,038.11 | $1.08 | $0.00 | $0.00 | $0.00 | $94.71 | $499.00 |

The overall means and percentiles include every assigned customer and retain zeroes. The positive-only median is descriptive. Compare the overall median and upper quantiles with the positive-spend median and maximum to see the concentration at zero and the right tail.

| Assignment | Purchased | Customers | Share of arm | $0 count | Total spend | Share of arm spend | Mean within group | Median within group |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| No email | No | 21,184 | 99.427% | 21,184 | $0.00 | 0.00% | $0.00 | $0.00 |
| No email | Yes | 122 | 0.573% | 0 | $13,908.33 | 100.00% | $114.00 | $88.37 |
| Men’s email | No | 21,040 | 98.747% | 21,040 | $0.00 | 0.00% | $0.00 | $0.00 |
| Men’s email | Yes | 267 | 1.253% | 0 | $30,311.69 | 100.00% | $113.53 | $66.98 |
| Women’s email | No | 21,198 | 99.116% | 21,198 | $0.00 | 0.00% | $0.00 | $0.00 |
| Women’s email | Yes | 189 | 0.884% | 0 | $23,038.11 | 100.00% | $121.89 | $94.71 |

The purchase groups describe where the spend came from. Group membership is measured after assignment, so within-group means and medians are descriptive. Full-experiment EDA stays outside feature, model, campaign and policy tuning.
