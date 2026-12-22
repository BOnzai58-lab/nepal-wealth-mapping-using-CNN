"""Download the CNN image tiles described in the project report (sections 3.1.2, 3.1.3, 7.2).

    python download_tiles.py clusters            # one tile per DHS cluster
    python download_tiles.py grid --limit 20     # quick trial
    python download_tiles.py grid                # every tile covering Nepal

Tile:   Sentinel-2 L2A, bands in order B4 B3 B2 B8 (R G B NIR), 224 x 224 px at 10 m, GeoTIFF.
        uint16 reflectance x 10000, 0 = no clear observation.
Recipe: scenes of SURVEY_YEAR with < 20 % cloud, SCL mask, per-pixel median.
Labels: labels.csv with mean VIIRS radiance in the tile, ln(1 + radiance), and mean SRTM
        elevation within 2 km of the tile centre.

Output goes to data/raw/tiles/<clusters|grid>/. Rerun the same command to resume: finished
tiles are skipped. Grid tiles are in a fixed random order, so --limit N, or stopping early,
still leaves a sample spread over the whole country.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed

import ee
import geopandas as gpd
import numpy as np
import pandas as pd

import config as C

CRS = "EPSG:32645"      # UTM 45N, also used by s07; about 0.5 % scale error in the far west
PX, SCALE = 224, 10
SIZE = PX * SCALE       # 2240 m
BANDS = ["B4", "B3", "B2", "B8"]
# vegetation, bare/built, water, snow. Snow is kept so that high-Himalaya tiles are not empty.
SCL_CLEAR = [4, 5, 6, 11]
HIGH_VOLUME = "https://earthengine-highvolume.googleapis.com"


def tile_table(ids, x_centre, y_centre) -> pd.DataFrame:
    """Tile corners snapped to the 10 m pixel grid, so every tile is exactly 224 x 224."""
    x0 = (np.round((np.asarray(x_centre) - SIZE / 2) / SCALE) * SCALE).astype(int)
    y1 = (np.round((np.asarray(y_centre) + SIZE / 2) / SCALE) * SCALE).astype(int)
    ll = gpd.GeoSeries(gpd.points_from_xy(x0 + SIZE / 2, y1 - SIZE / 2), crs=CRS).to_crs(4326)
    return pd.DataFrame({"tile_id": list(ids), "x_min": x0, "y_max": y1,
                         "lon": ll.x.round(6), "lat": ll.y.round(6)})


def cluster_tiles() -> pd.DataFrame:
    if not C.DHS_GPS_SHP.exists():
        raise SystemExit(f"DHS GPS file not found: {C.DHS_GPS_SHP}\n"
                         "Download it with your account from dhsprogram.com and unzip it there.")
    g = gpd.read_file(C.DHS_GPS_SHP)
    g = g[(g["LATNUM"] != 0) & (g["LONGNUM"] != 0)]      # (0, 0) = GPS missing
    p = gpd.GeoSeries(gpd.points_from_xy(g["LONGNUM"], g["LATNUM"]), crs=4326).to_crs(CRS)
    return tile_table([f"cluster_{int(i):04d}" for i in g["DHSCLUST"]], p.x, p.y)


def grid_tiles() -> pd.DataFrame:
    """Non-overlapping tiles whose centre lies in Nepal."""
    nepal = gpd.read_file(C.DISTRICTS_SHP.with_name("npl_admin0.shp")).to_crs(CRS)
    x0, y0, x1, y1 = nepal.total_bounds
    col, row = np.meshgrid(np.arange(x0 // SIZE, x1 // SIZE + 1), np.arange(y0 // SIZE, y1 // SIZE + 1))
    col, row = col.ravel().astype(int), row.ravel().astype(int)
    pts = gpd.GeoSeries(gpd.points_from_xy((col + .5) * SIZE, (row + .5) * SIZE), crs=CRS)
    keep = pts.within(nepal.union_all()).to_numpy()
    t = tile_table([f"grid_{c}_{r}" for c, r in zip(col[keep], row[keep])], pts[keep].x, pts[keep].y)
    return t.sample(frac=1, random_state=C.SEED).reset_index(drop=True)


def period():
    return f"{C.SURVEY_YEAR}-01-01", f"{C.SURVEY_YEAR + 1}-01-01"


def s2_composite(region: ee.Geometry) -> ee.Image:
    def mask(im):
        scl = im.select("SCL")
        return im.updateMask(scl.remap(SCL_CLEAR, [1] * len(SCL_CLEAR), 0))

    return (ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED").filterBounds(region)
            .filterDate(*period()).filter(ee.Filter.lt("CLOUDY_PIXEL_PERCENTAGE", 20))
            .map(mask).select(BANDS).median().unmask(0).toUint16())


def fetch(tile, folder) -> None:
    box = ee.Geometry.Rectangle([tile.x_min, tile.y_max - SIZE, tile.x_min + SIZE, tile.y_max], CRS, False)
    data = ee.data.computePixels({
        "expression": s2_composite(box),
        "fileFormat": "GEO_TIFF",
        "grid": {"dimensions": {"width": PX, "height": PX}, "crsCode": CRS,
                 "affineTransform": {"scaleX": SCALE, "shearX": 0, "translateX": int(tile.x_min),
                                     "shearY": 0, "scaleY": -SCALE, "translateY": int(tile.y_max)}},
    })
    if data[:4] not in (b"II*\0", b"MM\0*"):
        raise ValueError("response is not a TIFF")
    part = folder / f"{tile.tile_id}.part"      # rename last, so an interrupted file is never kept
    part.write_bytes(data)
    part.replace(folder / f"{tile.tile_id}.tif")


def write_labels(tiles: pd.DataFrame, path, chunk: int = 200) -> None:
    """Append VIIRS and elevation labels for tiles that are not in labels.csv yet."""
    done = set(pd.read_csv(path)["tile_id"]) if path.exists() else set()
    todo = tiles[~tiles["tile_id"].isin(done)]
    viirs = (ee.ImageCollection("NOAA/VIIRS/DNB/ANNUAL_V22").filterDate(*period())
             .first().select(["average"], ["viirs_mean"]))
    dem = ee.Image("USGS/SRTMGL1_003").select(["elevation"], ["elev_2km"])

    def reduce(img, feats, scale, name):
        res = img.reduceRegions(ee.FeatureCollection(feats), ee.Reducer.mean().setOutputs([name]), scale)
        return {f["properties"]["tile_id"]: f["properties"].get(name) for f in res.getInfo()["features"]}

    for i in range(0, len(todo), chunk):
        part = todo.iloc[i:i + chunk].copy()
        boxes = [ee.Feature(ee.Geometry.Rectangle([t.x_min, t.y_max - SIZE, t.x_min + SIZE, t.y_max], CRS, False),
                            {"tile_id": t.tile_id}) for t in part.itertuples()]
        discs = [ee.Feature(ee.Geometry.Point([t.lon, t.lat]).buffer(2000), {"tile_id": t.tile_id})
                 for t in part.itertuples()]
        part["viirs_mean"] = part["tile_id"].map(reduce(viirs, boxes, 463.83, "viirs_mean")).astype(float)
        part["viirs_log"] = np.log1p(part["viirs_mean"].clip(lower=0))
        part["elev_2km"] = part["tile_id"].map(reduce(dem, discs, 30, "elev_2km")).astype(float)
        part.to_csv(path, mode="a", header=not path.exists(), index=False)
        print(f"labels {i + len(part)}/{len(todo)}", flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("which", choices=["clusters", "grid"])
    ap.add_argument("--limit", type=int, help="only the first N tiles")
    ap.add_argument("--workers", type=int, default=10, help="parallel requests")
    ap.add_argument("--dry-run", action="store_true", help="count tiles, do not contact Earth Engine")
    a = ap.parse_args()

    tiles = (cluster_tiles() if a.which == "clusters" else grid_tiles()).head(a.limit)
    folder = C.RAW / "tiles" / a.which
    todo = [t for t in tiles.itertuples() if not (folder / f"{t.tile_id}.tif").exists()]
    print(f"{len(tiles)} tiles, {len(tiles) - len(todo)} already downloaded, {len(todo)} to go -> {folder}")
    if a.dry_run:
        return

    ee.Initialize(project=C.GEE_PROJECT, opt_url=HIGH_VOLUME)
    folder.mkdir(parents=True, exist_ok=True)
    write_labels(tiles, folder / "labels.csv")

    failed = []
    with ThreadPoolExecutor(a.workers) as pool:
        jobs = {pool.submit(fetch, t, folder): t.tile_id for t in todo}
        for n, job in enumerate(as_completed(jobs), 1):
            if job.exception():
                failed.append(jobs[job])
                print(f"FAILED {jobs[job]}: {job.exception()}", flush=True)
                if len(failed) == n == 20:      # nothing works: stop instead of failing thousands of times
                    pool.shutdown(cancel_futures=True)
                    raise SystemExit("The first 20 tiles all failed, stopping.")
            if n % 50 == 0 or n == len(jobs):
                print(f"tiles {n}/{len(jobs)}", flush=True)
    if failed:
        raise SystemExit(f"{len(failed)} tiles failed. Rerun the same command to retry them.")
    print("All tiles downloaded.")


if __name__ == "__main__":
    main()
