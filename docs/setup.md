# Reproduce on macOS

Start in the repository root. Use Python 3.11 on Apple Silicon. Homebrew users can install the interpreter with `brew install python@3.11`. The default workflow runs locally with the pinned dependencies and an offline memo provider.

```sh
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip check
```

## Source and ingestion

Open [Kevin Hillstrom’s original MineThatData challenge](https://blog.minethatdata.com/2008/03/minethatdata-e-mail-analytics-and-data.html?m=0). Use the following download block only when the original file is absent. The post links to the original CSV over HTTP. The publisher’s HTTP endpoint returned the file twice with identical bytes. The HTTPS file endpoint failed certificate validation.

```sh
mkdir -p data/raw
curl --fail --location --silent --show-error \
  'http://www.minethatdata.com/Kevin_Hillstrom_MineThatData_E-MailAnalytics_DataMiningChallenge_2008.03.20.csv' \
  --output data/raw/hillstrom.csv
shasum -a 256 data/raw/hillstrom.csv
```

The expected SHA-256 is `0e5893329d8b93cefecc571777672028290ab69865718020c78c7284f291aece`. If the download fails, save a copy of the original CSV and pass its path to `--csv`. Keep the original bytes when saving or copying the file. The raw and processed directories are excluded by `.gitignore`.

Hillstrom invited readers to analyze the CSV for the public challenge and share their findings. The challenge page and CSV give no explicit license or redistribution terms. This project attributes the data to Kevin Hillstrom / MineThatData and keeps both the raw CSV and the row-level DuckDB snapshot local. [Original challenge and participation guidance](https://blog.minethatdata.com/2008/03/minethatdata-e-mail-analytics-and-data.html)

A changed fingerprint fails before ingestion. Revalidating a new release requires a code change to the source contract and an entry in [the decision log](../planning/phase-1.md) recording provenance, old and new SHA-256 values, schema and semantic review, counts, duplicate and outcome checks, and the effect on keys and splits. The CLI has no fingerprint bypass.

## Run the complete pipeline

Run this block from the root after activation. Each analysis resolves its working files relative to the Python package. The memo accepts an explicit output path. Rerunning in place replaces generated results. Use the isolated procedure below to preserve an earlier snapshot.

```sh
python -m campaign_budget ingest --csv data/raw/hillstrom.csv
python -m campaign_budget experiment
python -m campaign_budget policies
python -m campaign_budget powerbi
python -m campaign_budget memo --campaign mens_email --budget 20 --provider mock --out docs/memos/mens_email_20.md
python -m unittest discover -s tests -v
```

Check the [manifest fields](data_dictionary.md), [historical tables](experiment_readout.md), [policy tables](policy_readout.md), [report reconciliation](../powerbi/reconciliation.md) and [memo](memos/mens_email_20.md). Ingestion creates the DuckDB file and sidecar. It stages both, then publishes them in sequence. If interrupted, use the database’s embedded manifest as the snapshot record and rerun ingestion before continuing.

## Regenerate in an empty directory

From the activated project root, run the following in one terminal. This copies the implementation, SQL, tests and pins only. A subshell runs the pipeline from the new directory using the original virtual environment and a read-only input path. The final check compares the new outputs to the repository snapshots. It also compares all database tables when a local reference database exists.

```sh
CSV="$PWD/data/raw/hillstrom.csv"
RUN=$(mktemp -d)
cp -R campaign_budget sql tests requirements.txt "$RUN/"
(
  set -e
  cd "$RUN"
  unset PYTHONPATH
  python -m campaign_budget ingest --csv "$CSV"
  python -m campaign_budget experiment
  python -m campaign_budget policies
  python -m campaign_budget powerbi
  python -m campaign_budget memo --campaign mens_email --budget 20 --provider mock --out docs/memos/mens_email_20.md
  python -m unittest discover -s tests -v
)
python scripts/verify_release.py "$RUN" "$CSV"
```

The temporary directory contains customer records. Keep it private and remove that run directory after review. A mismatch reports the failed check or file. Check the source bytes and pinned versions first. See the [recorded run](verification.md).

## Demo without the CSV

Download [index.html](../index.html) and open it in a browser. It contains the aggregate facts and budget decisions. It works offline, with an external link to the original publisher. After regenerating the exports, run `python scripts/build_demo.py` from the project root to refresh the embedded data. It uses the local mock and the existing decision rule.

Open the [script](demo_script.md) and the [offline memo](memos/mens_email_20.md). To regenerate the memo alone, run its command above against the two supplied aggregate exports. Each run writes Markdown and a companion JSON. The optional paid adapter requires explicit selection and environment configuration. Keep secrets in the local environment. [Provider instructions](memo.md)

The `powerbi` command prepares the four import tables and expected values. Open the [saved snapshot](../powerbi/Campaign%20Budget%20Simulator.pbix) in Windows Desktop, or use the [report captures](images/) on macOS. A new CSV run requires updating the embedded sources to change the saved report. [Build and refresh](../powerbi/build_report.md)

## Before sharing

Run `git status --short` and `git ls-files data/`. The latter should return zero files. Keep customer keys, model scores, local databases, raw files, secrets and virtual environments out of Git. Inspect new report models for embedded data and personal paths before including them. The included report uses the four aggregate tables.
