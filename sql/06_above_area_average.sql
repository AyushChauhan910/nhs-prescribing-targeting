-- Practices above their own area's average rate, latest year before the test.
WITH rates AS (
    SELECT practice, area_name, 1000.0 * class_items / patients AS rate
    FROM practice_year
    WHERE year_to_oct = 2025
),
above AS (
    SELECT area_name, practice
    FROM rates AS mine
    WHERE rate > (SELECT AVG(rate) FROM rates AS peers WHERE peers.area_name = mine.area_name)
)
SELECT area_name,
       COUNT(*) AS practices,
       COUNT(above.practice) AS above_average,
       ROUND(100.0 * COUNT(above.practice) / COUNT(*), 1) AS above_pct
FROM rates
LEFT JOIN above USING (area_name, practice)
GROUP BY 1
ORDER BY above_pct DESC, area_name;
