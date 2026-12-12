#!/usr/bin/env python3
"""Churn Retention Planner — turn churn scores into a ranked retention action list.

Extension for Code Vipassana Season 17 (Skill-Ville), Project 1
(AuraRetail Churn & Revenue Modeling with BigQuery ML). Project 1 ends with a
churn model and predictions; this tool takes the next step a data scientist
actually gets asked for: *who do we contact first, with what offer, and what
is it expected to be worth?*

Zero-dependency (Python 3.9+ standard library only). Works on a CSV export of
a churn-scored customer table, e.g. the output of
``sql/churn_scored_customers.sql`` run against a BigQuery ML churn model.

Usage:
    # Try it end-to-end on synthetic data (no GCP needed):
    python3 scripts/retention_planner.py --demo

    # Real data:
    python3 scripts/retention_planner.py --input churn_scored.csv --out-dir out

    # Verify the segmentation/math logic:
    python3 scripts/retention_planner.py --self-test

Input CSV columns:
    customer_id         (required) any stable id
    churn_probability   (required) float in [0, 1] from the churn model
    monthly_revenue     (required) average monthly revenue per customer
    tenure_months       (optional) used only for reporting context
    support_tickets_90d (optional) recent support load, reporting context

Outputs (in --out-dir):
    retention_actions.csv   ranked action list, best expected value first
    retention_summary.md    human-readable summary for stakeholders
"""

from __future__ import annotations

import argparse
import csv
import math
import os
import random
import sys
from dataclasses import dataclass

# ---------------------------------------------------------------------------
# Planning assumptions. These are deliberately explicit and tunable: a real
# retention team would replace them with measured save rates from past
# campaigns. Expected saved revenue uses a 6-month horizon.
# ---------------------------------------------------------------------------
HORIZON_MONTHS = 6
RISK_HIGH = 0.70
RISK_MEDIUM = 0.40
VALUE_HIGH = 200.0    # monthly revenue at/above this = high value
VALUE_MEDIUM = 75.0   # monthly revenue at/above this = medium value

# play -> (save_rate, offer_cost as fraction of one month of revenue)
PLAYS = {
    "vip_save_call":        (0.35, 0.60),  # personal call + 20% off for 3 months
    "winback_offer":        (0.22, 0.45),  # automated email + 15% code, 3 months
    "proactive_checkin":    (0.18, 0.10),  # CSM check-in + loyalty perk
    "nurture_campaign":     (0.10, 0.03),  # lifecycle email series
    "monitor":              (0.00, 0.00),  # no action this cycle
}


@dataclass
class Customer:
    customer_id: str
    churn_probability: float
    monthly_revenue: float
    tenure_months: float = 0.0
    support_tickets_90d: float = 0.0


@dataclass
class Action:
    customer: Customer
    risk_tier: str
    value_tier: str
    play: str
    revenue_at_risk: float        # churn_probability * monthly_revenue * horizon
    expected_saved: float         # revenue_at_risk * save_rate
    offer_cost: float
    net_expected_value: float     # expected_saved - offer_cost


def risk_tier(p: float) -> str:
    if p >= RISK_HIGH:
        return "high"
    if p >= RISK_MEDIUM:
        return "medium"
    return "low"


def value_tier(monthly_revenue: float) -> str:
    if monthly_revenue >= VALUE_HIGH:
        return "high"
    if monthly_revenue >= VALUE_MEDIUM:
        return "medium"
    return "low"


def choose_play(risk: str, value: str) -> str:
    if risk == "high" and value == "high":
        return "vip_save_call"
    if risk == "high":
        return "winback_offer"
    if risk == "medium" and value == "high":
        return "proactive_checkin"
    if risk == "medium":
        return "nurture_campaign"
    return "monitor"


