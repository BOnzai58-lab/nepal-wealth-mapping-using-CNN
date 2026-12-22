"""Stage 2 (report 3.2.3 - 3.2.5): predict DHS wealth from cluster tiles + elevation, migration, road distance.

    python src/train_stage2.py      # run again after an interruption: finished folds are skipped

Models, all scored on the same district-grouped 5 folds:
  B1  linear regression on log nightlight radiance
  B2  randomly initialised ResNet-18 trained on wealth only
  B3  Stage 1 backbone, no auxiliary features
  M   Stage 1 backbone + auxiliary features
Then M is refitted on all clusters for the ward map (final.pt).

Outputs (outputs/stage2/): predictions.csv, metrics.csv, folds.csv, final.pt, report.md, fig_scatter.png
"""
import json
import os

import matplotlib
import numpy as np
import pandas as pd
import torch
from torch import nn

import config as C
import train_stage1 as s1
from s06_train_eval import bootstrap_delta, make_folds, reg_metrics

matplotlib.use("Agg")
import matplotlib.pyplot as plt

TILES = C.RAW / "tiles" / "clusters"
STAGE1 = C.OUT / "stage1" / "best.pt"
OUT = C.OUT / "stage2"
AUX = ["elev_2km", "migration_rate", "road_dist_m"]
HEAD_EPOCHS, FULL_EPOCHS, BATCH = 50, 20, 32


class Net(nn.Module):
    def __init__(self, n_aux: int, stage1: dict | None):
        super().__init__()
        self.backbone = s1.make_model(False)
        if stage1:
            self.backbone.load_state_dict(stage1["model"])
        else:  # also re-draw the NIR filter, which make_model derives from the RGB ones
            self.backbone.apply(lambda m: m.reset_parameters() if hasattr(m, "reset_parameters") else None)
        self.backbone.fc = nn.Identity()
        self.head = nn.Sequential(nn.Linear(512 + n_aux, 256), nn.ReLU(), nn.Dropout(0.3), nn.Linear(256, 1))

    def forward(self, x, aux):
        return self.head(torch.cat([self.backbone(x), aux], 1)).squeeze(1)


def turn(x, k: int):
    """One of the 8 flips / 90 degree rotations."""
    x = torch.rot90(x, k % 4, (2, 3))
    return x.flip(3) if k >= 4 else x


def order(n: int):
    """Shuffled batches. A last batch of one tile is dropped: batch norm cannot train on it."""
    return [b for b in torch.randperm(n).split(BATCH) if len(b) > 1]


def step(opt, scaler, pred, y):
    loss = nn.functional.mse_loss(pred, y)
    opt.zero_grad()
    scaler.scale(loss).backward()
    scaler.step(opt)
    scaler.update()


def fit(x, aux, y, stage1, dev):
    """Train one model. With Stage 1 weights: head only, then everything. Without: everything from the start."""
    torch.manual_seed(C.SEED)
    net = Net(aux.shape[1], stage1).to(dev)
    scaler = torch.amp.GradScaler(enabled=dev == "cuda")
    if stage1:
        net.backbone.eval()
        with torch.no_grad():  # the backbone is frozen here, so its 8 augmented outputs are computed once
            feats = torch.stack([torch.cat([net.backbone(turn(b, k)) for b in x.split(BATCH)]) for k in range(8)])
        opt = torch.optim.Adam(net.head.parameters(), lr=1e-4)
        for _ in range(HEAD_EPOCHS):
            for b in order(len(y)):
                k = torch.randint(8, (len(b),))
                step(opt, scaler, net.head(torch.cat([feats[k, b], aux[b]], 1)).squeeze(1), y[b])
        epochs, lr = FULL_EPOCHS, 1e-5
    else:
        epochs, lr = HEAD_EPOCHS + FULL_EPOCHS, 1e-4
    opt = torch.optim.Adam(net.parameters(), lr=lr)
    for _ in range(epochs):
        s1.cool_down()
        net.train()
        if stage1:  # keep the nationwide batch-norm statistics: the clusters are too few to re-estimate them
            net.backbone.eval()
        for b in order(len(y)):
            with torch.autocast(dev, enabled=dev == "cuda"):
                pred = net(turn(x[b], int(torch.randint(8, (1,)))), aux[b])
            step(opt, scaler, pred.float(), y[b])
    return net.eval()


@torch.no_grad()
def predict(net, x, aux):
    return torch.cat([net(a, b) for a, b in zip(x.split(BATCH), aux.split(BATCH))]).cpu().numpy()


def prepare(df, train, cols):
    """Auxiliary features, filled and scaled with training clusters only."""
    a = df[cols].astype(float)
    a = a.fillna(a[train].median())
    return ((a - a[train].mean()) / a[train].std()).to_numpy("float32")


def load():
    labels = pd.read_csv(TILES / "labels.csv")
    labels["cluster_id"] = labels.tile_id.str.extract(r"(\d+)$").astype(int)
    table = pd.read_csv(C.PROC / "training_table.csv")
    df = table.merge(labels[["cluster_id", "tile_id", "viirs_log", "elev_2km"]], on="cluster_id")
    if len(df) < len(table):
        print(f"WARNING: {len(table) - len(df)} clusters have no tile and are left out")
    missing = [c for c in AUX if c not in df or df[c].isna().all()]
    if missing:
        raise SystemExit(f"Missing auxiliary features: {missing}")
    return df


