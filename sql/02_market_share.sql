-- Share of diabetes items by class, then share of our class by medicine.
WITH yearly AS (
    SELECT year_to_oct, class, substance, CAST(SUM(items) AS BIGINT) AS items
    FROM national_monthly
    WHERE year_to_oct BETWEEN 2015 AND 2026
    GROUP BY 1, 2, 3
),
by_class AS (
    SELECT 'class' AS level, year_to_oct, class AS name, CAST(SUM(items) AS BIGINT) AS items
    FROM yearly GROUP BY 2, 3
),
in_our_class AS (
    SELECT 'medicine in class' AS level, year_to_oct, substance AS name, CAST(SUM(items) AS BIGINT) AS items
    FROM yearly WHERE class = 'GLP-1 and tirzepatide' GROUP BY 2, 3
),
both_levels AS (SELECT * FROM by_class UNION ALL SELECT * FROM in_our_class)
SELECT level, year_to_oct, name, items,
       ROUND(100.0 * items / SUM(items) OVER (PARTITION BY level, year_to_oct), 1) AS share_pct
FROM both_levels
ORDER BY level, year_to_oct, share_pct DESC, items DESC, name;
