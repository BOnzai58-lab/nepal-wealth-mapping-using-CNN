"""Step 4: migration proxy per district -> data/processed/migration.csv

Input: Census 2021 Table 17 ("households with at least one absentee abroad"), the CSV from
https://censusresults.nsonepal.gov.np/downloads/census-dataset, used as downloaded.

migration_rate = households_abroad / households
"""
import re

import pandas as pd

import config as C


def norm(name: str) -> str:
    """Lower-case, drop spaces and punctuation, so 'Kavrepalanchok' == 'kavre-palanchok'."""
    key = re.sub(r"[^a-z0-9]", "", str(name).lower())
    key = key.replace("dhanusha", "dhanusa")  # census: 'Dhanusa', DHS: 'Dhanusha'
    return key.replace("bardaghatsusta", "")  # census: 'Nawalparasi (Bardaghat Susta East)'


def load_migration() -> pd.DataFrame:
    """One row per district: key (normalised name) and migration_rate."""
    t = pd.read_csv(C.MIGRATION_CSV)
    t = t[(t["dist"] > 0) & (t["gapa"] == 0)]  # district totals; other rows are national, province, local level
    assert len(t) == 77, f"expected 77 district rows, got {len(t)}"
    return pd.DataFrame({"key": t["dname"].map(norm), "migration_rate": t["absntHhld"] / t["TotHhld"]})


def main():
    m = load_migration()

    cl = pd.read_csv(C.PROC / "clusters.csv")
    cl["key"] = cl["district"].map(norm)
    out = cl[["cluster_id", "key"]].merge(m[["key", "migration_rate"]], on="key", how="left")
    bad = sorted(cl.loc[out["migration_rate"].isna(), "district"].unique())
    if bad:
        print("Districts with no migration match (add the spelling to norm()):", bad)
    out[["cluster_id", "migration_rate"]].to_csv(C.PROC / "migration.csv", index=False)
    print(f"Matched {out['migration_rate'].notna().sum()}/{len(out)} clusters")
    print(m["migration_rate"].describe().round(3))


if __name__ == "__main__":
    main()
