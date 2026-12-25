"""Run the frozen targeting workflow, then publish aggregate evaluation results."""

import json
from pathlib import Path
from tempfile import NamedTemporaryFile

import duckdb
import pandas as pd

from .access import (
    DATABASE, PROJECT_DIR, development_model_input, holdout_evaluation_data, holdout_scoring_input,
)
from .policy_evaluation import COMPARISONS, evaluate_policies, validate_decisions
from .policy_model import BUDGETS, CAMPAIGN, CONTROL, FEATURED_BUDGET, score_holdout
from .source import FEATURE_COLUMNS, HILLSTROM, ValidationError
from .splits import ALGORITHM


def _verify_inputs(database: Path) -> dict:
    sidecar = database.with_name("ingestion_manifest.json")
    if not database.is_file() or not sidecar.is_file():
        raise ValidationError("The Phase 1 database and manifest are required; run ingestion")
    try:
        manifest = json.loads(sidecar.read_text(encoding="utf-8"))
        with duckdb.connect(str(database), read_only=True) as db:
            snapshots = db.execute("SELECT manifest FROM ingestion_metadata").fetchall()
            if len(snapshots) != 1 or json.loads(snapshots[0][0]) != manifest:
                raise ValidationError("The Phase 1 database and manifest disagree")
            features = db.execute(
                "SELECT column_name FROM data_dictionary WHERE is_feature"
            ).fetchall()
            if (manifest["source"]["sha256"] != HILLSTROM.sha256
                    or tuple(manifest["feature_allowlist"]) != FEATURE_COLUMNS
                    or {name for (name,) in features} != set(FEATURE_COLUMNS)
                    or manifest["split"]["algorithm"] != ALGORITHM):
                raise ValidationError("Source release, feature allowlist, or split differs from Phase 1")
            failures = db.execute("""
                SELECT check_name FROM data_quality_results
                WHERE severity = 'error' AND (status <> 'pass' OR observed_count <> 0)
            """).fetchall()
            if failures:
                raise ValidationError(f"Phase 1 hard quality checks failed: {failures}")
            actual = db.execute(
                "SELECT arm, split, count(*) FROM customer_splits GROUP BY arm, split"
            ).fetchall()
        counts = manifest["split"]["counts"]
        expected = {(arm, split, n) for arm, groups in counts.items() for split, n in groups.items()}
        if set(actual) != expected:
            raise ValidationError("Live split counts do not match the Phase 1 manifest")
        return {arm: counts[arm] for arm in (CAMPAIGN, CONTROL)}
    except (TypeError, KeyError, json.JSONDecodeError) as error:
        raise ValidationError("Invalid Phase 1 manifest; rerun ingestion") from error


