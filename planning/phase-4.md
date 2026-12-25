# Phase 4 · Power BI handoff

## Inputs and decisions

- The implementation root is the repository root, following the existing CLI
  path configuration. Planning decisions live in `planning/`.
- Inputs are the Phase 2 and 3 aggregate exports and the existing export
  contract. The historical page compares both email arms to the same
  no-email control over two weeks. The policy page remains scoped to the
  predeclared men’s-email holdout and uses the featured 20% setting.
- The four imports contain 2 experiment facts, 30 policy facts, 5 budget
  values and 2 campaign values. Fact files are exact copies of the checked
  canonical inputs. The integer budget key sorts its label, and the campaign
  dimension is shared. All three relationships are active, one-to-many and
  single-direction from dimension to fact.
- Native tables display signed estimates and numeric pointwise bounds without
  totals. DAX requires one fact row for each comparison and one effective
  budget for the simulator. The counts come from one validated anchor fact.
  Sparse bounds are visible as diagnostics. Unavailable bounds are nullable.
- The Desktop report embeds the four typed aggregate CSV snapshots so the
  copy can open without Windows-specific paths. The build instructions also
  describe importing refreshed exports into a report.

## Verification

- `python -m campaign_budget powerbi` and the explicit `--export-dir exports`
  variant validated schemas, fact grains, dimensions, relationship matches and
  the supported budget grid. Each budget has three rows per comparison visual
  with a common audience and send count. Both facts match the canonical
  exports byte for byte.
- `python -m unittest discover -s tests -v` passed all 19 tests, including
  duplicate-fact rejection, fractional-budget rejection and unavailable
  bounds in an isolated fixture. `git diff --check` passed.
- The [reconciliation](../powerbi/reconciliation.md) records the original
  numeric text for both historical comparisons and each row at 20% and 40%.
  The requested 20% realizes 19.99%, or 1,704 sends among 8,524 eligible
  customers. At 40% the expected count is 3,409 among the same 8,524, or
  39.99% realized.

## Windows Power BI Desktop

- Assembled, refreshed, saved, and reopened [the two-page PBIX](../powerbi/Campaign%20Budget%20Simulator.pbix)
  in the Windows VM. The saved file opened on Budget Simulator at 20%.
  Both pages rendered. The two campaign rows showed the expected counts,
  rates, lifts and lower bounds. The historical table in the captured view
  requires horizontal scrolling to see the full upper-bound values.
- Reconciled all six 20% comparison rows, both interval columns, inference
  statuses and all four cards at displayed precision. The random-versus-no-send
  row was labeled sparse. The saved report definition confirms the slicer
  filters both comparison tables and the cards and defaults to 20%.
- Captured [Experiment Results](../powerbi/screenshots/experiment-results.png)
  and [Budget Simulator](../powerbi/screenshots/budget-simulator.png).
- Desktop checks still pending are selecting 40% and reconciling both tables
  and the cards, inspecting the full historical upper-bound values, checking
  cleared and multiple effective budgets, and rendering the unavailable-bounds
  fixture. The UTM window stopped responding to automation during interaction
  testing. The procedure and expected results are in the build instructions
  and reconciliation. The saved snapshot and screenshots were already in the
  project. A temporary Mouse Keys toggle in the Windows guest could not be
  checked or restored after the window became unavailable.
