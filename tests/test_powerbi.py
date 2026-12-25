import csv
import shutil
import tempfile
import unittest
from collections import Counter
from pathlib import Path

from campaign_budget.powerbi import EXPORT_DIR, prepare_powerbi
from campaign_budget.source import ValidationError


def read_rows(path):
    with path.open(encoding="utf-8", newline="") as source:
        return list(csv.DictReader(source))


class PowerBIAssetTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.source = root / "canonical"
        self.source.mkdir()
        self.output = root / "powerbi"
        for name in ("experiment_results.csv", "policy_results.csv"):
            shutil.copyfile(EXPORT_DIR / name, self.source / name)

    def change_policy_rows(self, edit):
        path = self.source / "policy_results.csv"
        rows = read_rows(path)
        columns = list(rows[0])
        edit(rows)
        with path.open("w", encoding="utf-8", newline="") as output:
            writer = csv.DictWriter(output, fieldnames=columns)
            writer.writeheader()
            writer.writerows(rows)

    def test_generated_relationships_and_exact_fact_parity(self):
        counts = prepare_powerbi(self.source, self.output)
        self.assertEqual(counts, {
            "experiment_results": 2, "policy_results": 30, "dim_budget": 5, "dim_campaign": 2,
        })
        imports = self.output / "import"
        campaigns = Counter(r["campaign"] for r in read_rows(imports / "dim_campaign.csv"))
        budgets = Counter(r["budget_pct"] for r in read_rows(imports / "dim_budget.csv"))
        self.assertEqual(campaigns, {"mens_email": 1, "womens_email": 1})
        self.assertEqual(budgets, dict.fromkeys(("10", "20", "30", "40", "50"), 1))
        for name in ("experiment_results.csv", "policy_results.csv"):
            self.assertEqual((imports / name).read_bytes(), (self.source / name).read_bytes())
            for row in read_rows(imports / name):
                self.assertEqual(campaigns[row["campaign"]], 1)
                if "budget_pct" in row:
                    self.assertEqual(budgets[row["budget_pct"]], 1)
        for budget in budgets:
            group = [r for r in read_rows(imports / "policy_results.csv") if r["budget_pct"] == budget]
            self.assertEqual(len(group), 6)
            self.assertEqual(sum(r["comparator"] == "no_send" for r in group), 3)
            self.assertEqual(len({r["send_count"] for r in group}), 1)

    def test_invalid_fact_grain_and_fractional_budget_fail_before_output(self):
        self.change_policy_rows(lambda rows: rows.append(rows[0]))
        with self.assertRaisesRegex(ValidationError, "duplicate evidence_id"):
            prepare_powerbi(self.source, self.output)
        self.assertFalse(self.output.exists())

        shutil.copyfile(EXPORT_DIR / "policy_results.csv", self.source / "policy_results.csv")
        self.change_policy_rows(lambda rows: rows[0].update(budget_pct="10.0"))
        with self.assertRaisesRegex(ValidationError, "invalid integer budget_pct"):
            prepare_powerbi(self.source, self.output)

    def test_unavailable_bounds_remain_blank_and_are_required_to_be_blank(self):
        self.change_policy_rows(lambda rows: rows[0].update(inference_status="unavailable"))
        with self.assertRaisesRegex(ValidationError, "bounds must be empty"):
            prepare_powerbi(self.source, self.output)

        self.change_policy_rows(lambda rows: rows[0].update(ci_lower="", ci_upper=""))
        prepare_powerbi(self.source, self.output)
        row = read_rows(self.output / "import" / "policy_results.csv")[0]
        self.assertEqual((row["inference_status"], row["ci_lower"], row["ci_upper"]),
                         ("unavailable", "", ""))


if __name__ == "__main__":
    unittest.main()
