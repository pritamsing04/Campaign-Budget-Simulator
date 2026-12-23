import csv
import hashlib
import io
import json
import tempfile
import unittest
from pathlib import Path

import duckdb
import pandas as pd

from campaign_budget.access import (
    development_model_input,
    historical_experiment,
    holdout_evaluation_data,
    holdout_scoring_input,
)
from campaign_budget.ingest import ingest
from campaign_budget.source import (
    ARM_LABELS,
    FEATURE_COLUMNS,
    OUTCOME_COLUMNS,
    SOURCE_HEADER,
    SourceRelease,
    ValidationError,
    load_source,
)
from campaign_budget.splits import make_splits


class PhaseOneTests(unittest.TestCase):
    def setUp(self):
        temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(temp_dir.cleanup)
        root = Path(temp_dir.name)
        self.csv_path = root / "fixture.csv"
        self.output = root / "processed"
        self.database = self.output / "campaign.duckdb"
        self.rows = [
            ["10", "2) $100 - $200", "142.44", "1", "0", "Surburban",
             "0", "Phone", label, "0", "0", "0"]
            for label in ARM_LABELS
            for _ in range(5)
        ]

    def write_fixture(self, rows=None, header=SOURCE_HEADER):
        stream = io.StringIO(newline="")
        writer = csv.writer(stream)
        writer.writerow(header)
        writer.writerows(self.rows if rows is None else rows)
        data = stream.getvalue().encode()
        self.csv_path.write_bytes(data)
        return SourceRelease(
            hashlib.sha256(data).hexdigest(), 15, {arm: 5 for arm in ARM_LABELS.values()}
        )

    def membership(self):
        with duckdb.connect(str(self.database), read_only=True) as db:
            return db.execute(
                "SELECT customer_key, arm, split FROM customer_splits ORDER BY customer_key"
            ).fetchall()

    def test_reingest_and_access_contract(self):
        release = self.write_fixture()
        first = ingest(self.csv_path, output_dir=self.output, release=release)
        membership = self.membership()
        second = ingest(self.csv_path, output_dir=self.output, release=release)
        self.assertEqual(first, second)
        self.assertEqual(membership, self.membership())
        self.assertEqual(len(membership), 15)
        self.assertEqual(len({key for key, _, _ in membership}), 15)
        self.assertEqual(first["source"]["exact_duplicate_records"], {
            "groups": 3, "rows_in_groups": 15, "excess_rows": 12,
        })
        self.assertEqual(first["split"]["counts"], {
            arm: {"development": 4, "holdout": 1} for arm in ARM_LABELS.values()
        })
        sidecar = json.loads((self.output / "ingestion_manifest.json").read_text())
        with duckdb.connect(str(self.database), read_only=True) as db:
            self.assertEqual(json.loads(db.execute(
                "SELECT manifest FROM ingestion_metadata"
            ).fetchone()[0]), sidecar)

        development = development_model_input(self.database)
        scoring = holdout_scoring_input(self.database)
        evaluation = holdout_evaluation_data(self.database)
        historical = historical_experiment(self.database)
        self.assertEqual(list(development), ["customer_key", *FEATURE_COLUMNS, "arm", "conversion"])
        self.assertEqual(list(scoring), ["customer_key", *FEATURE_COLUMNS])
        self.assertEqual(list(evaluation), ["customer_key", "arm", *OUTCOME_COLUMNS])
        self.assertEqual(list(historical), ["customer_key", *FEATURE_COLUMNS, "arm", *OUTCOME_COLUMNS])

        def keys(frame):
            return set(frame.customer_key)

        def expected(split):
            return {key for key, arm, group in membership
                    if group == split and arm in {"mens_email", "control"}}

        self.assertEqual(keys(development), expected("development"))
        self.assertEqual(keys(scoring), expected("holdout"))
        self.assertEqual(keys(scoring), keys(evaluation))
        self.assertTrue(keys(development).isdisjoint(keys(scoring)))
        self.assertEqual(keys(historical), {key for key, _, _ in membership})

    def test_split_is_independent_of_values_and_input_order(self):
        first, _ = load_source(self.csv_path, self.write_fixture())
        self.rows[0][9:] = ["1", "1", "20.50"]
        self.rows[1][2] = "169.25"
        second, _ = load_source(self.csv_path, self.write_fixture())
        self.assertNotEqual(first.customer_key.iloc[0], second.customer_key.iloc[0])

        def ordinal_membership(frame):
            splits = make_splits(frame, seed=42)
            return (splits.merge(frame[["customer_key", "source_row"]], on="customer_key")
                    [["source_row", "arm", "split"]])

        pd.testing.assert_frame_equal(
            ordinal_membership(first),
            ordinal_membership(second.sample(frac=1, random_state=11)),
        )

    def test_malformed_inputs(self):
        checks = (
            ("header", self.rows, SOURCE_HEADER[:-1], "Unexpected CSV header"),
            ("long", [self.rows[0] + ["extra"], *self.rows[1:]], SOURCE_HEADER, "expected 12"),
            ("short", [self.rows[0][:-1], *self.rows[1:]], SOURCE_HEADER, "expected 12"),
            ("blank", [[], *self.rows[1:]], SOURCE_HEADER, "expected 12"),
            ("count", self.rows[1:], SOURCE_HEADER, "Expected 15 records"),
        )
        for label, rows, header, error in checks:
            with self.subTest(label=label), self.assertRaisesRegex(ValidationError, error):
                load_source(self.csv_path, self.write_fixture(rows, header))

        for col, value, error in (
            (8, "Unknown", "segment must"),
            (8, "No E-Mail", "Expected arm counts"),
            (1, " ", "Missing CSV fields"),
            (0, "8.5", "recency must"),
            (9, "2", "visit must"),
            (10, "2", "conversion must"),
            (11, "-1", "nonnegative decimal"),
            (11, "inf", "nonnegative decimal"),
            (11, "9" * 400, "must be finite"),
        ):
            rows = [row.copy() for row in self.rows]
            rows[0][col] = value
            with self.subTest(col=col, value=value), self.assertRaisesRegex(ValidationError, error):
                load_source(self.csv_path, self.write_fixture(rows))

    def test_fingerprint_rejection_preserves_published_snapshot(self):
        release = self.write_fixture()
        ingest(self.csv_path, output_dir=self.output, release=release)
        membership = self.membership()
        self.csv_path.write_bytes(self.csv_path.read_bytes().replace(b"142.44", b"142.45"))
        with self.assertRaisesRegex(ValidationError, "Unverified CSV SHA-256"):
            ingest(self.csv_path, output_dir=self.output, release=release)
        self.assertEqual(membership, self.membership())


if __name__ == "__main__":
    unittest.main()