def plan(customers: list[Customer]) -> list[Action]:
    actions = []
    for c in customers:
        risk, value = risk_tier(c.churn_probability), value_tier(c.monthly_revenue)
        play = choose_play(risk, value)
        save_rate, cost_frac = PLAYS[play]
        at_risk = c.churn_probability * c.monthly_revenue * HORIZON_MONTHS
        expected_saved = at_risk * save_rate
        offer_cost = cost_frac * c.monthly_revenue
        net = expected_saved - offer_cost
        # Never spend money on an action whose expected value is negative:
        # downgrade it to monitoring instead of recommending a losing offer.
        if play != "monitor" and net <= 0:
            play, expected_saved, offer_cost, net = "monitor", 0.0, 0.0, 0.0
        actions.append(Action(c, risk, value, play, at_risk,
                              expected_saved, offer_cost, net))
    # Rank by net expected value, then by raw revenue at risk as tie-breaker.
    actions.sort(key=lambda a: (a.net_expected_value, a.revenue_at_risk),
                 reverse=True)
    return actions


def load_customers(path: str) -> list[Customer]:
    required = {"customer_id", "churn_probability", "monthly_revenue"}
    with open(path, newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        missing = required - set(reader.fieldnames or [])
        if missing:
            raise SystemExit(f"input CSV is missing required columns: {sorted(missing)}")
        customers = []
        for i, row in enumerate(reader, start=2):
            try:
                p = float(row["churn_probability"])
                rev = float(row["monthly_revenue"])
            except (TypeError, ValueError):
                raise SystemExit(f"row {i}: churn_probability/monthly_revenue must be numbers")
            if not 0.0 <= p <= 1.0:
                raise SystemExit(f"row {i}: churn_probability {p} is outside [0, 1]")
            if rev < 0:
                raise SystemExit(f"row {i}: monthly_revenue must be >= 0")
            customers.append(Customer(
                customer_id=str(row["customer_id"]).strip(),
                churn_probability=p,
                monthly_revenue=rev,
                tenure_months=float(row.get("tenure_months") or 0),
                support_tickets_90d=float(row.get("support_tickets_90d") or 0),
            ))
    if not customers:
        raise SystemExit("input CSV has no data rows")
    return customers


def write_outputs(actions: list[Action], out_dir: str) -> tuple[str, str]:
    os.makedirs(out_dir, exist_ok=True)
    actions_path = os.path.join(out_dir, "retention_actions.csv")
    with open(actions_path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["rank", "customer_id", "churn_probability", "monthly_revenue",
                    "risk_tier", "value_tier", "play", "revenue_at_risk_6m",
                    "expected_saved", "offer_cost", "net_expected_value"])
        for rank, a in enumerate(actions, start=1):
            w.writerow([rank, a.customer.customer_id,
                        f"{a.customer.churn_probability:.3f}",
                        f"{a.customer.monthly_revenue:.2f}",
                        a.risk_tier, a.value_tier, a.play,
                        f"{a.revenue_at_risk:.2f}", f"{a.expected_saved:.2f}",
                        f"{a.offer_cost:.2f}", f"{a.net_expected_value:.2f}"])

    total_at_risk = sum(a.revenue_at_risk for a in actions)
    total_saved = sum(a.expected_saved for a in actions)
    total_cost = sum(a.offer_cost for a in actions)
    by_play: dict[str, list[Action]] = {}
    for a in actions:
        by_play.setdefault(a.play, []).append(a)

    lines = [
        "# Retention action plan",
        "",
        f"Customers scored: **{len(actions)}**  ",
        f"Revenue at risk (next {HORIZON_MONTHS} months): **{total_at_risk:,.2f}**  ",
        f"Expected saved by the plan: **{total_saved:,.2f}** "
        f"for an offer cost of **{total_cost:,.2f}** "
        f"(net expected value **{total_saved - total_cost:,.2f}**).",
        "",
        "| Play | Customers | Expected saved | Offer cost | Net |",
        "|---|---:|---:|---:|---:|",
    ]
    for play in PLAYS:
        group = by_play.get(play, [])
        if not group:
            continue
        lines.append(
            f"| {play} | {len(group)} | {sum(a.expected_saved for a in group):,.2f} "
            f"| {sum(a.offer_cost for a in group):,.2f} "
            f"| {sum(a.net_expected_value for a in group):,.2f} |")
    lines += ["", "## Top 10 actions", "",
              "| Rank | Customer | Churn prob. | Monthly revenue | Play | Net expected value |",
              "|---:|---|---:|---:|---|---:|"]
    for rank, a in enumerate(actions[:10], start=1):
        lines.append(
            f"| {rank} | {a.customer.customer_id} | {a.customer.churn_probability:.2f} "
            f"| {a.customer.monthly_revenue:,.2f} | {a.play} | {a.net_expected_value:,.2f} |")
    lines += ["",
              "_Save rates and offer costs are planning assumptions defined at the "
              "top of `scripts/retention_planner.py`; replace them with measured "
              "campaign results before committing budget._", ""]
    summary_path = os.path.join(out_dir, "retention_summary.md")
    with open(summary_path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines))
    return actions_path, summary_path


