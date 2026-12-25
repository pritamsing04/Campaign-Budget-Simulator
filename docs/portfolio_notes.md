# Interview notes

## Opening answer

A retailer has room for one email per five customers. Both historical emails increased purchases on average. With 1,704 slots, the holdout cannot separate the three ways of picking customers. The random list looks strongest against no send, but two contributing control purchases make its interval too fragile for rollout. I would test the frozen policies again in a larger randomized audience. [Decision memo](memos/mens_email_20.md)

## Questions to expect

**What did randomization buy you?** Assignment helps balance pre-existing buying habits in expectation. Comparing all assigned customers preserves that design. Men’s email recorded 267 purchases in 21,307 assignments versus 122 in 21,306 controls. The +0.681 percentage-point difference covers two weeks. Both historical rows share the same controls. A claim about openers would condition on behavior after assignment. [Historical counts](../exports/experiment_results.csv)

**Why might a purchase model pick the wrong list?** A regular buyer can have high purchase probability under either assignment. I trained two logistic models on separate development arms, then ranked the difference between their predictions. That difference is a score for possible incremental response. Each customer reveals one outcome, so the individual causal effect stays unknown. [Frozen choices](../planning/phase-3.md)

**How do you evaluate a list that was never mailed as a group?** Freeze the lists before joining outcomes. For each selected purchaser observed under email, give credit proportional to the inverse email probability. Subtract the same weighted contribution under control. Each arm has 4,262 of 8,524 eligible people, giving a working probability of one half conditional on these counts. Uplift has 13 and six contributing purchases, so twice the difference gives 14 estimated additional purchases across the cohort. The source describes approximate thirds. The conditional calculation assumes exchangeable assignments, no interference and a split behaving like independent permutations within arms. [Independent arithmetic](verification.md#policy-arithmetic)

**Why equal counts?** Holding the audience and send volume constant isolates the effect of changing the list. The 20% ceiling rounds down to 1,704 for every policy. The shared customers matter for variance. A person selected by both policies contributes zero to their direct difference. Uplift and recency tie on estimated value and still have an interval of −2.682 to +2.682 per thousand. [Policy design](policy_methodology.md)

**Why withhold a policy with positive bounds?** There are fewer than five contributing events in one arm of random versus no send. The normal approximation is fragile there. Every usable direct interval spans zero. The rule requires support versus no send and both alternatives to name a winner. At 40%, random qualifies as a simple option while relative superiority stays unresolved. The featured tier stays fixed at 20%. Each interval covers one contrast. A new confirmatory experiment should predefine comparisons, audience, sample size and economics. [Decision rule](memo.md#decision-rule)

**Where does the language model fit?** The offline mock proposes a structured action with references. A local checker resolves each claim to aggregate evidence, enforces the decision rule and renders the numbers. Tests reject invented fields, wrong signs and invalid actions. The optional API adapter was exercised with simulated responses. [Provider tests](../tests/test_memo.py)

## Résumé bullets

- Reproduced a 64,000-customer randomized email experiment in Python and DuckDB, validating deterministic splits and computing purchase lift with pointwise 95% Newcombe intervals. [Reproduction](verification.md)
- Compared uplift, recency and seeded random targeting across five equal-volume budgets on 8,524 held-out customers using assignment-weighted estimates and paired intervals. [Results](../exports/policy_results.csv)
- Assembled a two-page Power BI Desktop report and traced a budget decision to seven aggregate evidence records through a validated offline memo. [Report checks](verification.md#desktop) · [Evidence](memos/mens_email_20.json)
