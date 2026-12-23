-- Counts of violations. The informational checks record cross-field observations
-- because the challenge does not provide channel or event reconciliation rules.
CREATE TABLE data_quality_results AS
WITH outcome_checks AS (
    SELECT
        count(*) FILTER (WHERE visit NOT IN (0, 1) OR visit IS NULL) AS invalid_visit,
        count(*) FILTER (WHERE conversion NOT IN (0, 1) OR conversion IS NULL)
            AS invalid_conversion,
        count(*) FILTER (
            WHERE NOT isfinite(post_campaign_spend)
                OR post_campaign_spend < 0 OR post_campaign_spend IS NULL
        ) AS invalid_spend,
        count(*) FILTER (WHERE conversion = 1 AND visit = 0) AS conversion_without_visit,
        count(*) FILTER (WHERE post_campaign_spend > 0 AND conversion = 0)
            AS spend_without_conversion,
        count(*) FILTER (WHERE conversion = 1 AND post_campaign_spend = 0)
            AS conversion_without_spend
    FROM customers
),
split_checks AS (
    SELECT
        count(*) FILTER (WHERE c.customer_key IS NULL OR s.customer_key IS NULL)
            AS missing_or_orphan_split,
        count(*) FILTER (WHERE c.arm <> s.arm) AS split_arm_mismatch
    FROM customers c FULL OUTER JOIN customer_splits s USING (customer_key)
),
arm_split_checks AS (
    SELECT count(*) AS incorrect_arm_split_counts
    FROM (
        SELECT arm, count(*) AS n, count(*) FILTER (WHERE split = 'development') AS development
        FROM customer_splits
        GROUP BY arm
        HAVING development <> (4 * n) // 5
    )
)
SELECT check_name, observed_count, severity,
    CASE WHEN severity = 'info' THEN 'observed'
         WHEN observed_count = 0 THEN 'pass'
         ELSE 'fail' END AS status
FROM outcome_checks, split_checks, arm_split_checks,
LATERAL (VALUES
    ('invalid_visit', invalid_visit, 'error'),
    ('invalid_conversion', invalid_conversion, 'error'),
    ('invalid_post_campaign_spend', invalid_spend, 'error'),
    ('conversion_without_visit', conversion_without_visit, 'info'),
    ('positive_spend_without_conversion', spend_without_conversion, 'info'),
    ('conversion_without_positive_spend', conversion_without_spend, 'info'),
    ('missing_or_orphan_split', missing_or_orphan_split, 'error'),
    ('split_arm_mismatch', split_arm_mismatch, 'error'),
    ('incorrect_arm_split_counts', incorrect_arm_split_counts, 'error')
) AS checks(check_name, observed_count, severity);