def demo_customers(n: int = 200, seed: int = 42) -> list[Customer]:
    """Synthetic churn-scored customers so the tool runs without GCP."""
    rng = random.Random(seed)
    customers = []
    for i in range(1, n + 1):
        tenure = rng.randint(1, 60)
        tickets = rng.choice([0, 0, 1, 1, 2, 3, 5])
        # Higher tickets + shorter tenure -> higher churn probability.
        logit = -1.6 + 0.45 * tickets - 0.03 * tenure + rng.gauss(0, 0.7)
        p = 1.0 / (1.0 + math.exp(-logit))
        revenue = round(rng.lognormvariate(4.3, 0.8), 2)  # median ~74/month
        customers.append(Customer(f"CUST-{i:04d}", round(p, 3), revenue,
                                  float(tenure), float(tickets)))
    return customers


def self_test() -> None:
    fixture = [
        Customer("vip-risk", 0.90, 500.0),     # high risk, high value
        Customer("small-risk", 0.85, 40.0),    # high risk, low value
        Customer("vip-watch", 0.50, 300.0),    # medium risk, high value
        Customer("mid", 0.50, 100.0),          # medium risk, medium value
        Customer("safe", 0.05, 500.0),         # low risk
        Customer("tiny", 0.41, 1.0),           # medium risk, negligible value
    ]
    actions = plan(fixture)
    by_id = {a.customer.customer_id: a for a in actions}
    assert by_id["vip-risk"].play == "vip_save_call"
    assert by_id["small-risk"].play == "winback_offer"
    assert by_id["vip-watch"].play == "proactive_checkin"
    assert by_id["mid"].play == "nurture_campaign"
    assert by_id["safe"].play == "monitor"
    # vip-risk: at_risk = 0.9*500*6 = 2700; saved = 2700*0.35 = 945;
    # cost = 0.6*500 = 300; net = 645.
    assert abs(by_id["vip-risk"].net_expected_value - 645.0) < 1e-9
    # Ranking: highest net expected value first.
    assert actions[0].customer.customer_id == "vip-risk"
    nets = [a.net_expected_value for a in actions]
    assert nets == sorted(nets, reverse=True)
    print("self-test: all checks passed")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--input", help="churn-scored customers CSV")
    ap.add_argument("--out-dir", default="out")
    ap.add_argument("--demo", action="store_true",
                    help="run on synthetic data instead of --input")
    ap.add_argument("--self-test", action="store_true",
                    help="run logic checks and exit")
    args = ap.parse_args(argv)

    if args.self_test:
        self_test()
        return 0
    if args.demo:
        customers = demo_customers()
        demo_csv = os.path.join(args.out_dir, "demo_churn_scored_customers.csv")
        os.makedirs(args.out_dir, exist_ok=True)
        with open(demo_csv, "w", newline="", encoding="utf-8") as fh:
            w = csv.writer(fh)
            w.writerow(["customer_id", "churn_probability", "monthly_revenue",
                        "tenure_months", "support_tickets_90d"])
            for c in customers:
                w.writerow([c.customer_id, c.churn_probability, c.monthly_revenue,
                            int(c.tenure_months), int(c.support_tickets_90d)])
        print(f"demo input written to {demo_csv}")
    elif args.input:
        customers = load_customers(args.input)
    else:
        ap.error("pass --input <csv>, --demo, or --self-test")

    actions = plan(customers)
    actions_path, summary_path = write_outputs(actions, args.out_dir)
    acted = [a for a in actions if a.play != "monitor"]
    print(f"scored {len(actions)} customers; {len(acted)} recommended actions")
    print(f"revenue at risk (6m): {sum(a.revenue_at_risk for a in actions):,.2f}")
    print(f"net expected value of plan: "
          f"{sum(a.net_expected_value for a in actions):,.2f}")
    print(f"wrote {actions_path} and {summary_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
