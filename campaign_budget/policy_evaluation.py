"""Evaluate frozen send decisions under conditional complete randomization."""

from dataclasses import dataclass
from math import sqrt
from statistics import NormalDist

import numpy as np
import pandas as pd

from .policy_model import BUDGETS, CAMPAIGN, CONTROL, POLICIES, mask_name, require_keys
from .source import ValidationError

POPULATION = "holdout_mens_email_control"
METRIC = "incremental_purchases_per_1000_eligible"
CONFIDENCE_LEVEL = 0.95
INTERVAL_METHOD = "neyman_paired_normal"
MIN_NONZERO_PER_ARM = 5
NO_SEND = "no_send"
COMPARISONS = (
    ("uplift", NO_SEND), ("recency", NO_SEND), ("random", NO_SEND),
    ("uplift", "recency"), ("uplift", "random"), ("recency", "random"),
)
EXPORT_COLUMNS = (
    "schema_version", "evidence_id", "campaign", "population", "budget_pct", "policy",
    "comparator", "metric", "n_eligible", "n_email", "n_control", "p_email", "send_count",
    "realized_send_pct", "estimate", "ci_lower", "ci_upper", "estimated_incremental_purchases",
    "confidence_level", "interval_method", "inference_status",
)


@dataclass(frozen=True)
class Contrast:
    rate: float
    lower: float | None
    upper: float | None
    status: str


def policy_value(treated: np.ndarray, outcome: np.ndarray, send: np.ndarray) -> float:
    """IPW purchases per eligible customer for one policy, with full denominator."""
    p_email = treated.mean()
    if not 0 < p_email < 1:
        raise ValidationError("Holdout evaluation requires both men's email and control")
    return float(np.mean(
        (send & treated) * outcome / p_email
        + (~send & ~treated) * outcome / (1 - p_email)
    ))


def paired_contrast(
    treated: np.ndarray, outcome: np.ndarray, send: np.ndarray, reference: np.ndarray,
) -> Contrast:
    """IPW rate difference and Neyman bounds, including the paired covariance."""
    n_email = int(treated.sum())
    n_control = len(treated) - n_email
    if not n_email or not n_control:
        raise ValidationError("Holdout evaluation requires both men's email and control")

    signed = (send.astype(np.int8) - reference.astype(np.int8)) * outcome
    email_y, control_y = signed[treated], signed[~treated]
    effect = float(email_y.mean() - control_y.mean())
    if min(n_email, n_control) < 2:
        return Contrast(effect, None, None, "unavailable")
    if np.array_equal(send, reference):
        return Contrast(0.0, 0.0, 0.0, "ok")
    email_var = email_y.var(ddof=1)
    control_var = control_y.var(ddof=1)
    variance = email_var / n_email + control_var / n_control
    if variance == 0:
        return Contrast(effect, None, None, "unavailable")

    sparse = (min(np.count_nonzero(email_y), np.count_nonzero(control_y)) < MIN_NONZERO_PER_ARM
              or min(email_var, control_var) == 0)
    z = NormalDist().inv_cdf((1 + CONFIDENCE_LEVEL) / 2)
    half_width = z * sqrt(variance)
    return Contrast(effect, effect - half_width, effect + half_width, "sparse" if sparse else "ok")


def validate_decisions(frozen: pd.DataFrame) -> None:
    require_keys(frozen, "Frozen holdout")
    n = len(frozen)
    expected_ranks = np.arange(1, n + 1)
    for policy in POLICIES:
        rank = frozen[f"rank_{policy}"].to_numpy()
        if not np.array_equal(np.sort(rank), expected_ranks):
            raise ValidationError(f"{policy} does not have one rank per eligible customer")
        for budget in BUDGETS:
            expected = rank <= n * budget // 100
            mask = frozen[mask_name(policy, budget)]
            if mask.dtype != bool or not np.array_equal(mask.to_numpy(), expected):
                raise ValidationError(f"{policy} {budget}% mask differs from its frozen rank cutoff")


def evaluate_policies(frozen: pd.DataFrame, evaluation: pd.DataFrame) -> tuple[pd.DataFrame, float]:
    validate_decisions(frozen)
    require_keys(evaluation, "Evaluation holdout")
    if not {"arm", "conversion"} <= set(evaluation.columns):
        raise ValidationError("Holdout evaluation requires assignment and conversion")
    if set(frozen.customer_key) != set(evaluation.customer_key):
        raise ValidationError("Frozen rankings and evaluation must cover exactly the same holdout keys")
    joined = frozen.merge(
        evaluation[["customer_key", "arm", "conversion"]], on="customer_key", validate="one_to_one",
    )
    if set(joined.arm) != {CAMPAIGN, CONTROL}:
        raise ValidationError("Holdout evaluation requires exactly the men's email and control arms")
    if not joined.conversion.isin([0, 1]).all():
        raise ValidationError("Holdout conversion must be binary and complete")

    n = len(joined)
    treated = joined.arm.eq(CAMPAIGN).to_numpy(dtype=bool)
    n_email = int(treated.sum())
    outcome = joined.conversion.to_numpy(dtype=np.int8)
    no_send = np.zeros(n, dtype=bool)
    reference_value = policy_value(treated, outcome, no_send)
    rows = []
    for budget in BUDGETS:
        sends = {policy: joined[mask_name(policy, budget)].to_numpy() for policy in POLICIES}
        sends[NO_SEND] = no_send
        values = {policy: policy_value(treated, outcome, mask) for policy, mask in sends.items()}
        for policy, comparator in COMPARISONS:
            result = paired_contrast(treated, outcome, sends[policy], sends[comparator])
            if not np.isclose(result.rate, values[policy] - values[comparator], rtol=0, atol=1e-12):
                raise ValidationError("Paired contrast does not reconcile to IPW policy values")
            k = int(sends[policy].sum())
            rows.append((
                1, f"pol:{CAMPAIGN}:{budget}:{policy}:{comparator}", CAMPAIGN, POPULATION,
                budget, policy, comparator, METRIC, n, n_email, n - n_email, n_email / n, k,
                100 * k / n, 1000 * result.rate,
                None if result.lower is None else 1000 * result.lower,
                None if result.upper is None else 1000 * result.upper,
                n * result.rate, CONFIDENCE_LEVEL, INTERVAL_METHOD, result.status,
            ))
    return pd.DataFrame(rows, columns=EXPORT_COLUMNS), reference_value
