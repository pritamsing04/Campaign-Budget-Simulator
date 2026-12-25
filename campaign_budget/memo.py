"""Build, validate, and render an aggregate-only campaign decision memo."""

import hashlib
import json
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

from .aggregate_exports import EXPERIMENT_FILE, EXPORT_DIR, POLICY_FILE, load_validated_exports
from .memo_provider import openai_proposal
from .policy_evaluation import COMPARISONS
from .policy_model import BUDGETS, CAMPAIGN, POLICIES
from .source import ValidationError

EFFECT_FIELDS = ("estimate", "ci_lower", "ci_upper")
HISTORICAL_FIELDS = (
    "n_email", "n_control", "conversions_email", "conversions_control",
    "conversion_rate_email", "conversion_rate_control", "confidence_level", *EFFECT_FIELDS,
)
SCENARIO_FIELDS = ("budget_pct", "realized_send_pct", "send_count", "n_eligible", "n_email", "n_control")
POLICY_FIELDS = (*SCENARIO_FIELDS, "confidence_level", *EFFECT_FIELDS)
HISTORICAL_UNIT = "percentage_points"
POLICY_UNIT = "purchases_per_1000_eligible"
INTERPRETATIONS = (
    "positive", "negative", "spans_zero", "touches_zero", "zero_interval", "sparse", "unavailable",
)
LABELS = {"uplift": "Uplift", "recency": "Recency", "random": "Random", "no_send": "No send"}
ACTIONS = (
    "recommend_uplift", "recommend_recency", "recommend_random",
    "option_random", "option_recency", "withhold_rollout",
)
NOTES = {
    "sparse_events": "Low contributing event counts can make the normal approximation unreliable.",
    "fixed_rankings": "The holdout intervals condition on the frozen rankings. They exclude model refitting uncertainty.",
    "future_audience": "Future audiences may respond differently. Check transportability in a fresh randomized campaign.",
    "profit_inputs": "The outcome is purchases. Send costs and margins would be needed for a profit decision.",
}
METHODOLOGY = {
    "historical": "Randomized assignment to men’s email versus no email over the observed two-week "
                  "window. The full experiment uses a pointwise Newcombe interval based on Wilson scores.",
    "holdout": "Fixed, development-trained uplift and prespecified recency and random rankings. "
               "The men’s-email/control holdout uses inverse-probability weighted effects and paired "
               "Neyman normal intervals under the working exchangeability and split assumptions.",
    "inference": "Intervals are pointwise. They do not give joint coverage across comparisons or budgets.",
}


def _record(row, fields, effect_unit):
    values = {key: row[key] for key in fields}
    for key in fields:
        if key.startswith(("n_", "conversions_")) or key in {"budget_pct", "send_count"}:
            values[key] = int(values[key])
        elif key in EFFECT_FIELDS and values[key] == "":
            values[key] = None
    units = {
        key: effect_unit if key in EFFECT_FIELDS else
        "fraction" if key.startswith("conversion_rate_") or key == "confidence_level" else
        "percent" if key in {"budget_pct", "realized_send_pct"} else "customers"
        for key in fields
    }
    return {
        **{key: row[key] for key in ("evidence_id", "population", "metric", "interval_method")},
        "inference_status": row.get("inference_status", "ok"),
        "fields": values,
        "units": units,
    }


def build_packet(campaign, budget, export_dir=EXPORT_DIR):
    if campaign != CAMPAIGN:
        raise ValidationError(f"Memo supports only {CAMPAIGN}")
    if type(budget) is not int or budget not in BUDGETS:
        raise ValidationError(f"Unsupported budget. Choose one of {', '.join(map(str, BUDGETS))}")
    exp_bytes, pol_bytes, historical, budgets = load_validated_exports(export_dir)
    exp_row = next(row for row in historical if row["campaign"] == campaign)
    by_contrast = {(r["policy"], r["comparator"]): r for r in budgets[budget]}
    return {
        "schema_version": 1,
        "campaign": campaign,
        "budget_pct": budget,
        "sources": {
            EXPERIMENT_FILE: hashlib.sha256(exp_bytes).hexdigest(),
            POLICY_FILE: hashlib.sha256(pol_bytes).hexdigest(),
        },
        "historical": _record(exp_row, HISTORICAL_FIELDS, HISTORICAL_UNIT),
        "policies": [
            {
                **_record(by_contrast[pair], POLICY_FIELDS, POLICY_UNIT),
                "policy": pair[0], "comparator": pair[1],
            }
            for pair in COMPARISONS
        ],
        "methodology": METHODOLOGY,
    }


def _interpretation(record):
    status = record["inference_status"]
    if status != "ok":
        return status
    lo, hi = (Decimal(record["fields"][key]) for key in ("ci_lower", "ci_upper"))
    if lo > 0:
        return "positive"
    if hi < 0:
        return "negative"
    if lo == hi == 0:
        return "zero_interval"
    return "spans_zero" if lo < 0 < hi else "touches_zero"


