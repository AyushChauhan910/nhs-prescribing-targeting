-- Which medicines in our class did practices start, keep or stop, 2023-24 to 2024-25?
WITH cohort AS (
    SELECT practice FROM practice_year WHERE year_to_oct IN (2024, 2025)
    GROUP BY 1 HAVING COUNT(*) = 2
),
used AS (
    SELECT DISTINCT m.year_to_oct, m.practice, m.substance
    FROM monthly m
    SEMI JOIN cohort USING (practice)
    WHERE m.class = 'GLP-1 and tirzepatide' AND m.items > 0
),
earlier AS (SELECT * FROM used WHERE year_to_oct = 2024),
later AS (SELECT * FROM used WHERE year_to_oct = 2025)
SELECT substance,
       COUNT(*) FILTER (WHERE earlier.year_to_oct IS NULL) AS started,
       COUNT(*) FILTER (WHERE earlier.year_to_oct IS NOT NULL AND later.year_to_oct IS NOT NULL) AS continued,
       COUNT(*) FILTER (WHERE later.year_to_oct IS NULL) AS stopped
FROM earlier
FULL JOIN later USING (practice, substance)
GROUP BY 1
ORDER BY started + continued DESC;
