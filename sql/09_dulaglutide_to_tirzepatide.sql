-- Did practices that cut dulaglutide most have more tirzepatide later?
-- A description only: larger dulaglutide users had more to cut, and practice data
-- cannot show whether any patient switched.
WITH pairs AS (
    SELECT practice,
           1000.0 * a.dulaglutide_items / a.patients AS dulaglutide_2023,
           1000.0 * b.dulaglutide_items / b.patients - 1000.0 * a.dulaglutide_items / a.patients AS dulaglutide_change,
           1000.0 * b.tirzepatide_items / b.patients AS tirzepatide_2025,
           1000.0 * b.class_items / b.patients - 1000.0 * a.class_items / a.patients AS class_change
    FROM (SELECT * FROM practice_year WHERE year_to_oct = 2023) a
    JOIN (SELECT * FROM practice_year WHERE year_to_oct = 2025) b USING (practice)
),
grouped AS (
    SELECT *, NTILE(4) OVER (ORDER BY dulaglutide_change, practice) AS quarter
    FROM pairs
)
SELECT quarter AS quarter_1_cut_most,
       COUNT(*) AS practices,
       ROUND(AVG(dulaglutide_2023), 1) AS dulaglutide_per_1000_in_2023,
       ROUND(AVG(dulaglutide_change), 1) AS dulaglutide_change,
       ROUND(AVG(tirzepatide_2025), 1) AS tirzepatide_per_1000_in_2025,
       ROUND(AVG(class_change), 1) AS whole_class_change
FROM grouped
GROUP BY 1
ORDER BY 1;
