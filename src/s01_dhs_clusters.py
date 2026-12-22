"""Step 1: DHS cluster table -> data/processed/clusters.csv

One row per cluster: id, lat, lon, urban/rural, province, district,
number of households, mean wealth (HV271, weighted by hv005).
Clusters with GPS (0, 0) are dropped (DHS marks missing GPS that way).
"""
import geopandas as gpd
import numpy as np
import pandas as pd

import config as C

DISTRICT_CANDIDATES = ["shdist", "sdist", "shdistrict", "hv024a"]


def load_households() -> pd.DataFrame:
    hr = pd.read_stata(C.DHS_HR_DTA, convert_categoricals=False)
    raw_name = {c.lower(): c for c in hr.columns}
    hr.columns = [c.lower() for c in hr.columns]
    hr["wealth"] = hr["hv271"] / 100000.0       # HV271 is stored with 5 implied decimals
    hr["w"] = hr["hv005"] / 1e6                 # household sample weight
    dist_col = next((c for c in DISTRICT_CANDIDATES if c in hr.columns), None)
    g = hr.groupby("hv001")
    out = pd.DataFrame({
        "wealth": g.apply(lambda d: np.average(d["wealth"], weights=d["w"])),
        "wealth_unweighted": g["wealth"].mean(),
        "n_households": g.size(),
        "province_code": g["hv024"].first(),
    })
    if dist_col:
        # names, not codes: s04 joins the migration table on district name
        hr[dist_col] = pd.read_stata(C.DHS_HR_DTA, columns=[raw_name[dist_col]]).iloc[:, 0]
        out["district"] = g[dist_col].first().astype(str)
        print(f"District code taken from household column '{dist_col}'.")
    return out.reset_index().rename(columns={"hv001": "cluster_id"})


def main():
    gps = gpd.read_file(C.DHS_GPS_SHP)
    gps = gps[(gps["LATNUM"] != 0) & (gps["LONGNUM"] != 0)]
    cl = gps[["DHSCLUST", "LATNUM", "LONGNUM", "URBAN_RURA", "ADM1NAME", "geometry"]].rename(
        columns={"DHSCLUST": "cluster_id", "LATNUM": "lat", "LONGNUM": "lon",
                 "URBAN_RURA": "urban_rural", "ADM1NAME": "province"})
    cl["cluster_id"] = cl["cluster_id"].astype(int)

    hh = load_households()
    df = cl.merge(hh, on="cluster_id", how="inner")

    if "district" not in df.columns:
        if not C.DISTRICTS_SHP.exists():
            raise SystemExit(
                "No district code in the household file. Download district polygons "
                f"(HDX cod-ab-npl, see README) to {C.DISTRICTS_SHP} and rerun.")
        dist = gpd.read_file(C.DISTRICTS_SHP).to_crs(df.crs)
        df = gpd.sjoin(df, dist[[C.DISTRICT_NAME_FIELD, "geometry"]], how="left", predicate="within")
        df = df.rename(columns={C.DISTRICT_NAME_FIELD: "district"}).drop(columns="index_right")
        print(f"District assigned by spatial join: {df['district'].isna().sum()} clusters unmatched.")

    df = pd.DataFrame(df.drop(columns="geometry"))
    df.to_csv(C.PROC / "clusters.csv", index=False)
    print(f"Wrote {len(df)} clusters, {df['district'].nunique()} districts -> {C.PROC / 'clusters.csv'}")
    print(df[["wealth", "n_households"]].describe().round(3))


if __name__ == "__main__":
    main()
