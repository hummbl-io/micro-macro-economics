# Quant · Can more funding change the outcome?

Use the [six-step framework](../../docs/methodology.md) to choose a subject, actors,
system and price. Quant tests a specific decision for one repeatable product or
service over 13 weeks. It compares cash, demand, delivery capacity and the
intended beneficiary. Measured use has its own separate report.

## Try it offline

Run from the repository root with Python 3.11 or newer. No packages, servers,
accounts, keys or external requests are needed. Choose new output paths.

~~~sh
python -B -m extensions.quant --html demo.html --json demo.json
python -B -m unittest discover -s tests -v
~~~

Open the HTML file and select a scenario. Expand its weekly ledger to see when
cash, review time or another constraint binds. With no output flags the CLI
prints JSON to stdout. Keep private stdout out of logs.

The [fictional example](example.json) compares weekly research briefs. The
capped service delivers seven briefs at $8 in metered fees each. In week one,
$64 buys all eight feasible slots. The $120 ceiling produces the same eight
because review takes 35 minutes per brief and only 280 minutes are available.
The stress case first dips below its reserve in week four. These numbers are
a reproducible illustration with invented prices, capacity and economic series.

## Build a private comparison

Copy [plan-template.json](plan-template.json) **outside version control**.
Replace every null. Keep `kind` set to `planning`. Retain a private record
of the evidence for prices, workload, collection timing and costs. Duplicate
the scenario object to test one change at a time and also a combined stress.
Use a new filename per run. Examples assume a private directory next to the checkout.

~~~sh
python -B -m extensions.quant ../private/plan.json --html ../private/plan.html
python -B -m extensions.quant ../private/ledger-plan.json --cash ../private/cash.json --html ../private/ledger-plan.html
python -B -m extensions.quant --benefits ../private/benefits.json --html ../private/review.html
~~~

Planning and observation output files are refused inside Git worktrees.
Protect the directory separately. The CLI does not encrypt files or check who
supplied them. Input text and paths must be local and trusted.

| Inputs | Meaning |
| --- | --- |
| `cutoff`, `offer`, `beneficiary` | UTC day in YYYY-MM-DD, the item delivered and who is expected to benefit. Week 1 starts the next day. |
| `opening_cash_cents`, `reserve_cents` | Assumed available opening cash and the minimum balance to preserve. Only opening cash may be negative. For a ledger export omit the opening key entirely. |
| `weekly_fixed_cents`, `weekly_owner_pay_cents` | Recurring cash overhead and owner payments. Exclude items already counted elsewhere. |
| `weekly_demand`, `weekly_authorized_units` | Demand at the anchor and a separate maximum approved weekly volume. Enter zero if there is no authorized work. |
| `weekly_review_minutes`, `review_minutes`, `machine_units` | Weekly reviewer capacity, positive review time per unit and maximum weekly deliveries under equipment and quota limits. |
| `direct_unit_cents`, `metered_unit_cents`, `weekly_metered_cap_cents` | Base direct cost, additional metered cost per unit and weekly limit on that metered cost. Zero metered cost removes only this limit. |
| `price_cents`, `collection_weeks`, `setup_cents` | Sales price, whole weeks to collect after delivery and required week-one setup payment. |
| `commitments` | Existing receipts and payments, aggregated by week 1–13 using `week`, `receipts_cents` and `payments_cents`. Exclude new sales and recurring costs. Use an empty array only after checking for obligations. |
| `name`, `assumption`, `demand_bps`, `cost_bps` | Unique scenario name, rationale and multipliers in basis points. 10,000 means unchanged, 7,000 means 70% of the indexed level. Price response must be supplied as a demand assumption. |

All monetary inputs are whole USD cents. Count, minute, lag, multiplier and
anchor inputs are whole numbers. Explicit zero is distinct from missing.

## Translate the economic conditions

