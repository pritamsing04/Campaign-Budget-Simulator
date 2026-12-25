# Two-minute interview demo

**Browser walkthrough on Mac or Windows** — Double-click [index.html](../index.html) in Finder or Explorer. Start with **Data source** to show Kevin Hillstrom’s March 2008 challenge. Close it and use **Experiment**, **Send budget** and **Decision** for the three timed sections below. Select 40%, then return to 20%. Expand the six evidence rows on the Decision page to trace an estimate offline.

**Power BI walkthrough** — Open [the report](../powerbi/Campaign%20Budget%20Simulator.pbix) on Experiment Results. Keep the [20% memo](memos/mens_email_20.md), [policy CSV](../exports/policy_results.csv) and [JSON](memos/mens_email_20.json) in adjacent tabs. On a Mac, use the two Desktop captures below and the [40% reconciliation table](../powerbi/reconciliation.md) for the budget change. Speak the quoted lines and use the pauses for navigation.

## 0:00–0:35 · Did either email cause more purchases?

*Point to control, then both lift values. Scroll the historical table right if necessary.*

> The planned budget covers one in five customers. First, did email work at all? Hillstrom randomly assigned sixty-four thousand customers. Within two weeks, about zero point five seven percent bought without email. The men’s email lifted purchase rates by zero point six eight percentage points. The women’s email lifted them by zero point three one. Both intervals clear zero. Now we need to decide who gets those limited sends.

![Experiment Results with both randomized comparisons and a scrollable final column](images/experiment.png)

## 0:35–1:25 · Which list earns the budget?

*Open Budget Simulator. Select 40%, pause at the four cards, then return to 20%. Point to the left table and then the right.*

> At forty percent, each list gets 3,409 sends. Random adds an estimated 4.69 purchases per thousand versus no send, but every head-to-head interval crosses zero. Watch both tables when I return to our planned twenty percent. Each ranking now selects 1,704 of the same 8,524 people. Uplift ranks by predicted change in purchase probability. Recency picks recent buyers. Both estimate about one point six extra purchases per thousand eligible, with intervals spanning zero. Random looks highest, but only two control purchases contribute. Its bounds are diagnostic. Uplift minus recency is zero, with room for either to win.

![Budget Simulator showing equal send counts and both sets of comparisons](images/budget-20.png)

## 1:25–2:00 · Can we defend the recommendation?

*Open the memo, then find `pol:mens_email:20:uplift:no_send` in the CSV and JSON. Highlight `estimate`, `ci_lower`, `ci_upper` and `inference_status`.*

> The offline memo says to withhold rollout. Here’s one claim I can trace. This ID links the uplift row to the aggregate export. The estimate is plus one point six four two per thousand. The lower bound is negative and the upper bound is positive. No policy clears the evidence rule at this budget. I’d run a larger randomized test before spending on a rollout.

**Reset** the slicer to 20% and reopen Experiment Results for the next run. The [decision rule](memo.md#decision-rule) uses unrounded, pointwise bounds. The [verification record](verification.md#desktop) lists the live checks and remaining display checks.
