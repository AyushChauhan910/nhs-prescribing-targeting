-- Areas ranked by class items per 1,000 patients, and how the rank moved.
WITH area_year AS (
    SELECT year_to_oct, area_name, 1000.0 * SUM(class_items) / SUM(patients) AS rate
    FROM practice_year
    GROUP BY 1, 2
),
ranked AS (
    SELECT *, RANK() OVER (PARTITION BY year_to_oct ORDER BY rate DESC) AS place
    FROM area_year
)
SELECT area_name,
       ROUND(MAX(rate) FILTER (WHERE year_to_oct = 2021), 1) AS rate_2021,
       MAX(place) FILTER (WHERE year_to_oct = 2021) AS rank_2021,
       ROUND(MAX(rate) FILTER (WHERE year_to_oct = 2025), 1) AS rate_2025,
       MAX(place) FILTER (WHERE year_to_oct = 2025) AS rank_2025,
       MAX(place) FILTER (WHERE year_to_oct = 2021)
         - MAX(place) FILTER (WHERE year_to_oct = 2025) AS places_climbed
FROM ranked
GROUP BY 1
ORDER BY rank_2025;