Use two positive, comparable index series, `demand` and `inputs`. Each row
needs `series`, `period`, `available_on`, `value`, `unit` equal to `index`,
and a traceable `source`. Record the date a release was usable. Add revisions
as separate rows. Use one value per publication day and period per series.
The [St. Louis Fed guide to real-time periods](https://fred.stlouisfed.org/docs/api/fred/realtime_period.html)
explains why the date of knowledge matters. Quant works on local JSON.

Choose a demand proxy for the customer segment and an input index for the
cost actually paid. Set `demand_anchor` and `inputs_anchor` to their levels
when the base quantity and cost were measured. A local order index or a vendor
quote index may be more relevant than broad national indicators. Check units,
geography, time coverage, seasonal adjustment and staleness. If using a flat
index to isolate a route comparison, label the source as an assumption.

- Weekly demand = floor(base demand × latest demand index ÷ demand anchor × demand multiplier).
- Direct unit cost = ceil(base cost × latest input index ÷ input anchor × cost multiplier).
- These are assumed proportional responses held constant for 13 weeks.
  Stress the sensitivity using the multipliers. The model does not estimate causality.
- Each series gets a separate historical check. A rolling three-observation
  average competes against repeating the last value. Both are scored against
  the first release of the next new period using mean absolute error. Later
  revisions can inform future forecasts only. Same-day batches score the
  earliest advancing period. Fewer than four distinct release days cannot
  produce a score. Neither forecast drives the cash model.

## Read the money and capacity results

1. Receive existing receipts and earlier invoices due this week. Pay overhead,
   owner pay, commitments and any setup. Obligations can cause a deficit.
2. Deliver up to the smallest of demand, authorized volume, machine capacity,
   review capacity, affordable metered units and cash above reserve divided by
   total variable cost. Zero variable cost removes the cash constraint on delivery.
3. Pay direct inputs and metered charges, then collect any same-week invoices.
   Report the lowest balance including opening cash. Track later invoices separately.
   Unfilled demand expires weekly. A negative balance indicates unfunded obligations.
4. Compare ending cash, the lowest point, the first breach (0 means opening),
   uncollected invoices and review minutes. The observed reserve gap is a
   shortfall on that path. Rerun with changed opening cash to test funding needs
   because the set of affordable deliveries and subsequent receipts may change.

Unit contribution subtracts direct and metered costs from price. Recurring
break-even rounds weekly overhead and owner pay divided by positive contribution
up to whole units. It excludes setup, existing commitments and payment timing.
A required volume can be infeasible. The model fills available demand even at
a loss. Inspect contribution before considering expansion. The saturation cap
is the metered cost of feasible units with that week's other conditions fixed.
It applies to that week alone. No purchases or scheduling take place.

## Optional inputs

**Cash.** Use a full UTC-day ledger cash movement export in USD cents.
The closing balance becomes the next day's opening. The reader requires
`period_end_utc` at 23:59:59.999999 UTC on the cutoff, `cash_history_observed`
and `reconciled` true, `imbalanced_cash_journal_count` and
`reconciliation_difference_cents` zero, and `unclassified_count`.
It checks `cash_at_beginning_cents` + `net_change_in_cash_cents` =
`cash_at_end_cents` and verifies change against `cash_inflows_cents` minus
`cash_outflows_cents`. Independently check prior history, account coverage,
unclassified entries and bank statements before relying on the opening balance.

**Outcomes.** Run `--benefits` alone with a version 1 summary. It needs
`completed_effects`, `used_effects`, `measured_effects`, `known_cost_effects`,
the complementary `unknown_use_effects`, `unknown_time_effects` and
`unknown_cost_effects`, a distinct `beneficiaries` alias list, `net_minutes_saved`
and `known_cost_usd_micros`. Only measured subtotals count. Use null when no
observations support a subtotal. The report drops aliases, keeps negative
time savings and assigns no dollar value or revenue to a citation.

This is a planning and measurement tool for one offer. A full business forecast
also needs complete books, tax and working capital assumptions, multiple
offers sharing capacity and verification against actual outcomes.
