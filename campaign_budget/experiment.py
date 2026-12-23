"""Historical intent-to-treat readout from the verified full experiment."""

import json
from math import hypot, sqrt
from pathlib import Path
from statistics import NormalDist
from tempfile import TemporaryDirectory

import duckdb
import pandas as pd

from .access import DATABASE, PROJECT_DIR
from .experiment_reports import render_eda, render_readout
from .source import FEATURE_COLUMNS, HILLSTROM, ValidationError

CAMPAIGNS = ("mens_email", "womens_email")
REFERENCE = "control"
POPULATION = "full_experiment"
CONFIDENCE_LEVEL = 0.95
INTERVAL_METHOD = "newcombe_wilson_method_10"
PRIMARY_COLUMNS = (
    "schema_version", "evidence_id", "campaign", "reference_arm", "population",
    "metric", "confidence_level", "interval_method", "n_email", "n_control",
    "conversions_email", "conversions_control", "conversion_rate_email",
    "conversion_rate_control", "estimate", "ci_lower", "ci_upper",
)


def _wilson(events: int, n: int, z: float) -> tuple[float, float]:
    p = events / n
    z_squared = z * z
    scale = 1 + z_squared / n
    center = (p + z_squared / (2 * n)) / scale
    half_width = z * sqrt(p * (1 - p) / n + z_squared / (4 * n * n)) / scale
    return max(0.0, center - half_width), min(1.0, center + half_width)


def newcombe_lift_pp(
    email_events: int, n_email: int, control_events: int, n_control: int,
) -> tuple[float, float, float]:
    """Email minus control and pointwise Newcombe method 10 bounds, in pp."""
    if n_email <= 0 or n_control <= 0:
        raise ValidationError("A comparison arm is empty")
    if not (0 <= email_events <= n_email and 0 <= control_events <= n_control):
        raise ValidationError("Event counts must lie between zero and the arm size")

    z = NormalDist().inv_cdf((1 + CONFIDENCE_LEVEL) / 2)
    p_email, p_control = email_events / n_email, control_events / n_control
    email_lower, email_upper = _wilson(email_events, n_email, z)
    control_lower, control_upper = _wilson(control_events, n_control, z)
    difference = p_email - p_control
    lower = difference - hypot(p_email - email_lower, control_upper - p_control)
    upper = difference + hypot(email_upper - p_email, p_control - control_lower)
    return 100 * difference, 100 * lower, 100 * upper


def primary_results(arms: pd.DataFrame) -> pd.DataFrame:
    if arms["arm"].duplicated().any():
        raise ValidationError("Expected one summary per assignment arm")
    by_arm = arms.set_index("arm")
    required = {REFERENCE, *CAMPAIGNS}
    missing = required - set(by_arm.index)
    if missing:
        raise ValidationError(f"Missing assignment arm(s): {', '.join(sorted(missing))}")
    if set(by_arm.index) != required:
        raise ValidationError("Unexpected assignment arm in the full experiment")
    if (by_arm.n_assigned <= 0).any():
        raise ValidationError("At least one assignment arm is empty")

    control = by_arm.loc[REFERENCE]
    rows = []
    for campaign in CAMPAIGNS:
        email = by_arm.loc[campaign]
        estimate, lower, upper = newcombe_lift_pp(
            email.conversions, email.n_assigned, control.conversions, control.n_assigned,
        )
        rows.append({
            "schema_version": 1,
            "evidence_id": f"exp:{campaign}:conversion_lift_pp",
            "campaign": campaign,
            "reference_arm": REFERENCE,
            "population": POPULATION,
            "metric": "conversion_lift_pp",
            "confidence_level": CONFIDENCE_LEVEL,
            "interval_method": INTERVAL_METHOD,
            "n_email": int(email.n_assigned),
            "n_control": int(control.n_assigned),
            "conversions_email": int(email.conversions),
            "conversions_control": int(control.conversions),
            "conversion_rate_email": email.conversions / email.n_assigned,
            "conversion_rate_control": control.conversions / control.n_assigned,
            "estimate": estimate,
            "ci_lower": lower,
            "ci_upper": upper,
        })
    return pd.DataFrame(rows, columns=PRIMARY_COLUMNS)


