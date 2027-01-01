"""The official NHS practice list (Organisation Data Service report "epraccur").

The file has no header row, so columns are picked by position.
"""

from pathlib import Path

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[2]
PATH = ROOT / "data" / "raw" / "practices" / "epraccur.csv"
URL = "https://www.odsdatasearchandexport.nhs.uk/api/getReport?report=epraccur"
COLUMNS = {0: "code", 1: "name", 3: "area", 9: "postcode", 10: "opened", 11: "closed", 12: "status", 25: "setting"}
GP_PRACTICE = "RO76"


def download(path=PATH):
    reply = requests.get(URL, timeout=120)
    reply.raise_for_status()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(reply.content)


def load_gp_practices(path=PATH):
    """One row per GP practice, open or closed."""
    raw = pd.read_csv(path, header=None, dtype=str, keep_default_na=False, encoding_errors="replace")
    if raw.shape[1] < 26:
        raise ValueError(f"Practice list has {raw.shape[1]} columns; expected at least 26")
    table = raw[list(COLUMNS)].rename(columns=COLUMNS)
    # A practice can carry several roles, written "RO76|RO268".
    table = table[table["setting"].str.split("|").map(lambda roles: GP_PRACTICE in roles)].copy()
    for column in ("opened", "closed"):
        table[column] = pd.to_datetime(table[column], format="%Y%m%d", errors="coerce")
    if table.empty or table["code"].duplicated().any():
        raise ValueError("Practice list has no GP practices or repeated codes")
    return table.reset_index(drop=True)


def all_codes(path=PATH):
    """Every organisation code in the file, whatever its role."""
    return set(pd.read_csv(path, header=None, dtype=str, usecols=[0], encoding_errors="replace")[0])
