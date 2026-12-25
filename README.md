# Campaign Budget Simulator

**[Launch the live simulator](https://pritamsing04.github.io/Campaign-Budget-Simulator/)** · [Download the offline HTML file](https://github.com/pritamsing04/Campaign-Budget-Simulator/raw/refs/heads/main/index.html)

Choose **Data source** to see the original experiment. On **Send budget**, switch between 20% and 40% to compare the same targeting strategies at two send limits. Open **Decision** to download the recommendation for your selection.

The demo runs entirely in a browser using aggregate results. For an offline copy, download the HTML file and double-click it in Finder or File Explorer.

**If only one customer in five can receive an email, who should get it?** In Kevin Hillstrom’s randomized retail experiment, both emails increased two-week purchases on average. At the featured 20% send limit, the evidence supports **withholding rollout and collecting more randomized purchase data**. The largest estimate comes from a random list with only two contributing control purchases.

[Two-minute demo](docs/demo_script.md) · [Decision memo](docs/memos/mens_email_20.md) · [Reproduction record](docs/verification.md) · [macOS setup](docs/setup.md)

![Power BI Budget Simulator at 20%, showing 1,704 sends and all six contrasts](docs/images/budget-20.png)

## Did the campaigns work?

The full experiment contains 64,000 assignments. Both comparisons use the same no-email group, with 122 purchases among 21,306 customers (0.573%).

| Email assignment | Purchasers / assigned | Purchase rate | Lift vs control in percentage points | Pointwise 95% interval |
| --- | ---: | ---: | ---: | ---: |
| Men’s merchandise | 267 / 21,307 | 1.253% | +0.681 | [+0.501, +0.864] |
| Women’s merchandise | 189 / 21,387 | 0.884% | +0.311 | [+0.150, +0.475] |

Random assignment supports an effect of assigning each campaign in the original audience over two weeks. The shared control makes the estimates dependent. The men’s email and 20% scenario were specified before policy evaluation. [Historical analysis](docs/experiment_readout.md) · [Baseline and spend distributions](docs/experiment_eda.md)

## Who should receive the men’s email?

Three frozen rankings each select 1,704 of the same 8,524 eligible holdout customers. Each result below measures **additional purchases per 1,000 eligible customers** relative to sending nobody the email.

| Ranking | Estimate | Pointwise 95% interval | Decision evidence |
| --- | ---: | ---: | --- |
| Uplift, predicted change in purchase probability | +1.642 | [−0.360, +3.645] | Spans zero |
| Recency, most recent buyers first | +1.642 | [−0.654, +3.938] | Spans zero |
| Seeded random order | +2.816 | [+0.979, +4.653] | Sparse, diagnostic only |

Uplift minus recency is 0.000 [−2.682, +2.682]. Different customers can produce the same estimated total. All three direct intervals allow either ranking to perform better. These retrospective estimates condition on the fitted models and assume exchangeable assignment within the eligible holdout. Future audiences, delivery, costs and margins remain uncertain. [All budgets](docs/policy_readout.md) · [Estimator and assumptions](docs/policy_methodology.md)

## Reproduce locally

Use Python 3.11 on macOS. Obtain the original CSV separately and check its fingerprint before running the pipeline. Redistribution terms remain unverified. The repository supplies aggregate results and an offline demo. [Kevin Hillstrom’s MineThatData challenge](https://blog.minethatdata.com/2008/03/minethatdata-e-mail-analytics-and-data.html?m=0) · [Download and setup](docs/setup.md)

```sh
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m pip check
python -m campaign_budget ingest --csv data/raw/hillstrom.csv
python -m campaign_budget experiment
python -m campaign_budget policies
python -m campaign_budget powerbi
python -m campaign_budget memo --campaign mens_email --budget 20 --provider mock --out docs/memos/mens_email_20.md
python -m unittest discover -s tests -v
```

## How the evidence moves

| Stage | Implementation | What to inspect |
| --- | --- | --- |
| Validate the release and split each arm | [Python](campaign_budget/ingest.py) and [DuckDB SQL](sql/) | [Data and metric definitions](docs/data_dictionary.md) |
| Count purchases across all assignments | [Experiment](campaign_budget/experiment.py) | [Two historical contrasts](exports/experiment_results.csv) |
| Train on development, rank without labels, evaluate frozen sends | [Scoring](campaign_budget/policy_model.py) and [evaluation](campaign_budget/policy_evaluation.py) | [30 policy contrasts](exports/policy_results.csv) |
| Validate aggregate facts and build dimensions | [Power BI imports](powerbi/import/) and [DAX](powerbi/measures.dax) | [CSV contract](docs/export_contract.md) and [expected display](powerbi/reconciliation.md) |
| Check structured claims and render the action locally | [Memo rules](docs/memo.md) | [Seven evidence records and source hashes](docs/memos/mens_email_20.json) |

Open the [two-page PBIX](powerbi/Campaign%20Budget%20Simulator.pbix) in Windows Power BI Desktop. The saved report embeds aggregate snapshots. Both pages rendered in Desktop, and the 20% → 40% → clear → 20% interaction passed. The historical table may require horizontal scrolling. See [Desktop checks and open items](docs/verification.md#desktop), [assembly and refresh](powerbi/build_report.md), [interview notes](docs/portfolio_notes.md) and the [decision log](planning/phase-6.md).
