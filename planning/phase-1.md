# Phase 1 decisions and verification

## Workspace

The supplied current directory is the implementation root. It started empty, with no Git metadata or applicable `AGENTS.md`. No implementation or planning environment variable was configured and no separate planning directory was identified among the supplied paths. This project uses relative `planning/` for decisions and the implementation root for source code, SQL, tests, and generated data.

## Experiment and analysis precommitments

- The challenge describes 64,000 customers who had purchased within the preceding year. Hillstrom describes random selection of approximately one third for the men’s-merchandise email, one third for the women’s-merchandise email, and one third for no email. Website visits, purchases, and dollars spent were recorded for the next two weeks. [Original MineThatData challenge](https://blog.minethatdata.com/2008/03/minethatdata-e-mail-analytics-and-data.html)
- The observed counts are consistent with the stated approximate thirds. The exact assignment mechanism, fixed versus stochastic arm quotas, any strata or clusters, individual assignment probabilities, and delivery or compliance details remain unverified. The observed proportions are descriptive; the data do not establish exact assignment probabilities.
- Conversion is the primary outcome. Later policy development and evaluation are scoped to `mens_email` and `control`. The candidate send fractions of that eligible audience are 10%, 20%, 30%, 40%, and 50%. The featured budget is 20%. The full three-arm historical readout has a separate entry point. Policy holdout assignments and outcomes are read through the evaluator entry point after freezing policy inputs and scores.
- The publisher defines `recency` in months since last purchase and `history` as dollars spent in the prior year. The `spend` response refers to the following two weeks and is stored as `post_campaign_spend`. Preserve the source’s category spelling `Surburban` in `zip_code`. [Original MineThatData challenge](https://blog.minethatdata.com/2008/03/minethatdata-e-mail-analytics-and-data.html)

## Release and validation decisions

- Two HTTP downloads from the original link returned the same 3,964,977 bytes. Observed SHA-256 `0e5893329d8b93cefecc571777672028290ab69865718020c78c7284f291aece`. HTTPS for the CSV failed certificate verification. The exact requested challenge-page URL loaded via curl. The challenge invited analysis and sharing results. Explicit licensing or redistribution permission remains unverified. [Original publisher CSV](http://www.minethatdata.com/Kevin_Hillstrom_MineThatData_E-MailAnalytics_DataMiningChallenge_2008.03.20.csv)
- Pin the byte-level fingerprint, exact ordered header, 64,000 records, and exact observed counts by source arm. These are release integrity checks. The experiment description alone is insufficient to infer these exact counts. Ingests with unverified bytes fail. The README records the release review process.
- The verified CSV header is `recency,history_segment,history,mens,womens,zip_code,newbie,channel,segment,visit,conversion,spend`. Recency is a small integer between 1 and 12. The historical flags and binary outcomes are small integers limited to 0 and 1. Dollar fields are finite nonnegative decimals stored as DuckDB DOUBLE. Spend bands, ZIP-area labels, channel, and mapped assignment use VARCHAR.
- `Mens E-Mail` maps to `mens_email`, `Womens E-Mail` maps to `womens_email`, and `No E-Mail` maps to `control`. Blank fields, malformed records, unrecognized labels, and out-of-domain numeric values are fatal. Potential cross-field implications are informative checks. Hillstrom’s definitions establish a website visit and a purchase in the same two-week period, with no stated channel linkage or reconciliation rules sufficient to use these implications as hard validations.
- The exact-duplicate check compares all 12 parsed CSV fields before conversion. There are 1,072 repeated-record groups involving 7,634 rows, with 6,562 rows beyond the first occurrence in each group. Equal observed values can describe separate customers. Without a source identifier there is no way to distinguish that from a duplicated upstream record. Retain every row and use the byte fingerprint plus 1-based CSV data-record ordinal for a stable key. Identical values may appear in both splits, with disjoint row keys.
- Use ascending SHA-256 order of the versioned seed, arm, and source-row string within arm, with numeric ordinal as a tie-breaker. Seed 42 is the default. Assign the first `floor(4n/5)` rows to development. Source fingerprints namespace row keys. Feature and outcome values and the fingerprint are excluded from the ranking calculation.

## Observed acceptance results

| Arm | Source count | Share | Development | Holdout |
| --- | ---: | ---: | ---: | ---: |
| `mens_email` | 21,307 | 33.2922% | 17,045 | 4,262 |
| `womens_email` | 21,387 | 33.4172% | 17,109 | 4,278 |
| `control` | 21,306 | 33.2906% | 17,044 | 4,262 |
| Total | 64,000 | 100% | 51,198 | 12,802 |

All 12 columns had zero missing fields. The binary outcomes had zero invalid values. There were 9,394 website visits and 578 conversions. Two-week spend ranged from $0 to $499, with zero nonfinite or negative values. The three cross-field checks each found zero records.

- The pinned dependency install and `python -m pip check` passed on macOS arm64 with Python 3.11.18.
- `python -m campaign_budget ingest --csv data/raw/hillstrom.csv` built the requested DuckDB snapshot and manifest. Repeating the command yielded identical sorted memberships and identical manifests, with all 64,000 keys covered exactly once, correct assignment on every split row, and zero overlap.
- `python -m unittest discover -s tests -v` passed four tests covering repeat ingestion, interface projections and scopes, duplicate retention, malformed inputs and labels, byte drift, and membership invariance after feature and outcome changes and input shuffling in a fixture.
- The real inputs exposed 34,089 development rows, 8,524 scoring rows with features and join key, the same 8,524 evaluator rows with assignments and outcomes, and 64,000 historical rows. The full experiment is available through the historical entry point. No historical lift estimation or targeting models were run in this phase.
