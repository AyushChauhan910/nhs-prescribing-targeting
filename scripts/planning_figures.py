"""Reproduce the national figures quoted in PLAN.md and find tirzepatide's first month.

National totals only, so this is safe to run before the final test.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from nhsrx.api import bnf_column, query, table_name  # noqa: E402
from nhsrx.results import record  # noqa: E402

TIRZEPATIDE = "0601023AZ"
# GLP-1 medicines and tirzepatide: chemical substance codes, weight-loss brands still included.
CLASS = ["0601023AZ", "0601023AW", "0601023AQ", "0601023AB", "0601023Y0", "0601023AI"]


def national(table, column, codes):
    where = " OR ".join(f"{column} LIKE '{c}%'" for c in codes)
    row = query(table, f"SELECT SUM(ITEMS) AS items, COUNT(DISTINCT PRACTICE_CODE) AS orgs "
                       f"FROM `{table}` WHERE {where}")[0]
    return int(row["items"] or 0), int(row["orgs"] or 0)


def months(start, end):
    year, month = start
    while (year, month) <= end:
        yield year, month
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)


def main():
    first = None
    for year, month in months((2022, 10), (2024, 3)):
        table = table_name(year, month)
        items, orgs = national(table, bnf_column(table), [TIRZEPATIDE])
        print(f"{year}-{month:02d} tirzepatide items={items} organisations={orgs}")
        record(f"tirzepatide_items_{year}{month:02d}", items, table, f"{orgs} organisations")
        if items and first is None:
            first = f"{year}-{month:02d}"
    record("tirzepatide_first_month", first, "monthly EPD tables 2022-10 to 2024-03",
           "First month in that range with any item")
    print("first month:", first)

    for year in (2023, 2025, 2026):
        table = table_name(year, 10)
        items, orgs = national(table, bnf_column(table), CLASS)
        record(f"class_items_{year}10", items, table, "GLP-1 and tirzepatide, all organisations")
        print(f"class Oct {year}: {items}")

    for name, code, years in (("dulaglutide", "0601023AQ", (2023, 2026)),
                              ("liraglutide", "0601023AB", (2022, 2024))):
        for year in years:
            table = table_name(year, 10)
            items, orgs = national(table, bnf_column(table), [code])
            record(f"{name}_items_{year}10", items, table, "all organisations")
            record(f"{name}_organisations_{year}10", orgs, table, "all organisations")
            print(f"{name} Oct {year}: items={items} organisations={orgs}")


if __name__ == "__main__":
    main()
