"""Read and validate the versioned aggregate exports shared by report consumers."""

import csv
import io
import re
from collections import Counter, defaultdict
from decimal import Decimal, DecimalException
from pathlib import Path

from .access import PROJECT_DIR
from .experiment import CAMPAIGNS, PRIMARY_COLUMNS
from .policy_evaluation import COMPARISONS, EXPORT_COLUMNS, METRIC, POPULATION
from .policy_model import BUDGETS, CAMPAIGN
from .source import ValidationError

EXPORT_DIR = PROJECT_DIR / "exports"
EXPERIMENT_FILE = "experiment_results.csv"
POLICY_FILE = "policy_results.csv"


def _read_fact(path: Path, columns: tuple[str, ...]) -> tuple[bytes, list[dict]]:
    payload = path.read_bytes()
    stream = io.StringIO(payload.decode("utf-8"), newline="")
    try:
        reader = csv.reader(stream, strict=True)
        if next(reader, None) != list(columns):
            raise ValidationError(f"{path.name}: unexpected schema or column order")
        rows = []
        for line_number, values in enumerate(reader, start=2):
            if len(values) != len(columns) or any(value != value.strip() for value in values):
                raise ValidationError(f"{path.name}: malformed row {line_number}")
            rows.append(dict(zip(columns, values)))
    except csv.Error as error:
        raise ValidationError(f"{path.name}: invalid CSV: {error}") from error
    if len({row["evidence_id"] for row in rows}) != len(rows):
        raise ValidationError(f"{path.name}: duplicate evidence_id")
    return payload, rows


def _number(row: dict, name: str, *, integer: bool = False) -> Decimal:
    value = row[name]
    pattern = r"[0-9]+" if integer else r"[+-]?[0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?"
    if not re.fullmatch(pattern, value, flags=re.ASCII):
        raise ValidationError(f"{row['evidence_id']}: invalid {'integer' if integer else 'decimal'} {name}")
    return Decimal(value)


def _require(row: dict, **fields: str) -> None:
    for key, expected in fields.items():
        if row[key] != expected:
            raise ValidationError(f"{row['evidence_id']}: expected {key}={expected}")


def _near(row: dict, name: str, expected: Decimal) -> None:
    if abs(_number(row, name) - expected) > Decimal("1e-10") * max(1, abs(expected)):
        raise ValidationError(f"{row['evidence_id']}: {name} does not reconcile")


def _interval(row: dict, *, unavailable: bool = False) -> None:
    if unavailable:
        if row["ci_lower"] or row["ci_upper"]:
            raise ValidationError(f"{row['evidence_id']}: unavailable bounds must be empty")
    elif not _number(row, "ci_lower") <= _number(row, "estimate") <= _number(row, "ci_upper"):
        raise ValidationError(f"{row['evidence_id']}: interval does not contain estimate")


def _validate_experiment(rows: list[dict]) -> None:
    if Counter(row["campaign"] for row in rows) != Counter(CAMPAIGNS):
        raise ValidationError("Experiment must have one row per historical campaign")
    controls = set()
    for row in rows:
        _require(
            row, schema_version="1", evidence_id=f"exp:{row['campaign']}:conversion_lift_pp",
            reference_arm="control", population="full_experiment", metric="conversion_lift_pp",
            confidence_level="0.95", interval_method="newcombe_wilson_method_10",
        )
        rates = []
        for arm in ("email", "control"):
            n = _number(row, f"n_{arm}", integer=True)
            conversions = _number(row, f"conversions_{arm}", integer=True)
            if not 0 <= conversions <= n or n == 0:
                raise ValidationError(f"{row['evidence_id']}: invalid {arm} counts")
            rate = conversions / n
            _near(row, f"conversion_rate_{arm}", rate)
            rates.append(rate)
        controls.add((n, conversions))
        _near(row, "estimate", 100 * (rates[0] - rates[1]))
        _interval(row)
    if len(controls) != 1:
        raise ValidationError("Historical campaigns must share the same control counts")


def _validate_policy(rows: list[dict]) -> dict[int, list[dict]]:
    by_budget = defaultdict(list)
    audience = set()
    for row in rows:
        budget = int(_number(row, "budget_pct", integer=True))
        _require(
            row, schema_version="1", campaign=CAMPAIGN, population=POPULATION,
            budget_pct=str(budget), metric=METRIC, confidence_level="0.95",
            evidence_id=f"pol:{CAMPAIGN}:{budget}:{row['policy']}:{row['comparator']}",
            interval_method="neyman_paired_normal",
        )
        if row["inference_status"] not in {"ok", "sparse", "unavailable"}:
            raise ValidationError(f"{row['evidence_id']}: unsupported inference status")
        _interval(row, unavailable=row["inference_status"] == "unavailable")
        n, email, control = (
            _number(row, key, integer=True) for key in ("n_eligible", "n_email", "n_control")
        )
        if n != email + control or min(email, control) < 1:
            raise ValidationError(f"{row['evidence_id']}: invalid eligible counts")
        audience.add((n, email, control))
        k = _number(row, "send_count", integer=True)
        if k != n * budget // 100:
            raise ValidationError(f"{row['evidence_id']}: send_count must be the shared budget floor")
        _near(row, "realized_send_pct", 100 * k / n)
        _near(row, "p_email", email / n)
        _near(row, "estimated_incremental_purchases", _number(row, "estimate") * n / 1000)
        by_budget[budget].append(row)
    if len(audience) != 1 or set(by_budget) != set(BUDGETS):
        raise ValidationError("Policy results must have one common audience and all supported budgets")
    for budget, group in by_budget.items():
        if Counter((r["policy"], r["comparator"]) for r in group) != Counter(COMPARISONS):
            raise ValidationError(f"{budget}% must have exactly three no-send and three pairwise rows")
        vs_no_send = {r["policy"]: _number(r, "estimate") for r in group if r["comparator"] == "no_send"}
        for row in group:
            reference = vs_no_send.get(row["comparator"], Decimal(0))
            _near(row, "estimate", vs_no_send[row["policy"]] - reference)
    return by_budget


def load_validated_exports(export_dir: Path):
    """Return original payloads and their validated aggregate records."""
    experiment_bytes, experiment = _read_fact(export_dir / EXPERIMENT_FILE, PRIMARY_COLUMNS)
    policy_bytes, policy = _read_fact(export_dir / POLICY_FILE, EXPORT_COLUMNS)
    try:
        _validate_experiment(experiment)
        budgets = _validate_policy(policy)
    except DecimalException:
        raise ValidationError("Numeric fields exceed the supported decimal range") from None
    return experiment_bytes, policy_bytes, experiment, budgets