def recommendation(packet):
    rows = {(r["policy"], r["comparator"]): _interpretation(r) for r in packet["policies"]}
    for policy in POLICIES:
        if rows[policy, "no_send"] != "positive":
            continue
        oriented = (
            rows.get((policy, other)) == "positive" or rows.get((other, policy)) == "negative"
            for other in POLICIES if other != policy
        )
        if all(oriented):
            return f"recommend_{policy}"
    for baseline in ("random", "recency"):
        if rows[baseline, "no_send"] == "positive":
            return f"option_{baseline}"
    return "withhold_rollout"


def _claim(record, keys, unit):
    return {
        "evidence_id": record["evidence_id"],
        "field_keys": list(keys),
        "effect_unit": unit,
        "interpretation": _interpretation(record),
    }


def _required_claims(packet):
    return {
        "campaign": packet["campaign"],
        "budget_pct": packet["budget_pct"],
        "proposed_action": recommendation(packet),
        "historical": _claim(packet["historical"], HISTORICAL_FIELDS, HISTORICAL_UNIT),
        "comparisons": [_claim(row, POLICY_FIELDS, POLICY_UNIT) for row in packet["policies"]],
    }


def mock_proposal(packet):
    return {**_required_claims(packet), "limitations": ["fixed_rankings", "future_audience"]}


def _enum(values):
    return {"enum": list(values), "type": "integer" if type(values[0]) is int else "string"}


def _object(**properties):
    return {
        "type": "object", "properties": properties,
        "required": list(properties), "additionalProperties": False,
    }


def _claim_schema(ids, fields, unit):
    return _object(
        evidence_id=_enum(ids), field_keys={"type": "array", "items": _enum(fields)},
        effect_unit=_enum((unit,)), interpretation=_enum(INTERPRETATIONS),
    )


def _proposal_schema(packet):
    return _object(
        campaign=_enum((packet["campaign"],)), budget_pct=_enum((packet["budget_pct"],)),
        proposed_action=_enum(ACTIONS),
        historical=_claim_schema((packet["historical"]["evidence_id"],), HISTORICAL_FIELDS, HISTORICAL_UNIT),
        comparisons={
            "type": "array",
            "items": _claim_schema(tuple(r["evidence_id"] for r in packet["policies"]), POLICY_FIELDS, POLICY_UNIT),
        },
        limitations={"type": "array", "items": _enum(tuple(NOTES))},
    )


def validate_proposal(proposal, packet):
    canonical = _required_claims(packet)
    if not isinstance(proposal, dict) or proposal.keys() != canonical.keys() | {"limitations"}:
        raise ValidationError("Invalid memo response fields")
    if (proposal["campaign"] != canonical["campaign"]
            or type(proposal["budget_pct"]) is not int
            or proposal["budget_pct"] != canonical["budget_pct"]):
        raise ValidationError("Memo response campaign or budget does not match the packet")
    if proposal["proposed_action"] != canonical["proposed_action"]:
        raise ValidationError("Memo response action conflicts with the evidence rubric")
    if proposal["historical"] != canonical["historical"]:
        raise ValidationError("Invalid historical reference, fields, units, or interval interpretation")
    comparisons = proposal["comparisons"]
    if not isinstance(comparisons, list) or len(comparisons) != len(canonical["comparisons"]):
        raise ValidationError("Memo response must contain all six comparisons")
    by_id = {claim["evidence_id"]: claim for claim in canonical["comparisons"]}
    for claim in comparisons:
        evidence_id = claim.get("evidence_id") if isinstance(claim, dict) else None
        if not isinstance(evidence_id, str) or claim != by_id.pop(evidence_id, None):
            raise ValidationError("Invalid policy reference, fields, units, or interval interpretation")
    notes = proposal["limitations"]
    if (not isinstance(notes, list) or not 1 <= len(notes) <= 2
            or any(not isinstance(note, str) or note not in NOTES for note in notes)
            or len(set(notes)) != len(notes)):
        raise ValidationError("Memo response must select one or two distinct approved limitations")
    return {**canonical, "limitations": notes}


_OUTCOME_TEXT = {
    "positive": "Positive effect supported for this contrast.",
    "negative": "Negative effect supported for this contrast.",
    "spans_zero": "Positive and negative effects are both compatible with the interval.",
    "touches_zero": "The interval includes zero.",
    "zero_interval": "Both bounds and the estimate are zero.",
    "sparse": "Sparse events. These bounds are diagnostic only.",
    "unavailable": "Interval unavailable.",
}


def _interval(fields):
    if fields["ci_lower"] is None:
        return "—"
    return " to ".join(f"{Decimal(fields[key]):+.3f}" for key in ("ci_lower", "ci_upper"))


def _citation(record):
    return f'`{record["evidence_id"]}`'


def _action(packet, code):
    if code == "withhold_rollout":
        rows = [r for r in packet["policies"] if r["comparator"] == "no_send"]
        return ("**Withhold rollout at this budget.** No targeting policy has a usable interval "
                "entirely above zero versus no send. Gather more randomized purchase evidence.", rows)
    decision, policy = code.split("_", 1)
    rows = [r for r in packet["policies"] if policy in (r["policy"], r["comparator"])]
    label = LABELS[policy]
    if decision == "recommend":
        return (f"**Choose {label} at this budget.** Its usable intervals support positive "
                "incrementality versus no send and an advantage over each alternative.", rows)
    return (f"**Consider {label.lower()} targeting as a simple option.** Its interval supports an increase "
            "in purchases versus no send. The direct comparisons leave the best policy unresolved.", rows)


