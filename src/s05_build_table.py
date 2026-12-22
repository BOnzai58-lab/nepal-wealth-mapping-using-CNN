"""Step 5: join everything -> data/processed/training_table.csv

Missing files are skipped with a warning, so you can train before all
sources are ready (the model scripts drop feature groups that are absent).
"""
import numpy as np
import pandas as pd

import config as C

PARTS = ["gee_features.csv", "roads.csv", "migration.csv"]


def main():
    df = pd.read_csv(C.PROC / "clusters.csv")
    for p in PARTS:
        f = C.PROC / p
        if f.exists():
            df = df.merge(pd.read_csv(f), on="cluster_id", how="left")
        else:
            print(f"WARNING: {p} not found, skipped")
    if "road_dist_m" in df:
        df["road_dist_log"] = np.log1p(df["road_dist_m"])
    if "pop" in df:
        df["pop_log"] = np.log1p(df["pop"])
    df.to_csv(C.PROC / "training_table.csv", index=False)
    print(f"Training table: {df.shape[0]} clusters x {df.shape[1]} columns")


if __name__ == "__main__":
    main()