def report(df, oof):
    rows = {m: reg_metrics(df.wealth.to_numpy(), oof[m].to_numpy()) for m in oof}
    metrics = pd.DataFrame(rows).T
    metrics.to_csv(OUT / "metrics.csv", index_label="model")
    pd.concat([df[["cluster_id", "lat", "lon", "district", "fold", "wealth"]], oof], axis=1).to_csv(OUT / "predictions.csv", index=False)
    delta = bootstrap_delta(df.wealth.to_numpy(), oof["M"].to_numpy(), oof["B3"].to_numpy())
    lines = ["# Stage 2 results", "",
             f"{len(df)} DHS clusters, {df.district.nunique()} districts, district-grouped 5-fold cross-validation.", "",
             "| Model | R2 | RMSE | MAE | Pearson r | Spearman |", "|---|---|---|---|---|---|"]
    lines += [f"| {m} | " + " | ".join(f"{r[k]:.3f}" for k in ("r2", "rmse", "mae", "pearson_r", "spearman")) + " |" for m, r in rows.items()]
    lines += ["", f"R2 gain of M over B3 (auxiliary features): {rows['M']['r2'] - rows['B3']['r2']:+.3f}. "
                  f"95% bootstrap interval: {delta[0]:+.3f} to {delta[1]:+.3f}.", "",
              "Every prediction is for a cluster whose district was not used in training that model."]
    (OUT / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    fig, axes = plt.subplots(1, 4, figsize=(14, 3.8), sharex=True, sharey=True)
    for ax, m in zip(axes, oof):
        ax.scatter(df.wealth, oof[m], s=8, color="#2a78d6", alpha=0.6, linewidths=0)
        ax.axline((0, 0), slope=1, color="0.6", lw=1)
        ax.set(title=f"{m}  (R2 {rows[m]['r2']:.2f})", xlabel="DHS wealth")
        ax.spines[["top", "right"]].set_visible(False)
    axes[0].set_ylabel("Predicted wealth")
    fig.tight_layout()
    fig.savefig(OUT / "fig_scatter.png", dpi=150)
    print("\n".join(lines))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    stage1 = torch.load(STAGE1, map_location="cpu", weights_only=False)
    df = load()
    df["fold"] = make_folds(df)
    df[["cluster_id", "district", "fold"]].to_csv(OUT / "folds.csv", index=False)
    s1.TILES = TILES
    mean, std = (np.asarray(stage1[k], "float32").reshape(4, 1, 1) for k in ("mean", "std"))
    x = torch.from_numpy(np.stack([(s1.read_tile(t) - mean) / std for t in df.tile_id]).astype("float32")).to(dev)
    print(f"{len(df)} clusters, device {dev}", flush=True)

    def train(rows, cols, weights):
        w = df.wealth[rows]
        aux = torch.from_numpy(prepare(df, rows, cols)).to(dev)
        y = torch.from_numpy(((w - w.mean()) / w.std()).to_numpy("float32")).to(dev)
        i = torch.from_numpy(np.flatnonzero(rows)).to(dev)
        return fit(x[i], aux[i], y, weights, dev), aux, w.mean(), w.std()

    # Finished folds are reused only for the same data and Stage 1 model.
    key = [len(df), float(df.wealth.sum()), stage1["epoch"], STAGE1.stat().st_mtime]
    saved = OUT / "folds_done.json"
    done = json.loads(saved.read_text()) if saved.exists() else {}
    if done.get("key") != key:
        done = {"key": key}
    oof = pd.DataFrame(index=df.index, columns=["B1", "B2", "B3", "M"], dtype=float)
    setups = {"B2": ([], None), "B3": ([], stage1), "M": (AUX, stage1)}
    for f in range(C.N_FOLDS):
        test = (df.fold == f).to_numpy()
        slope, intercept = np.polyfit(df.viirs_log[~test], df.wealth[~test], 1)
        oof.loc[test, "B1"] = slope * df.viirs_log[test] + intercept
        for name, (cols, weights) in setups.items():
            if f"{name}{f}" not in done:
                net, aux, m, s = train(~test, cols, weights)
                i = torch.from_numpy(np.flatnonzero(test)).to(dev)
                done[f"{name}{f}"] = (predict(net, x[i], aux[i]) * s + m).tolist()
                saved.write_text(json.dumps(done))
            oof.loc[test, name] = done[f"{name}{f}"]
            r = reg_metrics(df.wealth[test].to_numpy(), oof.loc[test, name].to_numpy())
            print(f"fold {f + 1}/{C.N_FOLDS} {name}: R2 {r['r2']:.3f} RMSE {r['rmse']:.3f}", flush=True)

    print("Refitting M on all clusters", flush=True)
    everyone = np.ones(len(df), bool)
    net, _, m, s = train(everyone, AUX, stage1)
    a = df[AUX].astype(float)
    filled = a.fillna(a.median())
    torch.save({"model": net.state_dict(), "aux": AUX, "aux_median": a.median().to_dict(), "aux_mean": filled.mean().to_dict(),
                "aux_std": filled.std().to_dict(), "wealth_mean": float(m), "wealth_std": float(s),
                "mean": stage1["mean"], "std": stage1["std"]}, OUT / "final.pt")
    report(df, oof)


if __name__ == "__main__":
    main()
    os._exit(0)  # torch crashes on normal exit with this Python version; everything is saved by now
