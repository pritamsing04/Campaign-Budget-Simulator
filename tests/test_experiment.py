import unittest
from statistics import NormalDist

import pandas as pd

from campaign_budget.experiment import newcombe_lift_pp, primary_results
from campaign_budget.source import ValidationError


class HistoricalExperimentTests(unittest.TestCase):
    def test_zero_events_in_both_arms_matches_wilson_boundary(self):
        estimate, lower, upper = newcombe_lift_pp(0, 50, 0, 100)
        z2 = NormalDist().inv_cdf(0.975) ** 2
        self.assertEqual(estimate, 0.0)
        self.assertAlmostEqual(lower, -100 * z2 / (100 + z2))
        self.assertAlmostEqual(upper, 100 * z2 / (50 + z2))

    def test_zero_control_events_scaling_sign_and_interval_order(self):
        result = newcombe_lift_pp(1, 50, 0, 80)
        estimate, lower, upper = result
        self.assertAlmostEqual(estimate, 2.0)
        self.assertLess(lower, 0.0)
        self.assertGreater(upper, estimate)
        reverse = newcombe_lift_pp(0, 80, 1, 50)
        for actual, expected in zip(reverse, (-estimate, -upper, -lower)):
            self.assertAlmostEqual(actual, expected)

    def test_primary_rows_share_control_and_keep_zero_event_campaign(self):
        arms = pd.DataFrame({
            "arm": ["control", "mens_email", "womens_email"],
            "n_assigned": [100, 50, 80],
            "conversions": [1, 2, 0],
        })
        results = primary_results(arms)
        self.assertEqual(list(results.campaign), ["mens_email", "womens_email"])
        self.assertTrue(results.evidence_id.is_unique)
        self.assertEqual(list(results.population), ["full_experiment"] * 2)
        self.assertEqual(list(results.n_control), [100, 100])
        self.assertEqual(list(results.conversions_control), [1, 1])
        self.assertEqual(list(results.conversions_email), [2, 0])
        self.assertEqual(list(results.estimate), [3.0, -1.0])

    def test_missing_and_empty_arms_are_rejected(self):
        arms = pd.DataFrame({
            "arm": ["control", "mens_email", "womens_email"],
            "n_assigned": [100, 50, 0],
            "conversions": [1, 2, 0],
        })
        with self.assertRaisesRegex(ValidationError, "Missing assignment arm.*womens_email"):
            primary_results(arms.iloc[:2])
        with self.assertRaisesRegex(ValidationError, "arm is empty"):
            primary_results(arms)


if __name__ == "__main__":
    unittest.main()
