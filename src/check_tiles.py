"""Read every pixel of every downloaded tile and report corrupt or unusable ones.

    python check_tiles.py            # changes nothing in data/raw
Writes outputs/tile_check.csv: one row per tile.
"""
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd
import rasterio

import config as C

TILES = C.RAW / "tiles" / "grid"


def check(path) -> dict:
    row = {"tile_id": path.stem, "problem": ""}
    try:
        with rasterio.open(path) as r:
            x = r.read()
            row["left"], row["top"] = r.bounds.left, r.bounds.top
            if x.shape != (4, 224, 224) or r.res != (10, 10) or str(r.crs) != "EPSG:32645":
                row["problem"] = f"wrong format {x.shape} {r.res} {r.crs}"
        row["empty_share"] = float((x == 0).any(0).mean())
        row["flat"] = bool((x.reshape(4, -1).std(1) == 0).any())
        row["snow_share"] = float((x[:3].min(0) > 4000).mean())
    except Exception as e:      # a damaged file must be reported, not stop the check
        row["problem"] = f"unreadable: {e}"
    return row


def main():
    files = sorted(TILES.glob("*.tif"))
    with ThreadPoolExecutor(4) as pool:
        df = pd.DataFrame(pool.map(check, files))
    lab = pd.read_csv(TILES / "labels.csv")
    df = df.merge(lab.drop_duplicates("tile_id"), on="tile_id", how="left")
    moved = df["left"].notna() & ((df["left"] != df["x_min"]) | (df["top"] != df["y_max"]))
    df.loc[moved, "problem"] = "wrong position or no label row"
    df.to_csv(C.OUT / "tile_check.csv", index=False)
    print(f"{len(df)} tiles read completely")
    print(f"corrupt or wrong format:     {(df['problem'] != '').sum()}")
    print(f"constant band:               {df['flat'].eq(True).sum()}")
    print(f"more than 10 % empty pixels: {(df['empty_share'] > .1).sum()}")
    print(f"more than 50 % snow/bright:  {(df['snow_share'] > .5).sum()}")
    print(f"missing nightlight label:    {df['viirs_log'].isna().sum()}")
    print(df.loc[df["problem"] != "", ["tile_id", "problem"]].head(10).to_string(index=False)
          if (df["problem"] != "").any() else "No corrupt tiles.")


if __name__ == "__main__":
    main()
