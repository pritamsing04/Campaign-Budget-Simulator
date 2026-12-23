"""Read-only workflow entry points for Phase 1 outputs."""

from pathlib import Path

import duckdb
import pandas as pd

from .source import FEATURE_COLUMNS, OUTCOME_COLUMNS

PROJECT_DIR = Path(__file__).resolve().parent.parent
PROCESSED_DIR = PROJECT_DIR / "data" / "processed"
DATABASE = PROCESSED_DIR / "campaign.duckdb"

# These projections are fixed by the analysis contract.
FEATURE_SQL = ", ".join(f"c.{name}" for name in FEATURE_COLUMNS)
OUTCOME_SQL = ", ".join(f"c.{name}" for name in OUTCOME_COLUMNS)
POLICY_AUDIENCE = "s.arm IN ('mens_email', 'control')"
JOIN_SPLITS = "FROM customers c JOIN customer_splits s USING (customer_key)"


def _read(database: Path, sql: str) -> pd.DataFrame:
    with duckdb.connect(str(database), read_only=True) as connection:
        return connection.execute(sql).fetch_df()


def development_model_input(database: Path = DATABASE) -> pd.DataFrame:
    """Policy training data. Only conversion is exposed as a training label."""
    return _read(database, f"""
        SELECT c.customer_key, {FEATURE_SQL}, s.arm, c.conversion
        {JOIN_SPLITS}
        WHERE s.split = 'development' AND {POLICY_AUDIENCE}
        ORDER BY c.source_row
    """)


def holdout_scoring_input(database: Path = DATABASE) -> pd.DataFrame:
    """Policy scores join by customer_key. Only allowlisted columns are predictors."""
    return _read(database, f"""
        SELECT c.customer_key, {FEATURE_SQL}
        {JOIN_SPLITS}
        WHERE s.split = 'holdout' AND {POLICY_AUDIENCE}
        ORDER BY c.source_row
    """)


def holdout_evaluation_data(database: Path = DATABASE) -> pd.DataFrame:
    """Evaluator-only assignments and outcomes for joining to frozen scores."""
    return _read(database, f"""
        SELECT c.customer_key, s.arm, {OUTCOME_SQL}
        {JOIN_SPLITS}
        WHERE s.split = 'holdout' AND {POLICY_AUDIENCE}
        ORDER BY c.source_row
    """)


def historical_experiment(database: Path = DATABASE) -> pd.DataFrame:
    """Full three-arm experiment for the historical readout."""
    return _read(database, f"""
        SELECT c.customer_key, {FEATURE_SQL}, c.arm, {OUTCOME_SQL}
        FROM customers c
        ORDER BY c.source_row
    """)
