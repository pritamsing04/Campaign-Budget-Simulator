"""CSV contract and validation for the original MineThatData release."""

import csv
import hashlib
import io
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

SOURCE_PAGE = (
    "https://blog.minethatdata.com/2008/03/"
    "minethatdata-e-mail-analytics-and-data.html?m=0"
)
DOWNLOAD_URL = (
    "http://www.minethatdata.com/"
    "Kevin_Hillstrom_MineThatData_E-MailAnalytics_DataMiningChallenge_2008.03.20.csv"
)
ARM_LABELS = {
    "Mens E-Mail": "mens_email",
    "Womens E-Mail": "womens_email",
    "No E-Mail": "control",
}
FEATURE_COLUMNS = (
    "recency", "history_segment", "history", "mens", "womens", "zip_code",
    "newbie", "channel",
)
OUTCOME_COLUMNS = ("conversion", "visit", "post_campaign_spend")
SOURCE_HEADER = (*FEATURE_COLUMNS, "segment", "visit", "conversion", "spend")
BINARY_COLUMNS = ("mens", "womens", "newbie", "visit", "conversion")


class ValidationError(ValueError):
    """The input or processed data violated the release contract."""


@dataclass(frozen=True)
class SourceRelease:
    sha256: str
    row_count: int
    arm_counts: dict[str, int]


HILLSTROM = SourceRelease(
    sha256="0e5893329d8b93cefecc571777672028290ab69865718020c78c7284f291aece",
    row_count=64_000,
    arm_counts={"mens_email": 21_307, "womens_email": 21_387, "control": 21_306},
)


def _read_csv(data: bytes) -> pd.DataFrame:
    # A strict reader detects short, long and blank records instead of filling
    # or skipping them. Read and fingerprint the same snapshot of the bytes.
    stream = io.StringIO(data.decode("utf-8"), newline="")
    reader = csv.reader(stream, strict=True)
    try:
        header = next(reader, None)
        if header != list(SOURCE_HEADER):
            raise ValidationError(f"Unexpected CSV header: {header!r}")
        rows = []
        for row in reader:
            if len(row) != len(SOURCE_HEADER):
                raise ValidationError(
                    f"CSV line {reader.line_num}: expected {len(SOURCE_HEADER)} fields, "
                    f"found {len(row)}"
                )
            rows.append(row)
    except csv.Error as error:
        raise ValidationError(f"Malformed CSV near line {reader.line_num}: {error}") from error
    return pd.DataFrame(rows, columns=SOURCE_HEADER, dtype="string")


def _require_values(column: pd.Series, valid: pd.Series, domain: str) -> None:
    if not valid.all():
        index = valid[~valid].index[0]
        raise ValidationError(
            f"Source row {index + 1}: {column.name} must be {domain}, "
            f"found {column.loc[index]!r}"
        )


def load_source(path: Path, release: SourceRelease = HILLSTROM) -> tuple[pd.DataFrame, dict]:
    data = path.read_bytes()
    fingerprint = hashlib.sha256(data).hexdigest()
    if fingerprint != release.sha256:
        raise ValidationError(
            f"Unverified CSV SHA-256 {fingerprint}; expected {release.sha256}. "
            "Obtain the pinned release or follow the documented source revalidation process."
        )

    raw = _read_csv(data)
    if len(raw) != release.row_count:
        raise ValidationError(f"Expected {release.row_count} records, found {len(raw)}")
    missing = raw.apply(lambda column: column.str.strip().eq("").sum())
    if missing.any():
        raise ValidationError(f"Missing CSV fields by column: {missing[missing > 0].to_dict()}")

    arm = raw["segment"].map(ARM_LABELS)
    _require_values(raw["segment"], arm.notna(), f"one of {tuple(ARM_LABELS)}")
    arm_counts = arm.value_counts().to_dict()
    if arm_counts != release.arm_counts:
        raise ValidationError(f"Expected arm counts {release.arm_counts}, found {arm_counts}")

    duplicates = {
        "groups": int(raw[raw.duplicated(keep=False)].drop_duplicates().shape[0]),
        "rows_in_groups": int(raw.duplicated(keep=False).sum()),
        "excess_rows": int(raw.duplicated().sum()),
    }

    customers = raw.rename(columns={"spend": "post_campaign_spend"}).drop(columns="segment")
    customers.insert(0, "arm", arm)
    customers.insert(0, "source_row", range(1, len(raw) + 1))
    customers.insert(0, "customer_key", fingerprint + ":" + customers["source_row"].astype(str))
    for name in BINARY_COLUMNS:
        column = customers[name]
        _require_values(column, column.isin(["0", "1"]), "0 or 1")
        customers[name] = column.astype("int8")

    recency = customers["recency"]
    _require_values(recency, recency.isin([str(n) for n in range(1, 13)]), "1–12 months")
    customers["recency"] = recency.astype("int8")
    for name in ("history", "post_campaign_spend"):
        column = customers[name]
        _require_values(
            column, column.str.fullmatch(r"[0-9]+(?:\.[0-9]+)?", na=False),
            "a nonnegative decimal",
        )
        values = pd.to_numeric(column, errors="coerce").astype("float64")
        _require_values(column, np.isfinite(values), "finite")
        customers[name] = values

    return customers, {
        "landing_page": SOURCE_PAGE,
        "download_url": DOWNLOAD_URL,
        "sha256": fingerprint,
        "size_bytes": len(data),
        "header": list(raw.columns),
        "row_count": len(raw),
        "arm_counts": arm_counts,
        "arm_proportions": {key: count / len(raw) for key, count in arm_counts.items()},
        "missing_by_source_column": missing.to_dict(),
        "exact_duplicate_records": duplicates,
    }
