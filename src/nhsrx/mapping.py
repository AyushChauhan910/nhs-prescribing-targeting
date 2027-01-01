"""Which medicine belongs to which class.

data/drug_class_map.csv and data/weight_loss_products.csv are the source of truth
once written: review and edit them there. They are drafted from the national data
only if they do not exist, and every code seen must appear in the map.
"""

import re

import pandas as pd

from . import config, download

MAP_PATH = config.ROOT / "data" / "drug_class_map.csv"
WEIGHT_PATH = config.ROOT / "data" / "weight_loss_products.csv"

CLASS_GLP1 = "GLP-1 and tirzepatide"
GLP1_NAMES = ("glutide", "exenatide", "lixisenatide", "tirzepatide", "orforglipron")
EXCLUDED_SECTIONS = {"060104": "treats low blood sugar, not diabetes control",
                     "060106": "test strips and monitoring items, not medicines"}
MEDICINE_SECTIONS = ("060101", "060102")

# Brands licensed for weight management only. Wegovy and Saxenda were named in the
# approved plan; the others were checked against section 4.1 of their product summaries.
EMC = "https://www.medicines.org.uk/emc/product/{}/smpc"
WEIGHT_BRANDS = {
    "Wegovy": "semaglutide weight-management brand",
    "Saxenda": "liraglutide weight-management brand",
    "Nevolat": "weight management only: " + EMC.format(100226),
    "Biolide": "weight management only: " + EMC.format(100249),
    "Plaobes": "weight management only: " + EMC.format(101453),
}


def classify(code, name):
    """(class, in_scope, reason) for one chemical substance."""
    section, text = code[:6], name.lower()
    if section in EXCLUDED_SECTIONS:
        return "excluded", False, EXCLUDED_SECTIONS[section]
    if section not in MEDICINE_SECTIONS:
        return "unmapped", False, "section not covered by any rule"
    if section == "060101" or "insulin" in text or re.match(r"ins\b", text):
        return "insulin", True, "insulin, including insulin combinations"
    if "gliflozin" in text:
        return "SGLT2", True, "name contains a gliflozin"
    if "gliptin" in text:
        return "DPP-4", True, "name contains a gliptin"
    if any(word in text for word in GLP1_NAMES):
        return CLASS_GLP1, True, "GLP-1 receptor agonist or tirzepatide"
    if code.startswith("0601022") and "/" not in text:
        return "metformin", True, "biguanide section"
    if code.startswith("0601021"):
        return "sulfonylurea", True, "sulfonylurea section"
    return "other", True, "no more specific rule"


def strength(name):
    """'Semaglutide 1.7mg/0.75ml inj ...' -> '1.7mg/0.75ml'."""
    found = re.search(r"\d+(?:\.\d+)?mg(?:/\d+(?:\.\d+)?ml)?", name)
    return found.group(0) if found else None


def weight_loss_products(products):
    """products: code, name. Branded weight-loss products, plus generic-named
    semaglutide in a strength only the weight-loss brand comes in."""
    rows = []
    for brand, reason in WEIGHT_BRANDS.items():
        for row in products[products["name"].str.startswith(brand)].itertuples():
            rows.append((row.code, row.name, reason))

    def strengths(*brands):
        names = products.loc[products["name"].str.startswith(brands), "name"]
        return {strength(n) for n in names} - {None}

    only_weight = strengths("Wegovy") - strengths("Ozempic", "Rybelsus")
    generic = products[products["name"].str.startswith("Semaglutide ")]
    for row in generic.itertuples():
        if strength(row.name) in only_weight:
            rows.append((row.code, row.name, "generic name, but a strength only Wegovy comes in"))
    return pd.DataFrame(rows, columns=["code", "name", "reason"]).sort_values("name")


def national_products():
    """Every section 6.1 product ever seen nationally, newest name first."""
    frames = []
    for month in config.HISTORY_MONTHS:
        frame = pd.read_parquet(download.path("national", month))
        frames.append(frame.assign(month=month))
    everything = pd.concat(frames, ignore_index=True)
    everything["substance_code"] = everything["code"].str[:9]
    return everything.sort_values("month", ascending=False)


def build():
    """Write the two CSVs if missing, then return (map, weight_loss, problems)."""
    seen = national_products()
    if not MAP_PATH.exists():
        rows = []
        for code, group in seen.groupby("substance_code"):
            name = group["substance"].iloc[0]
            klass, in_scope, reason = classify(code, name)
            rows.append((code, name, klass, in_scope, "/" in name, int(group["items"].sum()),
                         group["month"].min(), group["month"].max(), reason))
        pd.DataFrame(rows, columns=["substance_code", "substance", "class", "in_scope", "combination",
                                    "items_2014_2026", "first_month", "last_month", "reason"]
                     ).sort_values(["class", "substance"]).to_csv(MAP_PATH, index=False)
    if not WEIGHT_PATH.exists():
        weight_loss_products(seen.drop_duplicates("code")[["code", "name"]]).to_csv(WEIGHT_PATH, index=False)

    drug_map = pd.read_csv(MAP_PATH, dtype={"substance_code": str})
    weight = pd.read_csv(WEIGHT_PATH, dtype={"code": str})
    missing = sorted(set(seen["substance_code"]) - set(drug_map["substance_code"]))
    problems = [f"code {c} is not in the map" for c in missing]
    problems += [f"code {c} is marked unmapped" for c in
                 drug_map.loc[drug_map["class"] == "unmapped", "substance_code"]]
    return drug_map, weight, problems
