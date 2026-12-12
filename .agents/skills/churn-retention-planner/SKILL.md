---
name: churn-retention-planner
description: >-
  Turn churn predictions into a ranked retention action plan. Use this skill
  after a churn model exists (for example the BigQuery ML BOOSTED_TREE_CLASSIFIER
  from Code Vipassana Season 17 Skill-Ville Project 1, AuraRetail) and the user
  asks who to contact first, which customers to save, what retention offer to
  give, how much revenue is at risk, or wants a prioritized win-back list.
  Segments customers by churn risk x customer value, assigns a retention play
  per segment, and ranks actions by net expected value.
---

# Churn Retention Planner

Project 1 of Skill-Ville ends with a churn model and predictions. Predictions
alone do not retain anyone. This skill closes the loop: it converts a
churn-scored customer table into a **ranked retention action list** with an
explicit play, offer cost, and expected value per customer, so a retention
team can work the list top-down and a stakeholder can see what the plan is
expected to be worth.

## When to use

- A churn model has been trained and scored (BigQuery ML, BigFrames, or any
  model that outputs a churn probability per customer).
- The user asks: who should we contact first, which customers are worth
  saving, what offer should each segment get, how much revenue is at risk,
  or wants a win-back / retention list.

## Workflow

### 1. Get a churn-scored customer table

Required columns: `customer_id`, `churn_probability` (0-1),
`monthly_revenue`. Optional context columns: `tenure_months`,
`support_tickets_90d`.

- **BigQuery path:** run `sql/churn_scored_customers.sql` (replace the
  `PROJECT_ID` / dataset / model placeholders with the user's real values —
  ask, never invent them), export the result to CSV.
- **CSV path:** if the user already has a scored export, verify its header
  contains the required columns before running anything. Never guess column
  names; if a column is missing or named differently, show the user the
  actual header and ask how to map it.
- **No data yet:** run the planner with `--demo` to show the end-to-end flow
  on synthetic data, and say clearly that the numbers are illustrative.

### 2. Run the planner

```bash
python3 scripts/retention_planner.py --input churn_scored.csv --out-dir out
```

The planner segments every customer by risk tier (high >= 0.70, medium
>= 0.40) and value tier (high >= 200/month, medium >= 75/month), assigns a
play per segment, and ranks by net expected value:

| Segment | Play | Idea |
|---|---|---|
| High risk, high value | `vip_save_call` | Personal call + 20% win-back offer |
| High risk, other value | `winback_offer` | Automated email + 15% code |
| Medium risk, high value | `proactive_checkin` | CSM check-in + loyalty perk |
| Medium risk, other value | `nurture_campaign` | Lifecycle email series |
| Low risk | `monitor` | No action this cycle |

Expected saved revenue = churn_probability x monthly_revenue x 6 months x
save_rate. Any action whose net expected value (saved minus offer cost) is
not positive is automatically downgraded to `monitor` — the plan never
recommends spending money to lose money.

### 3. Present the plan

Read `out/retention_summary.md` and report, in this order:

1. Total revenue at risk over the next 6 months.
2. Expected saved revenue, total offer cost, and net expected value.
3. Customer count per play.
4. The top 10 actions from `out/retention_actions.csv`.

Then ask whether the user wants to tune the assumptions (risk/value
thresholds, save rates, offer costs, horizon) — they are constants at the
top of `scripts/retention_planner.py` — or export the action list to their
CRM/campaign tool.

## Rules

- **Assumptions are assumptions.** Save rates and offer costs are planning
  defaults, not measurements. Always tell the user to replace them with
  measured campaign results before committing budget.
- **Never invent data.** Do not fabricate customer rows, probabilities, or
  revenue figures. Demo output must be labeled synthetic.
- **Verify before running.** Check the input header and that probabilities
  are within [0, 1]; the script validates this and fails loudly — relay its
  error instead of working around it silently.
- **Privacy:** outputs carry only `customer_id` and aggregates. Do not add
  names, emails, or other PII to the action list or summary.
- **Secrets:** never write project IDs, credentials, or tokens into tracked
  files; keep them in environment variables or a gitignored `.env`.
