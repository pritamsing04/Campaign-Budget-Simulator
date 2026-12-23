"""Render the historical reports from the same aggregates as the CSV exports."""

import pandas as pd

from .source import SOURCE_PAGE

ARM_NAMES = {
    "control": "No email",
    "mens_email": "Men’s email",
    "womens_email": "Women’s email",
}


def _table(headers, rows) -> str:
    def line(values):
        return "| " + " | ".join(str(value) for value in values) + " |"

    return "\n".join([line(headers), line(["---"] * len(headers)), *(line(row) for row in rows)])


def render_eda(
    arms: pd.DataFrame, by_purchase: pd.DataFrame, numeric: pd.DataFrame,
    categories: pd.DataFrame,
) -> str:
    arm_table = _table(
        ["Assignment", "Assigned", "Share", "Purchases", "Purchase rate", "Visits", "Visit rate"],
        [
            (ARM_NAMES[a.arm], f"{a.n_assigned:,}", f"{a.n_assigned / arms.n_assigned.sum():.2%}",
             f"{a.conversions:,}", f"{a.conversion_rate:.3%}", f"{a.visits:,}", f"{a.visit_rate:.3%}")
            for a in arms.itertuples(index=False)
        ],
    )
    numeric_table = _table(
        ["Feature", "Assignment", "Missing", "Mean", "SD", "P25", "Median", "P75"],
        [
            (r.feature, ARM_NAMES[r.arm], r.missing, f"{r.mean:.2f}", f"{r.sample_sd:.2f}",
             f"{r.p25:.2f}", f"{r.median:.2f}", f"{r.p75:.2f}")
            for r in numeric.itertuples(index=False)
        ],
    )
    category_cells = {
        (r.feature, r.level, r.arm): f"{r.customer_count:,} ({r.customer_share:.2%})"
        for r in categories.itertuples(index=False)
    }
    category_table = _table(
        ["Feature", "Level", *ARM_NAMES.values()],
        [
            (feature, level, *(category_cells.get((feature, level, arm), "0 (0.00%)")
                               for arm in ARM_NAMES))
            for feature, level in categories[["feature", "level"]].drop_duplicates()
            .itertuples(index=False, name=None)
        ],
    )
    spend_table = _table(
        ["Assignment", "Assigned", "$0 count", "$0 share", "Total", "Mean", "Median",
         "P95", "P99", "Positive-only median", "Max"],
        [
            (ARM_NAMES[a.arm], f"{a.n_assigned:,}", f"{a.zero_spend_count:,}", f"{a.zero_spend_rate:.3%}",
             f"${a.total_spend:,.2f}", f"${a.mean_spend:.2f}", f"${a.median_spend:.2f}",
             f"${a.p95_spend:.2f}", f"${a.p99_spend:.2f}",
             "—" if pd.isna(a.median_positive_spend) else f"${a.median_positive_spend:.2f}",
             f"${a.max_spend:.2f}")
            for a in arms.itertuples(index=False)
        ],
    )
    purchase_table = _table(
        ["Assignment", "Purchased", "Customers", "Share of arm", "$0 count",
         "Total spend", "Share of arm spend", "Mean within group", "Median within group"],
        [
            (ARM_NAMES[r.arm], "Yes" if r.conversion else "No", f"{r.customer_count:,}",
             f"{r.customer_share:.3%}", f"{r.zero_spend_count:,}", f"${r.total_spend:,.2f}",
             "—" if pd.isna(r.share_of_arm_spend) else f"{r.share_of_arm_spend:.2%}",
             f"${r.mean_spend:.2f}", f"${r.median_spend:.2f}")
            for r in by_purchase.itertuples(index=False)
        ],
    )
    means = numeric.groupby("feature")["mean"]
    min_mean, max_mean = means.min(), means.max()

    return f"""# Full-experiment EDA

Run `python -m campaign_budget experiment` after Phase 1 ingestion to regenerate this report. The unit is one assigned customer. All {arms.n_assigned.sum():,} Phase 1 records are included.

## Assignment and two-week outcomes

{arm_table}

## Pre-campaign characteristics

Recency is months since last purchase. History is dollars spent in the preceding year. Each categorical feature has zero missing values in each arm. The numeric missing counts are shown below.

{numeric_table}

{category_table}

Mean recency ranges from {min_mean["recency"]:.2f} to {max_mean["recency"]:.2f} months across arms. Mean historical spend ranges from ${min_mean["history"]:.2f} to ${max_mean["history"]:.2f}. The categorical distributions show small differences in observed shares. Chance imbalances are expected under random assignment. These descriptive checks do not adjudicate individual imbalances or establish the exact assignment mechanism.

## Two-week post-campaign spend

{spend_table}

The overall means and percentiles include every assigned customer and retain zeroes. The positive-only median is descriptive. Compare the overall median and upper quantiles with the positive-spend median and maximum to see the concentration at zero and the right tail.

{purchase_table}

The purchase groups describe where the spend came from. Group membership is measured after assignment, so within-group means and medians are descriptive. Full-experiment EDA stays outside feature, model, campaign and policy tuning.
"""


