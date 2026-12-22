"""Step 2: Earth Engine features per DHS cluster -> data/processed/gee_features.csv

Buffer = 2 km for urban, 5 km for rural clusters (covers DHS displacement).
Takes roughly 10-30 minutes; no Drive export needed.
"""
import ee
import pandas as pd

import config as C
from gee_layers import summarise


def main():
    ee.Initialize(project=C.GEE_PROJECT)
    cl = pd.read_csv(C.PROC / "clusters.csv")
    feats = [
        ee.Feature(ee.Geometry.Point([r.lon, r.lat]).buffer(C.BUFFER_M[r.urban_rural]),
                   {"id": int(r.cluster_id)})
        for r in cl.itertuples()
    ]
    rows = summarise(ee.FeatureCollection(feats), C.SURVEY_YEAR)
    out = pd.DataFrame(rows).rename(columns={"id": "cluster_id"})
    out.to_csv(C.PROC / "gee_features.csv", index=False)
    miss = out.isna().sum()
    print(f"Wrote {len(out)} rows x {out.shape[1]} columns -> {C.PROC / 'gee_features.csv'}")
    if miss.any():
        print("Missing values per column (cloud gaps etc.):\n", miss[miss > 0])


if __name__ == "__main__":
    main()
