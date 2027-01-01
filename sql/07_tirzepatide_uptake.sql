-- How quickly did practices first prescribe tirzepatide?
WITH cohort AS (SELECT practice FROM practice_year WHERE year_to_oct = 2025),
first_use AS (
    SELECT practice, MIN(month) AS first_month
    FROM monthly
    WHERE substance = 'Tirzepatide' AND items > 0
    GROUP BY 1
),
months AS (SELECT DISTINCT month FROM monthly WHERE month >= 202302)
SELECT m.month,
       COUNT(f.practice) AS practices_started,
       ROUND(100.0 * COUNT(f.practice) / (SELECT COUNT(*) FROM cohort), 1) AS started_pct
FROM months m
LEFT JOIN (SELECT * FROM first_use SEMI JOIN cohort USING (practice)) f ON f.first_month <= m.month
GROUP BY 1
ORDER BY 1;