def render_readout(primary: pd.DataFrame, arms: pd.DataFrame) -> str:
    lift_table = _table(
        ["Assigned campaign", "Email purchases / assigned", "No-email purchases / assigned",
         "Email rate", "No-email rate", "Lift (pp)", "Pointwise 95% CI (pp)"],
        [
            (ARM_NAMES[r.campaign], f"{r.conversions_email:,} / {r.n_email:,}",
             f"{r.conversions_control:,} / {r.n_control:,}", f"{r.conversion_rate_email:.3%}",
             f"{r.conversion_rate_control:.3%}", f"{r.estimate:+.3f}",
             f"[{r.ci_lower:+.3f}, {r.ci_upper:+.3f}]")
            for r in primary.itertuples(index=False)
        ],
    )
    secondary_table = _table(
        ["Assignment", "Visits / assigned", "Visit rate", "Spend per assigned customer"],
        [
            (ARM_NAMES[a.arm], f"{a.visits:,} / {a.n_assigned:,}", f"{a.visit_rate:.3%}",
             f"${a.mean_spend:.3f}")
            for a in arms.itertuples(index=False)
        ],
    )

    return f"""# Historical email experiment

Hillstrom’s randomized experiment tracks purchases, visits, and spend for two weeks after the campaign. The analysis includes all {arms.n_assigned.sum():,} assigned customers. Random assignment supports interpreting each email-minus-control contrast as an effect of **assignment** in this experiment’s customer population and response window. The comparison does not identify an effect among customers who opened or received the message, or establish how a new audience would respond. The exact allocation mechanism and delivery compliance are unverified. [MineThatData challenge]({SOURCE_PAGE})

## Primary outcome · conversion

{lift_table}

Both point estimates are positive. Each interval is a pointwise 95% Newcombe interval (method 10, based on the two Wilson score intervals). The comparisons reuse the same control customers, so the estimates are related. The intervals have no simultaneous coverage claim and do not test a difference between the two emails. When an interval spans zero with both negative and positive values, both a decrease and an increase remain compatible with the data at this level. [Newcombe (1998)](https://pubmed.ncbi.nlm.nih.gov/9595617/)

## Secondary outcomes · visits and spend

{secondary_table}

Mean spend divides total post-campaign spend by everyone assigned to each arm, including customers who spent nothing. The [EDA](experiment_eda.md) breaks down spend by purchase status for description only because purchase occurs after assignment.

The targeting campaign remains the predeclared `mens_email` versus no email regardless of the historical ordering. The featured send budget remains 20%. These full-experiment summaries stay outside feature, model, and policy tuning.

Reproduce from the project root with `python -m campaign_budget experiment`. See the [primary CSV](../exports/experiment_results.csv), [secondary CSV](../exports/experiment_secondary.csv), and [export contract](export_contract.md).
"""