def _publish(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8", delete=False) as output:
        staging = Path(output.name)
        try:
            output.write(content)
            output.close()
            staging.replace(path)
        finally:
            staging.unlink(missing_ok=True)


def run_policies(database: Path = DATABASE, *, output_root: Path = PROJECT_DIR) -> pd.DataFrame:
    counts = _verify_inputs(database)
    development = development_model_input(database)
    audience = holdout_scoring_input(database)
    dev_expected = {arm: n["development"] for arm, n in counts.items()}
    holdout_expected = {arm: n["holdout"] for arm, n in counts.items()}
    if development.arm.value_counts().to_dict() != dev_expected or len(audience) != sum(holdout_expected.values()):
        raise ValidationError("Development and score-only inputs do not reconcile to the split")

    frozen = score_holdout(development, audience)
    validate_decisions(frozen)
    if set(frozen.customer_key) != set(audience.customer_key):
        raise ValidationError("Frozen ranking keys differ from the scoring audience")
    _publish(database.with_name("policy_scores.csv"), frozen.to_csv(index=False, lineterminator="\n"))

    evaluation = holdout_evaluation_data(database)
    if evaluation.arm.value_counts().to_dict() != holdout_expected:
        raise ValidationError("Evaluator arm counts do not reconcile to the split")
    results, no_send_value = evaluate_policies(frozen, evaluation)

    _publish(
        output_root / "exports" / "policy_results.csv",
        results.to_csv(index=False, lineterminator="\n"),
    )
    _publish(output_root / "docs" / "policy_readout.md", _readout(results, no_send_value))
    return results


def _excludes_zero(rows: pd.DataFrame) -> pd.DataFrame:
    return rows.loc[rows.inference_status.eq("ok") & ((rows.ci_lower > 0) | (rows.ci_upper < 0))]


def _direction(rows: pd.DataFrame, subject: str) -> str:
    interpretable = _excludes_zero(rows)
    if interpretable.empty:
        return f"No interpretable {subject} interval at this budget excludes zero."
    names = [
        f"`{r.policy}` {'above' if r.estimate > 0 else 'below'} `{r.comparator}`"
        for r in interpretable.itertuples(index=False)
    ]
    return f"The interpretable {subject} intervals excluding zero place " + ", ".join(names) + "."


def _readout(results: pd.DataFrame, no_send_value: float) -> str:
    featured = results.loc[results.budget_pct.eq(FEATURED_BUDGET)]
    audience = featured.iloc[0]
    featured_rows = []
    for row in featured.itertuples(index=False):
        bounds = (
            "—" if row.inference_status == "unavailable"
            else f"[{row.ci_lower:+.2f}, {row.ci_upper:+.2f}]"
        )
        featured_rows.append(
            f"| `{row.policy}` | `{row.comparator}` | {row.estimate:+.2f} | "
            f"{bounds} | {row.estimated_incremental_purchases:+.1f} | {row.inference_status} |"
        )
    estimates = "\n".join(featured_rows)
    matrix = results.set_index(["budget_pct", "policy", "comparator"])
    grid_rows = []
    for budget in BUDGETS:
        cells = []
        for policy, comparator in COMPARISONS:
            row = matrix.loc[(budget, policy, comparator)]
            suffix = "" if row.inference_status == "ok" else f" ({row.inference_status})"
            cells.append(f"{row.estimate:+.2f}{suffix}")
        k = matrix.loc[(budget, *COMPARISONS[0]), "send_count"]
        grid_rows.append(f"| {budget}% | {k:,} | " + " | ".join(cells) + " |")
    grid = "\n".join(grid_rows)
    incrementality = _direction(featured.loc[featured.comparator.eq("no_send")], "no-send")
    relative = _direction(featured.loc[~featured.comparator.eq("no_send")], "pairwise")
    no_send_rows = results.loc[results.comparator.eq("no_send")]
    pairwise_rows = results.loc[~results.comparator.eq("no_send")]
    positive = _excludes_zero(no_send_rows).query("estimate > 0")
    positive_by_budget = [
        f"{budget}% ({', '.join(group.policy)})"
        for budget, group in positive.groupby("budget_pct")
    ]
    grid_reading = (
        "Positive interpretable no-send intervals appear at " + ", ".join(positive_by_budget) + "."
        if positive_by_budget else "No interpretable no-send interval is wholly positive."
    )
    pairwise_exclusions = len(_excludes_zero(pairwise_rows))
    pairwise_reading = (
        f"{pairwise_exclusions} interpretable pairwise intervals exclude zero."
        if pairwise_exclusions else "No interpretable pairwise interval excludes zero across the grid."
    )
    sparse = int(results.inference_status.eq("sparse").sum())
    unavailable = int(results.inference_status.eq("unavailable").sum())

    return f"""# Men’s email targeting · held-out policy comparison

The three policies rank the same {audience.n_eligible:,} eligible holdout customers
({audience.n_email:,} assigned men’s email and {audience.n_control:,} assigned control).
The estimated no-send value is {1000 * no_send_value:.2f} purchases per 1,000 eligible customers.

## Featured budget · {FEATURED_BUDGET}%

Each policy selects {audience.send_count:,} customers ({audience.realized_send_pct:.2f}% realized).
Effects and intervals are in purchases per 1,000 eligible customers. Cohort purchases
are the estimated difference over all {audience.n_eligible:,} customers.

| Policy | Comparator | Estimate | Pointwise 95% interval | Cohort purchases | Inference |
| --- | --- | ---: | ---: | ---: | --- |
{estimates}

{incrementality} {relative} The no-send comparisons estimate incrementality.
The direct pairwise rows estimate the effect of switching between policies at the
same send count.

## Budget grid

The grid is a pointwise sensitivity display. It uses fixed rankings and no
adjustment for looking across tiers. The full output has {sparse} sparse and
{unavailable} unavailable comparisons. Sparse effects remain visible, with their
intervals treated as diagnostics. See the [full export](../exports/policy_results.csv)
for the bounds at every tier.

| Budget | Sends | Uplift − no send | Recency − no send | Random − no send | Uplift − recency | Uplift − random | Recency − random |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
{grid}

{grid_reading} {pairwise_reading}

The two fitted probability predictions feed the individual uplift ranking.
Causal policy effects are estimated separately from the randomized holdout
outcomes under the working allocation and split assumptions. The intervals
cover assignment uncertainty for the fixed audience and rankings under that
approximation. They do not account for refitting, new audiences, or selecting
a budget from the grid.

Reproduce with `python -m campaign_budget policies`. See the [methodology](policy_methodology.md),
[export contract](export_contract.md), and [separate historical readout](experiment_readout.md).
"""
