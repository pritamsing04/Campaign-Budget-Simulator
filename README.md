# Campaign Budget Simulator

Phase 1 builds a validated local DuckDB snapshot of Kevin Hillstrom’s randomized email experiment. It prepares the historical readout and the development and holdout inputs for a later fixed-budget targeting comparison.

## macOS setup

From the project directory, use Python 3.11. If you need an interpreter, install Python 3.11 with Homebrew using `brew install python@3.11`.

```sh
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip check
```

The requirements file pins pandas, DuckDB, and their transitive dependencies. Setup was verified on Apple Silicon with Python 3.11.18.

## Source and ingestion

Open [Kevin Hillstrom’s original MineThatData challenge](https://blog.minethatdata.com/2008/03/minethatdata-e-mail-analytics-and-data.html?m=0). The post links to the original CSV over HTTP. The publisher’s HTTP endpoint returned the file twice with identical bytes. The HTTPS file endpoint failed certificate validation.

```sh
mkdir -p data/raw
curl --fail --location --silent --show-error \
  'http://www.minethatdata.com/Kevin_Hillstrom_MineThatData_E-MailAnalytics_DataMiningChallenge_2008.03.20.csv' \
  --output data/raw/hillstrom.csv
shasum -a 256 data/raw/hillstrom.csv
python -m campaign_budget ingest --csv data/raw/hillstrom.csv
python -m unittest discover -s tests -v
```

The expected SHA-256 is `0e5893329d8b93cefecc571777672028290ab69865718020c78c7284f291aece`. If the download fails, save a copy of the original CSV and pass its path to `--csv`. Keep the original bytes when saving or copying the file. The raw and processed directories are excluded by `.gitignore`.

Hillstrom invited readers to analyze the CSV for the public challenge and share their findings. The challenge page and CSV give no explicit license or redistribution terms. This project attributes the data to Kevin Hillstrom / MineThatData and keeps both the raw CSV and the row-level DuckDB snapshot local. [Original challenge and participation guidance](https://blog.minethatdata.com/2008/03/minethatdata-e-mail-analytics-and-data.html)

A changed fingerprint fails before ingestion. Revalidating a new release requires a code change to the source contract and an entry in [the decision log](planning/phase-1.md) recording provenance, old and new SHA-256 values, schema and semantic review, counts, duplicate and outcome checks, and the effect on keys and splits. The CLI has no fingerprint bypass.

## Output and split

The CLI writes `data/processed/campaign.duckdb` and `data/processed/ingestion_manifest.json`. DuckDB contains `customers`, `customer_splits`, `data_dictionary`, and `data_quality_results`. The database also embeds its matching manifest in `ingestion_metadata`. Ingestion stages both files and publishes after validation. If interrupted between publishing the two files, the embedded manifest describes the published database. Rerun ingestion to refresh the sidecar.

Each arm is split separately. The default seed is 42. The split ranks rows within arm by SHA-256 of the versioned ASCII string `campaign-budget-split-v1:<seed>:<arm>:<source_row>` in ascending order, with numeric source-row ordinal as the tie-breaker. The first `floor(4 * arm_count / 5)` rows enter development, and the rest enter holdout. The manifest records the algorithm, fingerprint, seed, rounding rule, and counts. Outcomes and feature values are excluded from ranking. If only the outcomes change in a fixture, ordinal memberships stay the same and the fingerprint-bound keys change.

The source describes one record per experimental customer and gives no customer ID. The stable key combines the verified file’s fingerprint and the 1-based CSV data-record ordinal. All rows are retained, including records with identical values. The key establishes row uniqueness. Customer uniqueness cannot be independently verified from this file.

## Analysis inputs

```python
from campaign_budget.access import (
    development_model_input,
    historical_experiment,
    holdout_evaluation_data,
    holdout_scoring_input,
)
from campaign_budget.source import FEATURE_COLUMNS
```

| Entry point | Audience | Returned fields |
| --- | --- | --- |
| `development_model_input()` | Development, men’s email and control | Customer key, features, arm, conversion |
| `holdout_scoring_input()` | Holdout, men’s email and control | Customer key and features |
| `holdout_evaluation_data()` | Evaluator, same policy holdout | Customer key, arm, conversion, visit, post-campaign spend |
| `historical_experiment()` | All 64,000 experiment rows across all three arms | Customer key, features, arm, conversion, visit, post-campaign spend |

Use `FEATURE_COLUMNS` to select predictors. It contains `recency`, `history_segment`, `history`, `mens`, `womens`, `zip_code`, `newbie`, and `channel`. Recency is months since last purchase. `history` is dollars spent in the year before the experiment. `post_campaign_spend` is dollars spent during the two-week response window. The score interface includes the customer key for joining frozen scores to evaluation data.

These entry points are workflow controls for a local research project. Anyone with local database or CSV access can read the underlying assignments and outcomes. Keep the full historical readout separate from policy fitting and tuning. Evaluate only after scoring and policy choices are frozen.

Conversion is primary. The targeting campaign is `mens_email` against no email, with send budgets of 10%, 20%, 30%, 40%, and 50% of the eligible audience. The featured budget is 20%. See [Phase 1 decisions and verification](planning/phase-1.md).

## Historical experiment

After Phase 1 ingestion, run:

```sh
python -m campaign_budget experiment
python -m unittest discover -s tests -v
```

The command reads the verified snapshot and regenerates the [historical readout](docs/experiment_readout.md), [EDA](docs/experiment_eda.md), and [aggregate CSV exports](docs/export_contract.md). The two primary comparisons report email-minus-control conversion lift in percentage points with pointwise 95% Newcombe intervals. The reports use the full experiment and are separate from targeting development and holdout evaluation. See [Phase 2 decisions and verification](planning/phase-2.md).
