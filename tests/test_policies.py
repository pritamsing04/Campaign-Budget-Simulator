import csv
import io
import tempfile
import unittest
from math import sqrt
from pathlib import Path
from statistics import NormalDist
from unittest.mock import patch

import numpy as np
import pandas as pd

from campaign_budget.policies import run_policies
from campaign_budget.policy_evaluation import evaluate_policies, paired_contrast, policy_value, validate_decisions
from campaign_budget.policy_model import BUDGETS, POLICIES, freeze_rankings, score_holdout
from campaign_budget.source import ValidationError


def mask(values):
    return np.array(values, dtype=bool)


def scoring_fixture(n=10):
    return pd.DataFrame({
        "customer_key": [f"key-{i:02d}" for i in range(n)],
        "recency": np.arange(n) + 1,
        "uplift_score": -np.arange(n, dtype=float),
    })


class PolicyEstimatorTests(unittest.TestCase):
    def test_worked_example(self):
        treated, outcome = mask([1, 1, 0, 0]), np.array([1, 0, 1, 0])
        a, b, no_send = mask([1, 0, 0, 1]), mask([0, 1, 1, 0]), mask([0] * 4)
        self.assertEqual(policy_value(treated, outcome, no_send), 0.5)
        self.assertEqual(policy_value(treated, outcome, a), 1.0)
        self.assertEqual(policy_value(treated, outcome, b), 0.0)
        self.assertEqual(paired_contrast(treated, outcome, a, no_send).rate, 0.5)
        self.assertEqual(paired_contrast(treated, outcome, b, no_send).rate, -0.5)
        self.assertEqual(1000 * paired_contrast(treated, outcome, a, b).rate, 1000.0)

    def test_paired_variance_and_reversal_with_unequal_arms(self):
        email = [1] * 6 + [-1] * 5 + [0] * 9
        control = [1] * 5 + [-1] * 7 + [0] * 12
        signed = np.array(email + control)
        treated = mask([1] * 20 + [0] * 24)
        outcome = np.ones(44, dtype=np.int8)
        # Overlap has observed conversions but cancels in the paired contrast.
        a, b = signed >= 0, signed <= 0
        result = paired_contrast(treated, outcome, a, b)
        expected = 1 / 20 - (-2 / 24)
        variance = (11 - 1 / 20) / (19 * 20) + (12 - 4 / 24) / (23 * 24)
        margin = NormalDist().inv_cdf(0.975) * sqrt(variance)
        self.assertEqual(result.status, "ok")
        self.assertAlmostEqual(result.rate, expected)
        self.assertAlmostEqual(result.lower, expected - margin)
        self.assertAlmostEqual(result.upper, expected + margin)
        reverse = paired_contrast(treated, outcome, b, a)
        self.assertAlmostEqual(reverse.rate, -result.rate)
        self.assertAlmostEqual(reverse.lower, -result.upper)
        self.assertAlmostEqual(reverse.upper, -result.lower)

    def test_all_send_zero_send_and_structural_zero(self):
        treated, outcome = mask([1, 1, 0, 0, 0]), np.array([1, 0, 1, 0, 0])
        all_send, no_send = mask([1] * 5), mask([0] * 5)
        self.assertAlmostEqual(policy_value(treated, outcome, no_send), 1 / 3)
        self.assertAlmostEqual(policy_value(treated, outcome, all_send), 1 / 2)
        self.assertAlmostEqual(paired_contrast(treated, outcome, all_send, no_send).rate, 1 / 6)
        for constant in (all_send, no_send):
            identical = paired_contrast(treated, outcome, constant, constant.copy())
            self.assertEqual((identical.rate, identical.lower, identical.upper, identical.status),
                             (0, 0, 0, "ok"))

    def test_zero_outcomes_and_insufficient_or_missing_arm(self):
        treated = mask([1, 1, 0, 0])
        result = paired_contrast(treated, np.zeros(4), mask([1, 1, 1, 1]), mask([0, 0, 0, 0]))
        self.assertEqual((result.rate, result.lower, result.upper, result.status),
                         (0, None, None, "unavailable"))
        result = paired_contrast(mask([1, 0, 0, 0]), np.ones(4), mask([1, 0, 1, 0]), mask([0] * 4))
        self.assertEqual(result.status, "unavailable")
        self.assertIsNone(result.lower)
        with self.assertRaisesRegex(ValidationError, "requires both"):
            paired_contrast(mask([1] * 4), np.ones(4), mask([1] * 4), mask([0] * 4))