def render_memo(packet, result, provider):
    historical = packet["historical"]
    exp = historical["fields"]
    anchor = packet["policies"][0]
    scenario = anchor["fields"]
    action_text, action_rows = _action(packet, result["proposed_action"])
    action_cites = ", ".join(map(_citation, action_rows))
    no_send, pairwise = [], []
    for row, claim in zip(packet["policies"], result["comparisons"]):
        fields = row["fields"]
        bound = _interval(fields)
        note = _OUTCOME_TEXT[claim["interpretation"]]
        target = no_send if row["comparator"] == "no_send" else pairwise
        target.append(
            f"| {LABELS[row['policy']]} | {LABELS[row['comparator']]} | {Decimal(fields['estimate']):+.3f} "
            f"| {bound} | {row['inference_status']} | {note} | {_citation(row)} |"
        )
    table_header = (
        f"| Policy | Comparator | Estimate | {Decimal(scenario['confidence_level']):.0%} bounds | Status | Interpretation | Evidence |\n"
        "| --- | --- | ---: | ---: | --- | --- | --- |"
    )
    historical_level = Decimal(exp["confidence_level"]) * 100
    caveat = ""
    if any(row["inference_status"] == "sparse" for row in action_rows):
        caveat = " Sparse comparisons cannot support the decision, even when both diagnostic bounds are positive."
    lines = [
        f'# Men’s email decision memo · {scenario["budget_pct"]}% send budget',
        "",
        f"Provider mode `{provider}`",
        "",
        action_text + caveat,
        "",
        f"Decision evidence {action_cites}.",
        "",
        "## Historical experiment",
        "",
        f"Men’s email recorded {exp['conversions_email']:,} purchases among {exp['n_email']:,} assigned "
        f"({Decimal(exp['conversion_rate_email']):.3%}). No email recorded {exp['conversions_control']:,} "
        f"among {exp['n_control']:,} ({Decimal(exp['conversion_rate_control']):.3%}). Purchase lift was "
        f"{Decimal(exp['estimate']):+.3f} percentage points (pointwise {historical_level:.0f}% interval "
        f"{_interval(exp)}). {_OUTCOME_TEXT[result['historical']['interpretation']]} {_citation(historical)}.",
        "",
        packet["methodology"]["historical"],
        "",
        "## Holdout scenario",
        "",
        f"At a requested {scenario['budget_pct']}%, each targeting policy sends to "
        f"{scenario['send_count']:,} of {scenario['n_eligible']:,} eligible customers "
        f"({Decimal(scenario['realized_send_pct']):.2f}% realized). The holdout has "
        f"{scenario['n_email']:,} men’s-email and {scenario['n_control']:,} no-email assignments. "
        f"{_citation(anchor)}.",
        "",
        "Each row shows the policy minus its comparator in purchases per 1,000 eligible customers. "
        "Only rows marked `ok` have usable pointwise intervals.",
        "",
        "### Incrementality versus no send",
        "",
        table_header,
        *no_send,
        "",
        "### Direct policy comparisons",
        "",
        table_header,
        *pairwise,
        "",
        "## Method and limitations",
        "",
        packet["methodology"]["holdout"],
        packet["methodology"]["inference"],
        "",
        *(f"- {NOTES[note]}" for note in result["limitations"]),
        "",
    ]
    return "\n".join(lines)


def write_memo(campaign, budget, provider, out, *, export_dir=EXPORT_DIR):
    json_path = out.with_suffix(".json") if out.suffix.lower() == ".md" else out.with_name(out.name + ".json")
    inputs = {(export_dir / name).resolve() for name in (EXPERIMENT_FILE, POLICY_FILE)}
    if any(path.is_dir() or path.resolve() in inputs for path in (out, json_path)):
        raise ValidationError("Choose output files distinct from the canonical CSVs and directories")
    packet = build_packet(campaign, budget, export_dir)
    if provider == "mock":
        proposal = mock_proposal(packet)
    elif provider == "openai":
        proposal = openai_proposal(packet, _proposal_schema(packet))
    else:
        raise ValidationError("Unsupported memo provider")
    result = validate_proposal(proposal, packet)
    markdown = render_memo(packet, result, provider).encode("utf-8")
    artifact = {
        "schema_version": 1,
        "provider": provider,
        "markdown_sha256": hashlib.sha256(markdown).hexdigest(),
        "result": result,
        "evidence_packet": packet,
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".memo-", dir=out.parent) as staging:
        staged = Path(staging)
        (staged / "memo.md").write_bytes(markdown)
        (staged / "memo.json").write_text(json.dumps(artifact, indent=2, ensure_ascii=False) + "\n",
                                         encoding="utf-8")
        (staged / "memo.json").replace(json_path)
        (staged / "memo.md").replace(out)
    return json_path
