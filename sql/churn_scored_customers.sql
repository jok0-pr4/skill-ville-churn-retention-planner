-- Churn-scored customer export for the Churn Retention Planner.
--
-- Pairs with the BigQuery ML churn model from Code Vipassana Season 17
-- (Skill-Ville) Project 1. Replace the placeholders with your own values:
--   PROJECT_ID   your Google Cloud project
--   auraretail_ds  dataset holding the churn model + customer tables
--   churn_model  the trained BOOSTED_TREE_CLASSIFIER model
--
-- Run in BigQuery Studio, then export the result to CSV and feed it to:
--   python3 scripts/retention_planner.py --input churn_scored.csv

SELECT
  c.customer_id,
  -- Probability of the positive (churn) class from the BQML model.
  (SELECT prob
   FROM UNNEST(p.predicted_churn_probs)
   WHERE label = 1) AS churn_probability,
  -- Average monthly revenue: lifetime revenue spread over tenure.
  SAFE_DIVIDE(c.lifetime_revenue, GREATEST(c.tenure_months, 1))
    AS monthly_revenue,
  c.tenure_months,
  COALESCE(t.support_tickets_90d, 0) AS support_tickets_90d
FROM ML.PREDICT(
       MODEL `PROJECT_ID.auraretail_ds.churn_model`,
       TABLE `PROJECT_ID.auraretail_ds.v_customer_churn_features`
     ) AS p
JOIN `PROJECT_ID.auraretail_ds.customers` AS c
  ON c.customer_id = p.customer_id
LEFT JOIN (
  SELECT customer_id, COUNT(*) AS support_tickets_90d
  FROM `PROJECT_ID.auraretail_ds.support_tickets`
  WHERE created_at >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL 90 DAY)
  GROUP BY customer_id
) AS t
  ON t.customer_id = c.customer_id
ORDER BY churn_probability DESC;
