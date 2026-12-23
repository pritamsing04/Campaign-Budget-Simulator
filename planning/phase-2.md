# Phase 2 decisions and verification

## Workspace and prerequisites

Used the implementation root resolved by `campaign_budget/access.py` and the relative `planning/` directory recorded in [Phase 1](phase-1.md). No environment override or applicable `AGENTS.md` was present.

The Phase 1 sidecar and embedded manifests matched. The snapshot contains 64,000 records with the pinned SHA-256 `0e5893329d8b93cefecc571777672028290ab69865718020c78c7284f291aece`. The ordered source schema, feature definitions, quality results, and original allocation and window descriptions were reviewed before analysis. The hard quality checks passed. The experiment CLI rejects missing or inconsistent snapshots and validates live arm counts and outcome domains before writing results.

## Historical analysis decisions

- Compare each email arm independently against the shared no-email arm by assignment, retaining all assigned customers across both Phase 1 splits. Analyze conversion as primary, in email-minus-control percentage points.
- Use pointwise two-sided 95% Newcombe method 10 intervals based on uncorrected Wilson scores for each arm. The method accommodates zero events with nonempty denominators. No simultaneous inference or direct campaign-versus-campaign contrast is reported. [Newcombe (1998)](https://pubmed.ncbi.nlm.nih.gov/9595617/)
- Summarize baseline distributions and missingness across the eight Phase 1 features descriptively. Sample differences are compatible with random assignment. No subgroup treatment effects or balance-test thresholds are used for decisions.
- Report visits and spend as secondary arm summaries. All assigned customers are in the spend mean denominator, including zeroes. The release expresses spend to the cent, so the spend sum uses fixed-point dollars. Describe the purchase-status decomposition and positive-spend median as post-assignment summaries. No spend-effect intervals are reported.
- The full-experiment readout and EDA are reserved for historical analysis. The later targeting comparison remains `mens_email` versus `control`, with the Phase 1 budgets of 10%, 20%, 30%, 40%, and 50%, featuring 20%. The historical ordering does not determine the targeting campaign.
- Exact allocation details and delivery compliance remain unverified. Inference covers assignment in the observed two-week experiment. Phase 1’s reuse findings still apply.

## Verified results

| Arm | Assigned | Conversions | Conversion rate | Visits | Visit rate | Mean spend per assigned customer |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `control` | 21,306 | 122 | 0.572609% | 2,262 | 10.616728% | $0.652789 |
| `mens_email` | 21,307 | 267 | 1.253109% | 3,894 | 18.275684% | $1.422617 |
| `womens_email` | 21,387 | 189 | 0.883714% | 3,238 | 15.140038% | $1.077202 |

| Comparison | Conversion lift (pp) | Pointwise 95% CI (pp) |
| --- | ---: | ---: |
| `mens_email` vs `control` | +0.680501 | [+0.501434, +0.864072] |
| `womens_email` vs `control` | +0.311106 | [+0.150166, +0.474547] |

- Ran `python -m campaign_budget experiment` repeatedly. Both CSVs and both Markdown reports were byte-identical on rerun. The Phase 1 database and sidecar fingerprints did not change during the comparison.
- Independently grouped `customers` by assignment in DuckDB. Recalculated the exported rates, signed percentage-point estimates, and intervals, solving the Wilson score quadratic independently with high-precision arithmetic. Verified ID uniqueness, interval ordering, population, both denominators, and the repeated control count and events.
- Independently summed spend in cents by assignment and divided by all assigned customers. Reconciled the secondary visit rates, spend totals, means, and zero counts. The readout names both campaigns.
- Ran `python -m unittest discover -s tests -v`. All eight tests passed, including common control, sign and scale, zero-event interval bounds, and missing or empty arm rejection. A copy of the real snapshot with the women’s arm removed failed before writing any exports.
