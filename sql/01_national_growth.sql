-- National items by class and yearly growth. Years run November to October.
WITH yearly AS (
    SELECT year_to_oct, class, CAST(SUM(items) AS BIGINT) AS items
    FROM national_monthly
    WHERE year_to_oct BETWEEN 2015 AND 2026   -- 2014 has no November 2013
    GROUP BY 1, 2
)
SELECT class, year_to_oct, items,
       ROUND(100.0 * (items - LAG(items) OVER by_class) / LAG(items) OVER by_class, 1) AS growth_pct
FROM yearly
WINDOW by_class AS (PARTITION BY class ORDER BY year_to_oct)
ORDER BY class, year_to_oct;