class PolicyWorkflowTests(unittest.TestCase):
    def test_ranking_ties_random_seed_input_order_and_nesting(self):
        scores = scoring_fixture()
        scores["uplift_score"] = 0.0
        scores["recency"] = [2, 1, 1, 3, 3, 3, 3, 3, 3, np.nan]
        frozen = freeze_rankings(scores)
        pd.testing.assert_frame_equal(frozen, freeze_rankings(scores.sample(frac=1, random_state=7)))
        self.assertEqual(list(frozen.rank_uplift), list(range(1, 11)))
        self.assertEqual(list(frozen.rank_recency[:3]), [3, 1, 2])
        self.assertEqual(frozen.rank_recency.iloc[-1], 10)
        ordered_random = frozen.sort_values("rank_random").customer_key
        permutation = np.random.Generator(np.random.PCG64(1729)).permutation(10)
        self.assertEqual(list(ordered_random), list(scores.customer_key.iloc[permutation]))
        validate_decisions(frozen)
        for policy in POLICIES:
            self.assertEqual([int(frozen[f"send_{policy}_{b}"].sum()) for b in BUDGETS], [1, 2, 3, 4, 5])

    def test_statuses_and_shared_denominators_in_export(self):
        frozen = freeze_rankings(scoring_fixture())
        outcomes = pd.DataFrame({
            "customer_key": frozen.customer_key,
            "arm": ["mens_email", "control"] * 5,
            "conversion": [1] + [0] * 9,
        })
        results, _ = evaluate_policies(frozen, outcomes.iloc[::-1])
        self.assertEqual(len(results), 30)
        self.assertEqual(results.evidence_id.nunique(), 30)
        self.assertEqual(set(results.n_eligible), {10})
        self.assertEqual(set(results.p_email), {0.5})
        unavailable = results.loc[results.inference_status.eq("unavailable")]
        sparse = results.loc[results.inference_status.eq("sparse")]
        self.assertFalse(unavailable.empty)
        self.assertFalse(sparse.empty)
        self.assertTrue(unavailable.ci_upper.isna().all())
        self.assertTrue(sparse.ci_lower.notna().all())
        rows = list(csv.DictReader(io.StringIO(results.to_csv(index=False))))
        self.assertTrue(all(row["ci_lower"] == row["ci_upper"] == "" for row in rows
                            if row["inference_status"] == "unavailable"))
        with self.assertRaisesRegex(ValidationError, "exactly the same holdout keys"):
            evaluate_policies(frozen, outcomes.iloc[1:])
        with self.assertRaisesRegex(ValidationError, "exactly the men's email and control"):
            evaluate_policies(frozen, outcomes.assign(arm="womens_email"))

    def test_fit_excludes_holdout_and_assignment_columns_and_checks_labels(self):
        features = pd.DataFrame({
            "customer_key": [f"d{i}" for i in range(8)],
            "recency": np.arange(8) + 1, "history": np.arange(8) * 10.0,
            "history_segment": ["low", "upper"] * 4,
            "mens": [0, 1] * 4, "womens": [1, 0] * 4, "newbie": [0, 1] * 4,
            "zip_code": ["Urban", "Rural"] * 4, "channel": ["Web", "Phone"] * 4,
        })
        dev = features.assign(arm=["mens_email"] * 4 + ["control"] * 4, conversion=[0, 1] * 4)
        holdout = features.iloc[:3].assign(customer_key=["h0", "h1", "h2"], zip_code="unseen")
        with patch("campaign_budget.policy_model.Pipeline.fit", autospec=True) as fit:
            fit.return_value.predict_proba.return_value = np.array([[0.9, 0.1]] * 3)
            result = score_holdout(dev, holdout)
            self.assertEqual(list(result.customer_key), ["h0", "h1", "h2"])
            for call, expected in zip(fit.call_args_list, [range(4), range(4, 8)]):
                _, x, y = call.args
                self.assertEqual(list(x.index), list(expected))
                self.assertEqual(set(x), set(features) - {"customer_key"})
                self.assertEqual(list(y), [0, 1, 0, 1])
        with self.assertRaisesRegex(ValidationError, "both binary conversion classes"):
            score_holdout(dev.assign(conversion=0), holdout)
        with self.assertRaisesRegex(ValidationError, "exactly the men's email and control"):
            score_holdout(dev.iloc[:4], holdout)
        with self.assertRaisesRegex(ValidationError, "unexpected .*conversion"):
            score_holdout(dev, holdout.assign(conversion=1))

    def test_runner_persists_masks_before_requesting_outcomes(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            database = root / "campaign.duckdb"
            frozen = freeze_rankings(scoring_fixture())
            dev = pd.DataFrame({"arm": ["mens_email", "control"]})
            counts = {arm: {"development": 1, "holdout": 5} for arm in dev.arm}

            def evaluation(_database):
                artifact = pd.read_csv(root / "policy_scores.csv")
                validate_decisions(artifact)
                self.assertFalse({"arm", "conversion", "visit", "post_campaign_spend"} & set(artifact))
                return pd.DataFrame({"customer_key": artifact.customer_key,
                                     "arm": ["mens_email", "control"] * 5,
                                     "conversion": [0] * 10})

            with (patch("campaign_budget.policies._verify_inputs", return_value=counts),
                  patch("campaign_budget.policies.development_model_input", return_value=dev),
                  patch("campaign_budget.policies.holdout_scoring_input", return_value=scoring_fixture()),
                  patch("campaign_budget.policies.score_holdout", return_value=frozen),
                  patch("campaign_budget.policies.holdout_evaluation_data", side_effect=evaluation)):
                results = run_policies(database, output_root=root)

            self.assertEqual(len(results), 30)
            self.assertTrue((root / "exports" / "policy_results.csv").is_file())


if __name__ == "__main__":
    unittest.main()
