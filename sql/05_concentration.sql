-- What share of class items comes from the top tenth of practices?
WITH by_volume AS (
    SELECT year_to_oct, class_items,
           NTILE(10) OVER (PARTITION BY year_to_oct ORDER BY class_items DESC, practice) AS tenth
    FROM practice_year
),
by_rate AS (
    SELECT year_to_oct, class_items,
           NTILE(10) OVER (PARTITION BY year_to_oct ORDER BY class_items / patients DESC, practice) AS tenth
    FROM practice_year
),
volume AS (
    SELECT year_to_oct,
           100.0 * SUM(class_items) FILTER (WHERE tenth = 1) / SUM(class_items) AS share
    FROM by_volume GROUP BY 1
),
rate AS (
    SELECT year_to_oct,
           100.0 * SUM(class_items) FILTER (WHERE tenth = 1) / SUM(class_items) AS share
    FROM by_rate GROUP BY 1
)
SELECT year_to_oct,
       ROUND(volume.share, 1) AS top_tenth_by_items_pct,
       ROUND(rate.share, 1) AS top_tenth_by_rate_pct
FROM volume JOIN rate USING (year_to_oct)
ORDER BY 1;
