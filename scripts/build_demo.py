"""Refresh the portable browser demo from validated aggregate exports."""

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from campaign_budget.aggregate_exports import EXPORT_DIR, load_validated_exports
from campaign_budget.memo import build_packet, mock_proposal, validate_proposal
from campaign_budget.policy_model import BUDGETS, CAMPAIGN
from campaign_budget.source import SOURCE_PAGE, HILLSTROM


def refresh():
    _, _, history, _ = load_validated_exports(EXPORT_DIR)
    scenarios = {}
    for budget in BUDGETS:
        packet = build_packet(CAMPAIGN, budget)
        result = validate_proposal(mock_proposal(packet), packet)
        scenarios[budget] = {
            "action": result["proposed_action"],
            "rows": packet["policies"],
        }
    snapshot = {
        "source": SOURCE_PAGE,
        "fingerprint": HILLSTROM.sha256,
        "history": history,
        "budgets": scenarios,
    }
    page = ROOT / "index.html"
    header, body = page.read_text().split('<script id="evidence" type="application/json">')
    _, footer = body.split('</script>', 1)
    payload = json.dumps(snapshot, ensure_ascii=False, indent=2).replace("<", r"\u003c")
    page.write_text(header + '<script id="evidence" type="application/json">\n' + payload + '\n</script>' + footer)


if __name__ == "__main__":
    refresh()
