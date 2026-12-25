"""Development-only models and outcome-free holdout rankings."""

import warnings

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.exceptions import ConvergenceWarning
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from threadpoolctl import threadpool_limits

from .source import FEATURE_COLUMNS, ValidationError

CAMPAIGN = "mens_email"
CONTROL = "control"
POLICIES = ("uplift", "recency", "random")
BUDGETS = (10, 20, 30, 40, 50)
FEATURED_BUDGET = 20
RANDOM_SEED = 1729
FEATURE_LIST = list(FEATURE_COLUMNS)


def require_keys(frame: pd.DataFrame, name: str) -> None:
    if ("customer_key" not in frame or frame.empty
            or frame.customer_key.isna().any() or not frame.customer_key.is_unique):
        raise ValidationError(f"{name} requires a nonempty set of unique customer keys")


def _validate_features(frame: pd.DataFrame, extra: set[str], name: str) -> None:
    required = {"customer_key", *FEATURE_COLUMNS, *extra}
    missing = required - set(frame.columns)
    unexpected = set(frame.columns) - required
    if missing or unexpected or not frame.columns.is_unique:
        raise ValidationError(f"{name} fields missing {sorted(missing)} or unexpected {sorted(unexpected)}")
    require_keys(frame, name)
    if frame[FEATURE_LIST].isna().any().any():
        raise ValidationError(f"{name} has missing feature values outside the pinned release")


def _pipeline() -> Pipeline:
    # Keep the one-hot design sparse for fitting and scoring.
    preprocess = ColumnTransformer([
        ("continuous", StandardScaler(), ["recency", "history"]),
        ("categories", OneHotEncoder(handle_unknown="ignore"), ["history_segment", "zip_code", "channel"]),
        ("indicators", "passthrough", ["mens", "womens", "newbie"]),
    ], sparse_threshold=1.0)
    regression = LogisticRegression(
        solver="lbfgs", penalty="l2", C=1.0, fit_intercept=True, class_weight=None,
        tol=1e-8, max_iter=2000, random_state=42,
    )
    return Pipeline([("preprocess", preprocess), ("logistic", regression)])


def score_holdout(development: pd.DataFrame, audience: pd.DataFrame) -> pd.DataFrame:
    _validate_features(development, {"arm", "conversion"}, "Development input")
    _validate_features(audience, set(), "Holdout scoring input")
    if development.customer_key.isin(audience.customer_key).any():
        raise ValidationError("Development and holdout scoring keys overlap")
    if set(development.arm) != {CAMPAIGN, CONTROL}:
        raise ValidationError("Development input requires exactly the men's email and control arms")

    holdout = audience.sort_values("customer_key")
    scores = holdout[["customer_key", "recency"]].copy()
    with threadpool_limits(limits=1), warnings.catch_warnings():
        warnings.simplefilter("error", ConvergenceWarning)
        for arm in (CAMPAIGN, CONTROL):
            train = development.loc[development.arm.eq(arm)].sort_values("customer_key")
            if train.conversion.isna().any() or set(train.conversion) != {0, 1}:
                raise ValidationError(f"Development arm {arm} requires both binary conversion classes")
            try:
                model = _pipeline().fit(train[FEATURE_LIST], train.conversion)
            except ConvergenceWarning as error:
                raise ValidationError(f"Development model failed to converge for {arm}") from error
            scores[f"p_{arm}"] = model.predict_proba(holdout[FEATURE_LIST])[:, 1]
    scores["uplift_score"] = scores[f"p_{CAMPAIGN}"] - scores[f"p_{CONTROL}"]
    return freeze_rankings(scores)


def mask_name(policy: str, budget: int) -> str:
    return f"send_{policy}_{budget}"


def freeze_rankings(scores: pd.DataFrame) -> pd.DataFrame:
    """Assign 1-based ranks to keys and build nested masks from rank cutoffs."""
    require_keys(scores, "Policy scores")
    if not np.isfinite(scores.uplift_score).all():
        raise ValidationError("Policy scores contain missing or nonfinite uplift")
    ranked = scores.sort_values("customer_key").reset_index(drop=True)
    positions = np.arange(1, len(ranked) + 1)
    uplift_order = ranked.sort_values(["uplift_score", "customer_key"], ascending=[False, True]).index
    recency_order = ranked.sort_values(["recency", "customer_key"], na_position="last").index
    random_order = np.random.Generator(np.random.PCG64(RANDOM_SEED)).permutation(len(ranked))
    for policy, order in zip(POLICIES, (uplift_order, recency_order, random_order)):
        ranks = np.empty(len(ranked), dtype=np.int64)
        ranks[order] = positions
        ranked[f"rank_{policy}"] = ranks
        for budget in BUDGETS:
            ranked[mask_name(policy, budget)] = ranks <= len(ranked) * budget // 100
    return ranked
