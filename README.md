# Churn Retention Planner — Skill-Ville Challenge Submission

**Code Vipassana Season 17 (Skill-Ville)** · Extension of Project 1:
*AuraRetail Churn & Revenue Modeling with the Gemini Data Science Agent*

Project 1 ends where most churn projects end: a trained BigQuery ML model and
a table of churn probabilities. But a probability is not a plan. The first
question every stakeholder asks next is: **who do we contact first, with what
offer, and what is it expected to be worth?**

This submission answers that question. It adds a new **Agent Skill** —
`churn-retention-planner` — plus a zero-dependency planner that turns churn
scores into a ranked retention action list with an explicit play, offer cost,
and net expected value per customer.

## What it does

1. **Segments** every scored customer by churn risk (high / medium / low) and
   customer value (high / medium / low monthly revenue).
2. **Assigns a retention play** per segment:

   | Segment | Play |
   |---|---|
   | High risk, high value | `vip_save_call` — personal call + 20% win-back offer |
   | High risk, other value | `winback_offer` — automated email + 15% code |
   | Medium risk, high value | `proactive_checkin` — CSM check-in + loyalty perk |
   | Medium risk, other value | `nurture_campaign` — lifecycle email series |
   | Low risk | `monitor` — no action this cycle |

3. **Ranks actions by net expected value**
   (`churn_probability × monthly_revenue × 6 months × save_rate − offer_cost`)
   and automatically downgrades any action with non-positive expected value
   to `monitor` — the plan never recommends spending money to lose money.
4. **Reports** total revenue at risk, expected saved revenue, offer cost, and
   the top 10 actions in a stakeholder-ready Markdown summary.

## Repository structure

```text
.
├── .agents/skills/churn-retention-planner/SKILL.md   # the Agent Skill
├── scripts/retention_planner.py                      # zero-dependency planner
└── sql/churn_scored_customers.sql                    # BQML scoring export query
```

## Quickstart

No Google Cloud project needed to try it — demo mode runs end-to-end on
synthetic data:

```bash
python3 scripts/retention_planner.py --demo
cat out/retention_summary.md
```

Verify the segmentation and math:

```bash
python3 scripts/retention_planner.py --self-test
```

With real predictions, export a churn-scored table (see
`sql/churn_scored_customers.sql` for the BigQuery ML query that produces it
from the Project 1 churn model) and run:

```bash
python3 scripts/retention_planner.py --input churn_scored.csv --out-dir out
```

Input CSV columns: `customer_id`, `churn_probability` (0–1),
`monthly_revenue`, plus optional `tenure_months` and `support_tickets_90d`.
Outputs: `out/retention_actions.csv` (ranked action list) and
`out/retention_summary.md` (summary report).

## Assumptions and limitations

- Save rates and offer costs are **planning assumptions**, defined as
  constants at the top of `scripts/retention_planner.py`. Replace them with
  measured results from past campaigns before committing real budget.
- Risk/value thresholds (0.70 / 0.40 churn probability; 200 / 75 monthly
  revenue) and the 6-month horizon are tunable in the same place.
- The planner is deliberately model-agnostic: anything that emits a churn
  probability per customer can feed it. The bundled SQL targets the Project 1
  BigQuery ML model shape.

## Author

Jok0-Pr4 (J0k-0) — built for the Code Vipassana Season 17 Skill-Ville
Challenge, extending Project 1 with a decision layer on top of its churn
predictions.
