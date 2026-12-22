"""Step 3: distance (m) from each cluster to the nearest paved road -> data/processed/roads.csv

Roads: Geofabrik Nepal shapefile extract, layer gis_osm_roads_free_1
(https://download.geofabrik.de/asia/nepal.html, nepal-latest-free.shp.zip).
Keep .shp, .shx, .dbf, .prj, .cpg together.
"""
import geopandas as gpd
import pandas as pd

import config as C

PAVED = {"motorway", "trunk", "primary", "secondary", "tertiary",
         "motorway_link", "trunk_link", "primary_link", "secondary_link", "tertiary_link",
         "residential"}  # 'unclassified', 'track', 'path' excluded: mostly unpaved in Nepal
UTM = 32645  # WGS 84 / UTM 45N, metres; fine for nearest-distance over Nepal


def main():
    cl = pd.read_csv(C.PROC / "clusters.csv")
    pts = gpd.GeoDataFrame(cl[["cluster_id"]], geometry=gpd.points_from_xy(cl.lon, cl.lat),
                           crs=4326).to_crs(UTM)
    roads = gpd.read_file(C.ROADS_SHP, columns=["fclass", "geometry"])
    roads = roads[roads["fclass"].isin(PAVED)].to_crs(UTM)
    print(f"{len(roads)} road segments kept")
    j = gpd.sjoin_nearest(pts, roads[["geometry"]], distance_col="road_dist_m")
    j = j.groupby("cluster_id", as_index=False)["road_dist_m"].min()
    j.to_csv(C.PROC / "roads.csv", index=False)
    print(j["road_dist_m"].describe().round(1))


if __name__ == "__main__":
    main()
