"""Deterministic treatment-stratified split based on original row positions."""

import hashlib

import pandas as pd

SEED = 42
ALGORITHM = (
    "Within each arm, sort ascending by SHA-256 digest of the ASCII string "
    "'campaign-budget-split-v1:<seed>:<arm>:<source_row>', then numeric "
    "source_row. Assign the first floor(4*n/5) rows to development and "
    "the rest to holdout."
)


def make_splits(assignments: pd.DataFrame, seed: int = SEED) -> pd.DataFrame:
    """Use only arm and source_row for ranking. Carry customer_key as the join key."""
    ranked = assignments.loc[:, ["customer_key", "arm", "source_row"]].copy()
    ranked["rank_digest"] = [
        hashlib.sha256(f"campaign-budget-split-v1:{seed}:{arm}:{row}".encode("ascii")).hexdigest()
        for arm, row in ranked[["arm", "source_row"]].itertuples(index=False, name=None)
    ]
    ranked = ranked.sort_values(["arm", "rank_digest", "source_row"])
    ranks = ranked.groupby("arm", sort=False)
    development_limit = ranks["source_row"].transform("size") * 4 // 5
    ranked["split"] = "holdout"
    ranked.loc[ranks.cumcount() < development_limit, "split"] = "development"
    return ranked.sort_values("source_row")[["customer_key", "arm", "split"]].reset_index(drop=True)
