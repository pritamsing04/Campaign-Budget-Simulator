"""Read-only cross-check of a generated release against the pinned CSV and repo."""

import csv
import hashlib
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path
from statistics import NormalDist, mean, variance

import duckdb

ROOT = Path(__file__).resolve().parents[1]
Z = NormalDist().inv_cdf(0.975)
BUDGETS = (10, 20, 30, 40, 50)
ARMS = {"Mens E-Mail": "mens_email", "Womens E-Mail": "womens_email", "No E-Mail": "control"}
POLICIES = ("uplift", "recency", "random")
PAIRS = {(p, "no_send") for p in POLICIES} | {
    ("uplift", "recency"), ("uplift", "random"), ("recency", "random")
}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def records(path):
    with path.open(newline="", encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def compare_numbers(row, **expected):
    for field, value in expected.items():
        if not math.isclose(float(row[field]), value, rel_tol=0, abs_tol=1e-10):
            raise ValueError((row["evidence_id"], field, row[field], value))


def check_split(db, csv_path, processed):
    manifest = json.loads((processed / "ingestion_manifest.json").read_text())
    fingerprint = digest(csv_path)
    assert fingerprint == "0e5893329d8b93cefecc571777672028290ab69865718020c78c7284f291aece"
    assert fingerprint == manifest["source"]["sha256"]
    assert json.loads(db.execute("SELECT manifest FROM ingestion_metadata").fetchone()[0]) == manifest
    assert db.execute("SELECT count(*) FROM data_quality_results WHERE status = 'fail'").fetchone()[0] == 0
    raw = records(csv_path)
    assert len(raw) == 64000
    ranks = defaultdict(list)
    for i, row in enumerate(raw, 1):
        arm = ARMS[row["segment"]]
        token = f"campaign-budget-split-v1:42:{arm}:{i}".encode("ascii")
        ranks[arm].append((hashlib.sha256(token).digest(), i))
    expected = {}
    for arm, order in ranks.items():
        for rank, (_, i) in enumerate(sorted(order)):
            split = "development" if rank < len(order) * 4 // 5 else "holdout"
            expected[i] = (f"{fingerprint}:{i}", arm, split, int(raw[i-1]["conversion"]))
    joined = db.execute("""
        SELECT source_row, customer_key, arm, split, conversion
        FROM customers FULL JOIN customer_splits USING (customer_key, arm)
        ORDER BY source_row
    """).fetchall()
    assert joined == [(i, *expected[i]) for i in range(1, 64001)]
    print("Source and membership", fingerprint, Counter((r[2], r[3]) for r in joined))


def wilson(k, n):
    center = (k + Z**2 / 2) / (n + Z**2)
    radius = Z * math.sqrt(k * (1 - k/n) + Z**2 / 4) / (n + Z**2)
    return center - radius, center + radius


def check_history(db, rows):
    counts = {arm: (k, n) for arm, k, n in db.execute(
        "SELECT arm, sum(conversion), count(*) FROM customers GROUP BY arm"
    ).fetchall()}
    print("Purchasers and assigned", counts)
    assert sorted(r["campaign"] for r in rows) == ["mens_email", "womens_email"]
    c, m = counts["control"]
    q = c / m
    low, high = wilson(c, m)
    for row in rows:
        k, n = counts[row["campaign"]]
        p = k / n
        left, right = wilson(k, n)
        assert row["reference_arm"] == "control"
        compare_numbers(row, n_email=n, n_control=m, conversions_email=k, conversions_control=c,
                        conversion_rate_email=p, conversion_rate_control=q, confidence_level=.95,
                        estimate=100*(p-q), ci_lower=100*(p-q-math.hypot(p-left, high-q)),
                        ci_upper=100*(p-q+math.hypot(right-p, q-low)))


def check_policies(db, processed, policies):
    db.execute("CREATE TEMP TABLE scores AS SELECT * FROM read_csv_auto(?)", [str(processed / "policy_scores.csv")])
    cohort = db.execute("""
        SELECT arm, conversion, s.* FROM customers
        JOIN customer_splits USING (customer_key, arm)
        LEFT JOIN scores s USING (customer_key)
        WHERE split='holdout' AND arm IN ('mens_email', 'control')
    """)
    names = [column[0] for column in cohort.description]
    people = [dict(zip(names, row)) for row in cohort.fetchall()]
    n = len(people)
    assert n == db.execute("SELECT count(*) FROM scores").fetchone()[0] == 8524
    assert len({p["customer_key"] for p in people}) == n
    assert Counter(p["arm"] for p in people) == {"mens_email": 4262, "control": 4262}
    assert len(policies) == 30
    assert len({row["evidence_id"] for row in policies}) == 30
    for budget in BUDGETS:
        k = n * budget // 100
        rows = [r for r in policies if int(r["budget_pct"]) == budget]
        assert {(r["policy"], r["comparator"]) for r in rows} == PAIRS
        masks = {"no_send": [False] * n}
        for policy in POLICIES:
            mask = [p[f"send_{policy}_{budget}"] for p in people]
            assert sum(mask) == k
            assert mask == [p[f"rank_{policy}"] <= k for p in people]
            masks[policy] = mask
        for row in rows:
            a, b = row["policy"], row["comparator"]
            assert row["evidence_id"] == f"pol:mens_email:{budget}:{a}:{b}"
            sample = defaultdict(list)
            for person, first, second in zip(people, masks[a], masks[b]):
                sample[person["arm"]].append((int(first)-int(second))*person["conversion"])
            email, control = sample["mens_email"], sample["control"]
            effect = 1000 * (mean(email) - mean(control))
            width = 1000 * Z * math.sqrt(variance(email)/len(email) + variance(control)/len(control))
            events = [sum(map(abs, arm)) for arm in (email, control)]
            status = "ok" if min(events) >= 5 else "sparse"
            assert width > 0 and row["inference_status"] == status
            compare_numbers(row, n_eligible=n, n_email=len(email), n_control=len(control),
                            p_email=.5, send_count=k, realized_send_pct=100*k/n,
                            estimate=effect, ci_lower=effect-width, ci_upper=effect+width,
                            confidence_level=.95, estimated_incremental_purchases=effect*n/1000)
            if budget == 20:
                print(a, b, events, effect, effect-width, effect+width, status)
    print("Interval diagnostics", Counter(r["inference_status"] for r in policies))


def check_memo(run, facts):
    path = run / "docs/memos/mens_email_20.md"
    memo = json.loads(path.with_suffix(".json").read_text())
    packet = memo["evidence_packet"]
    assert memo["provider"] == "mock" and digest(path) == memo["markdown_sha256"]
    assert memo["result"]["proposed_action"] == "withhold_rollout"
    for name in ("experiment_results.csv", "policy_results.csv"):
        assert packet["sources"][name] == digest(run / "exports" / name)
    expected = {r["evidence_id"]: r for r in facts if r["campaign"] == "mens_email"
                and r.get("budget_pct", "20") == "20"}
    items = [packet["historical"], *packet["policies"]]
    claims = [memo["result"]["historical"], *memo["result"]["comparisons"]]
    assert len(expected) == len(items) == len(claims) == 7
    assert {x["evidence_id"] for x in items} == {x["evidence_id"] for x in claims} == set(expected)
    rendered = path.read_text().splitlines()
    for item in items:
        key = item["evidence_id"]
        row = expected[key]
        line, = [line for line in rendered if key in line and
                 (line.startswith("|") or key.startswith("exp:"))]
        for field, value in item["fields"].items():
            assert str(value) == row[field], (key, field)
        for field in ("estimate", "ci_lower", "ci_upper"):
            assert f"{float(row[field]):+.3f}" in line
        if "policy" in row:
            assert row["inference_status"] == item["inference_status"]
            assert f"| {row['inference_status']} |" in line


def main(run, csv_path):
    processed = run / "data/processed"
    with duckdb.connect(str(processed / "campaign.duckdb"), read_only=True) as db:
        check_split(db, csv_path, processed)
        history = records(run / "exports/experiment_results.csv")
        policies = records(run / "exports/policy_results.csv")
        check_history(db, history)
        check_policies(db, processed, policies)
        db.execute("DROP TABLE scores")
        reference = ROOT / "data/processed/campaign.duckdb"
        if reference.exists() and reference.resolve() != (processed / "campaign.duckdb").resolve():
            with duckdb.connect(str(reference), read_only=True) as prior:
                assert db.execute("SHOW TABLES").fetchall() == prior.execute("SHOW TABLES").fetchall()
                for table, in db.execute("SHOW TABLES").fetchall():
                    sql = f'SELECT * FROM "{table}" ORDER BY ALL'
                    assert db.execute(sql).fetchall() == prior.execute(sql).fetchall(), table
                print("Matched all logical DuckDB tables")
    imports = run / "powerbi/import"
    campaigns = [r["campaign"] for r in records(imports / "dim_campaign.csv")]
    assert sorted(campaigns) == sorted(set(ARMS.values()) - {"control"})
    assert sorted(int(r["budget_pct"]) for r in records(imports / "dim_budget.csv")) == list(BUDGETS)
    for name in ("experiment_results.csv", "policy_results.csv"):
        assert digest(imports / name) == digest(run / "exports" / name)
    check_memo(run, history + policies)
    artifacts = [
        "data/processed/ingestion_manifest.json", "data/processed/policy_scores.csv",
        "docs/experiment_eda.md", "docs/experiment_readout.md", "docs/policy_readout.md",
        "docs/memos/mens_email_20.md", "docs/memos/mens_email_20.json",
        "exports/experiment_results.csv", "exports/experiment_secondary.csv",
        "exports/policy_results.csv", "powerbi/reconciliation.md",
        "powerbi/import/dim_budget.csv", "powerbi/import/dim_campaign.csv",
        "powerbi/import/experiment_results.csv", "powerbi/import/policy_results.csv",
    ]
    for relative in artifacts:
        assert digest(run / relative) == digest(ROOT / relative), relative
        print(digest(run / relative), relative)


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) != 3:
        sys.exit("Usage: python scripts/verify_release.py RUN_DIRECTORY SOURCE_CSV")
    main(Path(sys.argv[1]), Path(sys.argv[2]))
