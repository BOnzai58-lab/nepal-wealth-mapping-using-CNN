"""Step 8: predict every grid cell, then aggregate to districts (and wards, if given).

Inputs : data/raw/grid/*.csv (from s07), roads, district polygons, migration CSV,
         outputs/final_model.pkl, optional ward polygons (config WARDS_SHP).
Outputs: outputs/grid_predictions.csv
         outputs/district_predictions.geojson (population-weighted mean, uncertainty, rank)
         outputs/ward_predictions.geojson (only if ward polygons exist)

Uncertainty = spread (std) of the 5 fold models' predictions for each cell.
"""
import pickle
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd

import config as C
import models  # noqa: F401  (needed to unpickle final_model.pkl)
from s03_roads import PAVED, UTM
from s04_migration import load_migration, norm

WARDS_SHP = C.RAW / "wards" / "wards.shp"
WARD_NAME_FIELD = "WARD_ID"   # change to the ID/name field of your ward file


def load_grid() -> gpd.GeoDataFrame:
    files = sorted(Path(C.RAW / "grid").glob("*.csv"))
    if not files:
        raise SystemExit("No grid CSVs in data/raw/grid/. Run s07 and download its exports.")
    df = pd.concat([pd.read_csv(f) for f in files], ignore_index=True)
    df = df.drop(columns=[c for c in ["system:index", ".geo"] if c in df.columns])
    return gpd.GeoDataFrame(df, geometry=gpd.points_from_xy(df.lon, df.lat), crs=4326)


def add_local_features(g: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    roads = gpd.read_file(C.ROADS_SHP, columns=["fclass", "geometry"])
    roads = roads[roads["fclass"].isin(PAVED)].to_crs(UTM)
    gu = g.to_crs(UTM)
    near = gpd.sjoin_nearest(gu[["cell_id", "geometry"]], roads[["geometry"]], distance_col="d")
    g["road_dist_log"] = np.log1p(g["cell_id"].map(near.groupby("cell_id")["d"].min()))
    g["pop_log"] = np.log1p(g["pop"])
    g["is_urban"] = (g["urban_rural"] == "U").astype(int)

    dist = gpd.read_file(C.DISTRICTS_SHP).to_crs(4326)[[C.DISTRICT_NAME_FIELD, "geometry"]]
    g = gpd.sjoin(g, dist, how="left", predicate="within").drop(columns="index_right")
    g = g.rename(columns={C.DISTRICT_NAME_FIELD: "district"})
    if C.MIGRATION_CSV.exists():
        g["migration_rate"] = g["district"].map(norm).map(load_migration().set_index("key")["migration_rate"])
    return g


def aggregate(g, polys, name_field, out_path):
    polys = polys.to_crs(4326)[[name_field, "geometry"]]
    j = gpd.sjoin(g[["pred", "pred_sd", "cell_pop", "geometry"]], polys, predicate="within")
    w = j["cell_pop"].clip(lower=1e-6)
    agg = j.assign(wp=j["pred"] * w, ws=j["pred_sd"] * w, w=w).groupby(name_field).agg(
        wealth=("wp", "sum"), sd=("ws", "sum"), w=("w", "sum"), n_cells=("pred", "size"))
    agg["wealth"] /= agg["w"]
    agg["uncertainty"] = agg["sd"] / agg["w"]
    agg["rank_poorest_first"] = agg["wealth"].rank(method="min").astype(int)
    agg["percentile"] = (agg["wealth"].rank(pct=True) * 100).round(1)
    out = polys.merge(agg.drop(columns=["sd", "w"]).reset_index(), on=name_field, how="left")
    out.to_file(out_path, driver="GeoJSON")
    print(f"Wrote {out_path.name}: {out['wealth'].notna().sum()} units with estimates")


def main():
    bundle = pickle.load(open(C.OUT / "final_model.pkl", "rb"))
    g = add_local_features(load_grid())
    X = g.reindex(columns=bundle["features"])
    g["pred"] = bundle["model"].predict(X)
    g["pred_sd"] = np.std([m.predict(X) for m in bundle["fold_models"]], axis=0)
    g.drop(columns="geometry").to_csv(C.OUT / "grid_predictions.csv", index=False)
    print(f"Predicted {len(g)} settled 1 km cells")

    aggregate(g, gpd.read_file(C.DISTRICTS_SHP), C.DISTRICT_NAME_FIELD,
              C.OUT / "district_predictions.geojson")
    if WARDS_SHP.exists():
        aggregate(g, gpd.read_file(WARDS_SHP), WARD_NAME_FIELD, C.OUT / "ward_predictions.geojson")


if __name__ == "__main__":
    main()
