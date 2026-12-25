"""Memo acceptance checks use only the checked-in aggregate exports and offline HTTP doubles."""

import csv
import hashlib
import json
import os
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import MagicMock, patch

from campaign_budget.aggregate_exports import EXPERIMENT_FILE, EXPORT_DIR, POLICY_FILE
from campaign_budget.memo import build_packet, mock_proposal, render_memo, validate_proposal, write_memo
from campaign_budget.source import ValidationError


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as source:
        return list(csv.DictReader(source))


def set_contrast(packet, policy, comparator, estimate, lower, upper, status="ok"):
    row = next(r for r in packet["policies"] if (r["policy"], r["comparator"]) == (policy, comparator))
    row["fields"].update(estimate=str(estimate), ci_lower=lower, ci_upper=upper)
    row["inference_status"] = status


def response(status=200, body=b""):
    reply = MagicMock()
    reply.__enter__.return_value = reply
    reply.status = status
    reply.read.return_value = body
    return reply


def envelope(content):
    return json.dumps({
        "status": "completed",
        "output": [{"type": "message", "role": "assistant",
                    "content": [{"type": "output_text", "text": content}]}],
    }).encode()


class MemoTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.out = self.root / "demo.md"
        self.packet = build_packet("mens_email", 20)

    def test_canonical_scenarios_match_csv_text_and_repeat(self):
        experiment = read_csv(EXPORT_DIR / EXPERIMENT_FILE)[0]
        policies = read_csv(EXPORT_DIR / POLICY_FILE)
        for budget, code in [(20, "withhold_rollout"), (40, "option_random")]:
            with self.subTest(budget=budget):
                result_path = write_memo("mens_email", budget, "mock", self.out)
                first = self.out.read_bytes(), result_path.read_bytes()
                write_memo("mens_email", budget, "mock", self.out)
                self.assertEqual(first, (self.out.read_bytes(), result_path.read_bytes()))
                memo = first[0].decode()
                artifact = json.loads(first[1])
                self.assertEqual(artifact["markdown_sha256"], hashlib.sha256(first[0]).hexdigest())
                self.assertEqual(artifact["result"]["proposed_action"], code)
                packet = artifact["evidence_packet"]
                self.assertEqual(packet["historical"]["evidence_id"], experiment["evidence_id"])
                self.assertIn(experiment["evidence_id"], memo)
                for field in ("estimate", "ci_lower", "ci_upper"):
                    self.assertIn(f"{Decimal(experiment[field]):+.3f}", memo)
                for arm in ("email", "control"):
                    self.assertIn(f"{Decimal(experiment['conversion_rate_' + arm]):.3%}", memo)
                    self.assertIn(f"{int(experiment['n_' + arm]):,}", memo)
                    self.assertIn(f"{experiment['conversions_' + arm]} ", memo)
                source_rows = {r["evidence_id"]: r for r in policies if r["budget_pct"] == str(budget)}
                self.assertEqual(len(source_rows), 6)
                self.assertEqual(set(source_rows), {r["evidence_id"] for r in packet["policies"]})
                for row in packet["policies"]:
                    raw = source_rows[row["evidence_id"]]
                    line, = [line for line in memo.splitlines() if line.startswith("|") and raw["evidence_id"] in line]
                    expected = [f"{Decimal(raw[k]):+.3f}" for k in ("estimate", "ci_lower", "ci_upper")]
                    self.assertIn(f"| {expected[0]} | {expected[1]} to {expected[2]} | {raw['inference_status']} |", line)
                    for key, value in row["fields"].items():
                        self.assertEqual(str(value), raw[key])
                    self.assertIn(f"{int(raw['send_count']):,} of {int(raw['n_eligible']):,}", memo)
                for name, digest in packet["sources"].items():
                    self.assertEqual(digest, hashlib.sha256((EXPORT_DIR / name).read_bytes()).hexdigest())

    def test_supported_grid_and_invalid_selections(self):
        for budget in (10, 20, 30, 40, 50):
            self.assertEqual(build_packet("mens_email", budget)["budget_pct"], budget)
        for campaign, budget in [("womens_email", 20), ("mens_email", 25), ("mens_email", 20.5)]:
            with self.subTest(campaign=campaign, budget=budget), self.assertRaises(ValidationError):
                write_memo(campaign, budget, "mock", self.out)
        self.assertFalse(self.out.exists())

    def test_broken_export_stops_before_provider_and_output(self):
        for name in (EXPERIMENT_FILE, POLICY_FILE):
            (self.root / name).write_bytes((EXPORT_DIR / name).read_bytes())
        for name, edit in [
            (POLICY_FILE, lambda rows: rows.pop(6)),
            (POLICY_FILE, lambda rows: rows[6].update(evidence_id="unknown")),
            (EXPERIMENT_FILE, lambda rows: rows[0].update(schema_version="2")),
            (POLICY_FILE, lambda rows: rows[6].update(schema_version="2")),
            (EXPERIMENT_FILE, lambda rows: rows[0].update(evidence_id="exp:wrong")),
            (POLICY_FILE, lambda rows: rows[6].update(estimate="-1.64")),
            (POLICY_FILE, lambda rows: rows[6].update(metric="profit")),
            (POLICY_FILE, lambda rows: rows[6].update(ci_upper="")),
        ]:
            rows = read_csv(EXPORT_DIR / name)
            edit(rows)
            with (self.root / name).open("w", newline="", encoding="utf-8") as target:
                writer = csv.DictWriter(target, fieldnames=list(rows[0]))
                writer.writeheader()
                writer.writerows(rows)
            with self.subTest(name=name, edit=edit), patch("campaign_budget.memo.openai_proposal") as adapter:
                with self.assertRaises(ValidationError):
                    write_memo("mens_email", 20, "openai", self.out, export_dir=self.root)
                adapter.assert_not_called()
                self.assertFalse(self.out.exists())
                self.assertFalse(self.out.with_suffix(".json").exists())
            (self.root / name).write_bytes((EXPORT_DIR / name).read_bytes())

    def test_supported_winners_in_both_contrast_directions(self):
        for winner in ("uplift", "recency", "random"):
            with self.subTest(winner=winner):
                packet = build_packet("mens_email", 20)
                for row in packet["policies"]:
                    policy, other = row["policy"], row["comparator"]
                    effect = 4 * (int(policy == winner) - int(other == winner))
                    set_contrast(packet, policy, other, effect, str(effect - 1), str(effect + 1))
                proposal = validate_proposal(mock_proposal(packet), packet)
                self.assertEqual(proposal["proposed_action"], f"recommend_{winner}")
                memo = render_memo(packet, proposal, "mock")
                self.assertIn(f"Choose {winner.title()}", memo)
                # A single unusable direct comparison vetoes the winner.
                direct = next(row for row in packet["policies"]
                              if row["comparator"] != "no_send" and winner in (row["policy"], row["comparator"]))
                direct["inference_status"] = "sparse"
                self.assertEqual(mock_proposal(packet)["proposed_action"],
                                 "withhold_rollout" if winner == "uplift" else f"option_{winner}")

    def test_sparse_unavailable_negative_and_zero_cases(self):
        self.assertEqual(mock_proposal(self.packet)["proposed_action"], "withhold_rollout")
        set_contrast(self.packet, "random", "no_send", 2, None, None, "unavailable")
        set_contrast(self.packet, "uplift", "no_send", -2, "-3", "-1")
        set_contrast(self.packet, "recency", "no_send", 1, "0", "2")
        set_contrast(self.packet, "uplift", "recency", -3, "-5", "-1")
        set_contrast(self.packet, "uplift", "random", -4, "-6", "-2")
        set_contrast(self.packet, "recency", "random", -1, "-2", "0")
        result = mock_proposal(self.packet)
        self.assertEqual(result["proposed_action"], "withhold_rollout")
        memo = render_memo(self.packet, result, "mock")
        self.assertIn("| +2.000 | — | unavailable |", memo)
        self.assertIn("| -2.000 | -3.000 to -1.000 | ok | Negative", memo)
        self.assertIn("The interval includes zero", memo)
        set_contrast(self.packet, "recency", "no_send", 1, "0.1", "1.9")
        self.assertEqual(mock_proposal(self.packet)["proposed_action"], "option_recency")

    def test_claim_tampering_cannot_publish(self):
        for change in (
            lambda x: x.update(budget_pct=40),
            lambda x: x.update(campaign="womens_email"),
            lambda x: x.update(proposed_action="recommend_uplift"),
            lambda x: x["historical"].update(interpretation="negative"),
            lambda x: x["historical"].update(effect_unit="fraction"),
            lambda x: x["comparisons"][0].update(estimate=23),
            lambda x: x["comparisons"][0].update(effect_unit="percentage_points"),
            lambda x: x["comparisons"][0].update(evidence_id="unknown"),
            lambda x: x["comparisons"][1].update(interpretation="positive"),
            lambda x: x["comparisons"][2].update(interpretation="positive"),
            lambda x: x["comparisons"][3].update(field_keys=["estimate"]),
            lambda x: x["comparisons"][4].update(value=1.1731581417175034),
            lambda x: x["comparisons"].pop(),
            lambda x: x["comparisons"].__setitem__(1, x["comparisons"][0]),
            lambda x: x.update(limitations=["Guaranteed profitability"]),
            lambda x: x.update(summary="Guaranteed sales"),
        ):
            proposal = mock_proposal(self.packet)
            change(proposal)
            with self.subTest(change=change), patch("campaign_budget.memo.openai_proposal", return_value=proposal):
                with self.assertRaises(ValidationError):
                    write_memo("mens_email", 20, "openai", self.out)
                self.assertEqual(list(self.root.iterdir()), [])

    def test_unavailable_and_sparse_status_survive_the_csv_boundary(self):
        (self.root / EXPERIMENT_FILE).write_bytes((EXPORT_DIR / EXPERIMENT_FILE).read_bytes())
        rows = read_csv(EXPORT_DIR / POLICY_FILE)
        row = next(r for r in rows if r["evidence_id"] == "pol:mens_email:20:uplift:recency")
        row.update(ci_lower="", ci_upper="", inference_status="unavailable")
        with (self.root / POLICY_FILE).open("w", newline="", encoding="utf-8") as out:
            writer = csv.DictWriter(out, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        path = write_memo("mens_email", 20, "mock", self.out, export_dir=self.root)
        self.assertIn("| +0.000 | — | unavailable |", self.out.read_text())
        self.assertIn("| sparse | Sparse events.", self.out.read_text())
        self.assertIsNone(json.loads(path.read_text())["evidence_packet"]["policies"][3]["fields"]["ci_upper"])

    def test_openai_request_and_artifacts_allow_aggregate_data_only(self):
        secret = "fixture-token-do-not-emit"
        proposal = mock_proposal(self.packet)
        proposal["comparisons"].reverse()
        proposal["limitations"] = ["profit_inputs"]
        with patch.dict(os.environ, OPENAI_API_KEY=secret, CAMPAIGN_BUDGET_OPENAI_MODEL="fixture-model"), \
                patch("campaign_budget.memo_provider.http.client.HTTPSConnection") as https, \
                patch("campaign_budget.memo_provider.time.sleep") as sleep:
            connection = https.return_value
            connection.getresponse.side_effect = [response(429), response(200, envelope(json.dumps(proposal)))]
            sidecar = write_memo("mens_email", 20, "openai", self.out)
            self.assertEqual(https.call_count, 2)
            sleep.assert_called_once_with(1)
            https.assert_called_with("api.openai.com", timeout=15)
            method, path, body, headers = connection.request.call_args.args
            self.assertEqual((method, path), ("POST", "/v1/responses"))
            self.assertEqual(headers["Authorization"], "Bearer " + secret)
            request = json.loads(body)
            self.assertFalse(request["store"])
            self.assertTrue(request["text"]["format"]["strict"])
            packet = json.loads(request["input"])
            self.assertEqual(packet, self.packet)
            self.assertEqual(len(packet["policies"]), 6)
            self.assertEqual(set(packet["historical"]["fields"]), {
                "n_email", "n_control", "conversions_email", "conversions_control", "conversion_rate_email",
                "conversion_rate_control", "confidence_level", "estimate", "ci_lower", "ci_upper",
            })
            for row in packet["policies"]:
                self.assertEqual(set(row["fields"]), {
                    "budget_pct", "realized_send_pct", "send_count", "n_eligible", "n_email", "n_control",
                    "confidence_level", "estimate", "ci_lower", "ci_upper",
                })
            for content in (body, sidecar.read_bytes(), self.out.read_bytes()):
                for forbidden in (secret, "customer_key", "policy_scores", "data/processed", "womens_email"):
                    self.assertNotIn(forbidden.encode(), content)
            self.assertIn("Send costs and margins", self.out.read_text())

    def test_provider_errors_fail_closed_and_keep_previous_pair(self):
        sidecar = write_memo("mens_email", 20, "mock", self.out)
        saved = self.out.read_bytes(), sidecar.read_bytes()
        for failure, attempts in [
            (response(200, b"broken"), 1),
            (response(200, envelope("garbage")), 1),
            (response(200, envelope('{"campaign":"a","campaign":"b"}')), 1),
            (response(200, b'{"status":"incomplete"}'), 1),
            (response(200, b'{"status":"completed","output":[]}'), 1),
            (response(200, b'{"status":"completed","output":[{"type":"message","role":"assistant",'
                           b'"content":[{"type":"refusal","refusal":"declined"}]}]}'), 1),
            (response(200, b"x" * (256 * 1024 + 1)), 1),
            (response(200, envelope("{}")), 1),
            (response(401, b"fixture-secret"), 1),
            (response(503), 3),
            (TimeoutError("fixture-secret"), 3),
        ]:
            with self.subTest(failure=failure), \
                    patch.dict(os.environ, OPENAI_API_KEY="fixture-secret", CAMPAIGN_BUDGET_OPENAI_MODEL="test"), \
                    patch("campaign_budget.memo_provider.http.client.HTTPSConnection") as https, \
                    patch("campaign_budget.memo_provider.time.sleep"):
                https.return_value.getresponse.side_effect = [failure] * attempts
                with self.assertRaises(ValidationError) as caught:
                    write_memo("mens_email", 40, "openai", self.out)
                self.assertNotIn("fixture-secret", str(caught.exception))
                self.assertEqual(https.call_count, attempts)
                self.assertEqual(saved, (self.out.read_bytes(), sidecar.read_bytes()))

    def test_missing_configuration_never_calls_api(self):
        with patch.dict(os.environ, {}, clear=True), \
                patch("campaign_budget.memo_provider.http.client.HTTPSConnection") as https:
            with self.assertRaisesRegex(ValidationError, "requires OPENAI_API_KEY"):
                write_memo("mens_email", 20, "openai", self.out)
            https.assert_not_called()
        self.assertFalse(self.out.exists())
