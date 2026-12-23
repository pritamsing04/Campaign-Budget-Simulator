-- Historical experiment only. All three assignment arms are included.
-- The pinned release expresses spend to the cent. Sum in fixed-point dollars.
CREATE TEMP VIEW experiment_arm_summary AS
SELECT
    arm,
    count(*) AS n_assigned,
    count(*) FILTER (WHERE conversion = 1) AS conversions,
    count(*) FILTER (WHERE visit = 1) AS visits,
    conversions::DOUBLE / n_assigned AS conversion_rate,
    visits::DOUBLE / n_assigned AS visit_rate,
    count(*) FILTER (WHERE post_campaign_spend = 0) AS zero_spend_count,
    zero_spend_count::DOUBLE / n_assigned AS zero_spend_rate,
    sum(post_campaign_spend::DECIMAL(18, 2)) AS total_spend,
    total_spend / n_assigned AS mean_spend,
    median(post_campaign_spend) AS median_spend,
    quantile_cont(post_campaign_spend, 0.95) AS p95_spend,
    quantile_cont(post_campaign_spend, 0.99) AS p99_spend,
    median(post_campaign_spend) FILTER (WHERE post_campaign_spend > 0)
        AS median_positive_spend,
    max(post_campaign_spend) AS max_spend
FROM customers
GROUP BY arm;

-- Purchase status is measured after assignment. This only decomposes spend.
CREATE TEMP VIEW experiment_spend_by_purchase AS
WITH grouped AS (
    SELECT
        arm, conversion,
        count(*) AS customer_count,
        count(*) FILTER (WHERE post_campaign_spend = 0) AS zero_spend_count,
        sum(post_campaign_spend::DECIMAL(18, 2)) AS total_spend,
        total_spend / customer_count AS mean_spend,
        median(post_campaign_spend) AS median_spend
    FROM customers
    GROUP BY arm, conversion
)
SELECT
    grouped.*,
    grouped.customer_count::DOUBLE / summary.n_assigned AS customer_share,
    grouped.total_spend / nullif(summary.total_spend, 0) AS share_of_arm_spend
FROM grouped JOIN experiment_arm_summary summary USING (arm);

CREATE TEMP VIEW experiment_baseline_numeric AS
SELECT
    arm, feature,
    count(*) - count(value) AS missing,
    avg(value) AS mean,
    stddev_samp(value) AS sample_sd,
    quantile_cont(value, 0.25) AS p25,
    median(value) AS median,
    quantile_cont(value, 0.75) AS p75
FROM customers
UNPIVOT INCLUDE NULLS (value FOR feature IN (recency, history))
GROUP BY arm, feature;

CREATE TEMP VIEW experiment_baseline_categories AS
WITH categorical_input AS (
    SELECT arm, history_segment, mens::VARCHAR AS mens, womens::VARCHAR AS womens,
        zip_code, newbie::VARCHAR AS newbie, channel
    FROM customers
)
SELECT
    arm, feature, level, count(*) AS customer_count,
    customer_count::DOUBLE / sum(customer_count) OVER (PARTITION BY arm, feature)
        AS customer_share
FROM categorical_input
UNPIVOT INCLUDE NULLS (level FOR feature IN (history_segment, mens, womens, zip_code, newbie, channel))
GROUP BY arm, feature, level;
