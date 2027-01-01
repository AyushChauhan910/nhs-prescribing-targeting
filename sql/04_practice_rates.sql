-- Class items per 1,000 patients by practice: how spread out are practices?
SELECT year_to_oct,
       COUNT(*) AS practices,
       ROUND(quantile_cont(rate, 0.10), 1) AS p10,
       ROUND(quantile_cont(rate, 0.25), 1) AS p25,
       ROUND(median(rate), 1) AS median,
       ROUND(quantile_cont(rate, 0.75), 1) AS p75,
       ROUND(quantile_cont(rate, 0.90), 1) AS p90,
       ROUND(MAX(rate), 1) AS highest
FROM (SELECT year_to_oct, 1000.0 * class_items / patients AS rate FROM practice_year)
GROUP BY 1
ORDER BY 1;
