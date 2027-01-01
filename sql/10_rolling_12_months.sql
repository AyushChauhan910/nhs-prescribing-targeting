-- Rolling 12-month class items by practice, and how many are up on a year before.
WITH cohort AS (SELECT practice FROM practice_year WHERE year_to_oct = 2025),
months AS (SELECT DISTINCT month FROM monthly),
dense AS (                         -- every practice in every month, zeros included
    SELECT c.practice, mo.month, COALESCE(SUM(m.items), 0) AS items
    FROM cohort c
    CROSS JOIN months mo
    LEFT JOIN monthly m
      ON m.practice = c.practice AND m.month = mo.month AND m.class = 'GLP-1 and tirzepatide'
    GROUP BY 1, 2
),
rolling AS (
    SELECT practice, month,
           SUM(items) OVER w AS last_12,
           COUNT(*) OVER w AS months_in
    FROM dense
    WINDOW w AS (PARTITION BY practice ORDER BY month ROWS BETWEEN 11 PRECEDING AND CURRENT ROW)
),
compared AS (
    SELECT *, LAG(last_12, 12) OVER (PARTITION BY practice ORDER BY month) AS year_before,
           LAG(months_in, 12) OVER (PARTITION BY practice ORDER BY month) AS months_before
    FROM rolling
)
SELECT month,
       COUNT(*) AS practices,
       median(last_12) AS median_last_12_months,
       ROUND(100.0 * COUNT(*) FILTER (WHERE last_12 > year_before) / COUNT(*), 1) AS up_on_year_before_pct
FROM compared
WHERE months_in = 12 AND months_before = 12
GROUP BY 1
ORDER BY 1;