def _verify_snapshot(db: duckdb.DuckDBPyConnection, manifest_path: Path) -> dict:
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        metadata = db.execute("SELECT manifest FROM ingestion_metadata").fetchall()
        if len(metadata) != 1 or json.loads(metadata[0][0]) != manifest:
            raise ValidationError("The Phase 1 manifest does not match the DuckDB snapshot")
        source = manifest["source"]
        if (source["sha256"] != HILLSTROM.sha256 or source["row_count"] != HILLSTROM.row_count
                or source["arm_counts"] != HILLSTROM.arm_counts):
            raise ValidationError("The Phase 1 manifest does not describe the pinned release")
        schema = {row[0]: row[1] for row in db.execute("DESCRIBE customers").fetchall()}
        features = db.execute(
            "SELECT column_name, data_type FROM data_dictionary WHERE is_feature"
        ).fetchall()
        if (schema != manifest["customers_schema"]
                or tuple(manifest["feature_allowlist"]) != FEATURE_COLUMNS
                or dict(features) != {name: schema[name] for name in FEATURE_COLUMNS}):
            raise ValidationError("The Phase 1 schema or feature dictionary does not reconcile")
    except (KeyError, TypeError, json.JSONDecodeError) as error:
        raise ValidationError("The Phase 1 manifest is invalid; rerun ingestion") from error

    checks = db.execute("""
        SELECT check_name, observed_count, status FROM data_quality_results WHERE severity = 'error'
    """).fetchall()
    required = {
        "invalid_conversion", "invalid_visit", "invalid_post_campaign_spend",
        "source_fingerprint_mismatch", "missing_source_values", "unexpected_csv_header",
        "unexpected_source_arm_counts", "unexpected_source_row_count",
    }
    missing = required - {name for name, _, _ in checks}
    failed = [name for name, count, status in checks if status != "pass" or count != 0]
    if missing or failed:
        raise ValidationError(f"Phase 1 quality checks missing {sorted(missing)} or failed {failed}")

    bad = db.execute("""
        SELECT count(*) FROM customers
        WHERE conversion IS NULL OR conversion NOT IN (0, 1)
           OR visit IS NULL OR visit NOT IN (0, 1)
           OR post_campaign_spend IS NULL OR NOT isfinite(post_campaign_spend)
           OR post_campaign_spend < 0 OR round(post_campaign_spend, 2) <> post_campaign_spend
    """).fetchone()[0]
    if bad:
        raise ValidationError(f"Found {bad} customers with missing or invalid outcomes")
    return manifest


def run_experiment(
    database: Path = DATABASE, *, output_root: Path = PROJECT_DIR,
) -> pd.DataFrame:
    """Read one verified snapshot, then publish aggregate reports and exports."""
    manifest_path = database.with_name("ingestion_manifest.json")
    for prerequisite in (database, manifest_path):
        if not prerequisite.is_file():
            raise ValidationError(f"Missing Phase 1 prerequisite {prerequisite.name}; run ingestion")
    sql = PROJECT_DIR / "sql" / "experiment_eda.sql"
    with duckdb.connect(str(database), read_only=True, config={"threads": 1}) as db:
        manifest = _verify_snapshot(db, manifest_path)
        db.execute(sql.read_text(encoding="utf-8"))
        arms = db.execute("SELECT * FROM experiment_arm_summary ORDER BY arm").fetch_df()
        primary = primary_results(arms)
        if dict(zip(arms.arm, arms.n_assigned)) != manifest["source"]["arm_counts"]:
            raise ValidationError("Full experiment arm counts differ from the manifest")
        if (arms.conversions.sum() != manifest["outcomes"]["conversions"]
                or arms.visits.sum() != manifest["outcomes"]["visits"]):
            raise ValidationError("Full experiment event totals differ from the manifest")
        by_purchase = db.execute(
            "SELECT * FROM experiment_spend_by_purchase ORDER BY arm, conversion"
        ).fetch_df()
        numeric = db.execute(
            "SELECT * FROM experiment_baseline_numeric ORDER BY feature, arm"
        ).fetch_df()
        categories = db.execute(
            "SELECT * FROM experiment_baseline_categories ORDER BY feature, level, arm"
        ).fetch_df()
        if numeric.missing.any() or categories.level.isna().any():
            raise ValidationError("Found missing baseline values in the pinned experiment")

    secondary = arms.assign(schema_version=1, population=POPULATION)
    secondary = secondary[["schema_version", "population", *arms.columns]]
    artifacts = {
        "exports/experiment_results.csv": primary.to_csv(index=False, lineterminator="\n"),
        "exports/experiment_secondary.csv": secondary.to_csv(
            index=False, lineterminator="\n", float_format="%.15g",
        ),
        "docs/experiment_eda.md": render_eda(arms, by_purchase, numeric, categories),
        "docs/experiment_readout.md": render_readout(primary, arms),
    }
    with TemporaryDirectory(prefix=".experiment-", dir=output_root) as staging:
        for name, content in artifacts.items():
            (Path(staging) / Path(name).name).write_text(content, encoding="utf-8")
        for name in artifacts:
            destination = output_root / name
            destination.parent.mkdir(parents=True, exist_ok=True)
            (Path(staging) / destination.name).replace(destination)
    return primary
