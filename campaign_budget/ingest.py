"""Build and validate the local DuckDB snapshot and ingestion manifest."""

import fcntl
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb

from .access import PROCESSED_DIR, PROJECT_DIR
from .source import FEATURE_COLUMNS, HILLSTROM, SourceRelease, ValidationError, load_source
from .splits import ALGORITHM, SEED, make_splits

SQL_DIR = PROJECT_DIR / "sql"


def ingest(
    csv_path: Path,
    seed: int = SEED,
    *,
    output_dir: Path = PROCESSED_DIR,
    release: SourceRelease = HILLSTROM,
) -> dict:
    customers, source = load_source(csv_path, release)
    splits = make_splits(customers[["customer_key", "arm", "source_row"]], seed)

    output_dir.mkdir(parents=True, exist_ok=True)
    with (output_dir / ".ingestion.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        with TemporaryDirectory(prefix=".ingest-", dir=output_dir) as staging:
            database = Path(staging) / "campaign.duckdb"
            sidecar = Path(staging) / "ingestion_manifest.json"
            with duckdb.connect(str(database)) as connection:
                connection.execute((SQL_DIR / "schema.sql").read_text(encoding="utf-8"))
                connection.register("customers_input", customers)
                connection.register("splits_input", splits)
                connection.execute("INSERT INTO customers BY NAME SELECT * FROM customers_input")
                connection.execute("INSERT INTO customer_splits SELECT * FROM splits_input")
                manifest = _audit(connection, source, seed)
                encoded = json.dumps(manifest, indent=2, sort_keys=True) + "\n"
                connection.execute("CREATE TABLE ingestion_metadata (manifest JSON NOT NULL)")
                connection.execute("INSERT INTO ingestion_metadata VALUES (?)", [encoded])
            sidecar.write_text(encoded, encoding="utf-8")
            database.replace(output_dir / database.name)
            sidecar.replace(output_dir / sidecar.name)
    return manifest


def _audit(connection: duckdb.DuckDBPyConnection, source: dict, seed: int) -> dict:
    connection.execute((SQL_DIR / "data_dictionary.sql").read_text(encoding="utf-8"))
    dictionary_features = connection.execute(
        "SELECT column_name FROM data_dictionary WHERE is_feature"
    ).fetchall()
    if {name for (name,) in dictionary_features} != set(FEATURE_COLUMNS):
        raise ValidationError("Data dictionary and model feature allowlist disagree")

    connection.execute((SQL_DIR / "data_quality_checks.sql").read_text(encoding="utf-8"))
    connection.executemany(
        "INSERT INTO data_quality_results VALUES (?, ?, ?, ?)",
        [
            ("source_fingerprint_mismatch", 0, "error", "pass"),
            ("unexpected_csv_header", 0, "error", "pass"),
            ("unexpected_source_row_count", 0, "error", "pass"),
            ("unexpected_source_arm_counts", 0, "error", "pass"),
            ("missing_source_values", sum(source["missing_by_source_column"].values()),
             "error", "pass"),
            ("exact_duplicate_groups", source["exact_duplicate_records"]["groups"],
             "info", "observed"),
            ("rows_in_exact_duplicate_groups", source["exact_duplicate_records"]["rows_in_groups"],
             "info", "observed"),
            ("excess_exact_duplicate_rows", source["exact_duplicate_records"]["excess_rows"],
             "info", "observed"),
        ],
    )
    failed = connection.execute(
        "SELECT check_name, observed_count FROM data_quality_results WHERE status = 'fail'"
    ).fetchall()
    if failed:
        raise ValidationError(f"Processed checks failed: {failed}")

    count_rows = connection.execute("""
        SELECT arm, split, count(*) FROM customer_splits GROUP BY arm, split
    """).fetchall()
    counts = {arm: {"development": 0, "holdout": 0} for arm in source["arm_counts"]}
    for arm, split, count in count_rows:
        counts[arm][split] = count

    visits, conversions, spend_min, spend_max = connection.execute("""
        SELECT sum(visit), sum(conversion), min(post_campaign_spend), max(post_campaign_spend)
        FROM customers
    """).fetchone()
    outcome_checks = connection.execute("""
        SELECT check_name, observed_count FROM data_quality_results
        WHERE check_name IN ('invalid_visit', 'invalid_conversion', 'invalid_post_campaign_spend',
            'conversion_without_visit', 'positive_spend_without_conversion',
            'conversion_without_positive_spend')
    """).fetchall()
    schema = connection.execute("DESCRIBE customers").fetchall()
    return {
        "source": source,
        "customers_schema": {row[0]: row[1] for row in schema},
        "feature_allowlist": list(FEATURE_COLUMNS),
        "outcomes": {
            "visits": visits,
            "conversions": conversions,
            "post_campaign_spend_min": spend_min,
            "post_campaign_spend_max": spend_max,
            "check_counts": dict(outcome_checks),
        },
        "split": {
            "seed": seed,
            "rounding_rule": "floor(4 * arm_count / 5) development; remainder holdout",
            "algorithm": ALGORITHM,
            "counts": counts,
        },
    }
