-- Shared views. Run by src/nhsrx/analysis.py on a fresh connection that has the
-- analysis database attached read-only as "base" (practice data to October 2025).
-- It also provides two small tables: crosswalk (closed_code, code) and area_names.

-- One row per month, practice and medicine. Closed practices with a strong merger
-- match are folded into the practice that took them on; weight-loss products go.
-- year_to_oct labels a November-to-October year by the October that ends it.
CREATE TABLE monthly AS
SELECT i.month,
       CASE WHEN i.month % 100 >= 11 THEN i.month // 100 + 1 ELSE i.month // 100 END AS year_to_oct,
       COALESCE(x.code, i.practice) AS practice,
       d.substance,
       d.class,
       CAST(SUM(i.items) AS BIGINT) AS items,
       SUM(i.quantity) AS quantity,
       SUM(i.nic) AS nic
FROM base.practice_items i
JOIN base.drug_map d ON d.substance_code = left(i.code, 9) AND d.in_scope
LEFT JOIN crosswalk x ON x.closed_code = i.practice
WHERE i.code NOT IN (SELECT code FROM base.weight_loss_products)
GROUP BY ALL;

-- National totals by month and medicine. These may include the test year.
CREATE VIEW national_monthly AS
SELECT n.month,
       CASE WHEN n.month % 100 >= 11 THEN n.month // 100 + 1 ELSE n.month // 100 END AS year_to_oct,
       n.code AS product,
       d.substance,
       d.class,
       n.items,
       n.quantity,
       n.nic
FROM base.national n
JOIN base.drug_map d ON d.substance_code = left(n.code, 9) AND d.in_scope
WHERE n.code NOT IN (SELECT code FROM base.weight_loss_products);

CREATE VIEW practices AS
SELECT p.code AS practice, p.area, a.area_name
FROM base.practices p
JOIN area_names a USING (area);

CREATE VIEW patients AS
SELECT p.snapshot, COALESCE(x.code, p.code) AS practice, SUM(p.patients) AS patients
FROM base.patients p
LEFT JOIN crosswalk x ON x.closed_code = p.code
GROUP BY 1, 2;

-- Average list over the three snapshots spanning a year. A practice must be on all three.
CREATE VIEW list_size AS
WITH years AS (SELECT UNNEST(range(2021, 2026)) AS year_to_oct),
wanted AS (
    SELECT year_to_oct, make_date(year_to_oct - 1, 10, 1) AS snapshot FROM years
    UNION ALL SELECT year_to_oct, make_date(year_to_oct, 4, 1) FROM years
    UNION ALL SELECT year_to_oct, make_date(year_to_oct, 10, 1) FROM years
)
SELECT w.year_to_oct, p.practice, AVG(p.patients) AS patients
FROM wanted w
JOIN patients p ON p.snapshot = w.snapshot
WHERE p.patients > 0
GROUP BY 1, 2
HAVING COUNT(*) = 3;

-- One row per practice and year: GP practices with at least 1,000 patients.
CREATE TABLE practice_year AS
WITH totals AS (
    SELECT year_to_oct, practice,
           SUM(items) AS diabetes_items,
           SUM(items) FILTER (WHERE class = 'GLP-1 and tirzepatide') AS class_items,
           SUM(items) FILTER (WHERE substance = 'Tirzepatide') AS tirzepatide_items,
           SUM(items) FILTER (WHERE substance = 'Dulaglutide') AS dulaglutide_items
    FROM monthly
    GROUP BY 1, 2
)
SELECT l.year_to_oct, l.practice, r.area, r.area_name, l.patients,
       COALESCE(t.diabetes_items, 0) AS diabetes_items,
       COALESCE(t.class_items, 0) AS class_items,
       COALESCE(t.tirzepatide_items, 0) AS tirzepatide_items,
       COALESCE(t.dulaglutide_items, 0) AS dulaglutide_items
FROM list_size l
JOIN practices r USING (practice)
LEFT JOIN totals t USING (year_to_oct, practice)
WHERE l.patients >= 1000;
