"""Evaluate a finished Stage 1 run and write its report.

    python report_stage1.py                                  # outputs/stage1
    python report_stage1.py --out ../outputs/dry_run_stage1

Writes into the run folder: report.md, metrics.json, predictions.csv, fig_loss.png, fig_scatter.png, fig_map.png
"""
import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import geopandas as gpd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import torch
from matplotlib.colors import LinearSegmentedColormap

import config as C
from train_stage1 import SAVE, Tiles, batches, make_model, scores

BLUE, ORANGE, INK, MUTED, GRID = "#257de0", "#f47230", "#191919", "#666666", "#e7e7e7"
BLUES = LinearSegmentedColormap.from_list("blues", ["#84b9f3", "#338ced", "#1b64be", "#0e3d7e"])
plt.rcParams.update({"font.size": 10, "axes.edgecolor": "#c2c2c2", "axes.labelcolor": MUTED, "text.color": INK,
                     "xtick.color": MUTED, "ytick.color": MUTED, "axes.spines.top": False,
                     "axes.spines.right": False, "figure.dpi": 150})


def predict(df, state, dev, threads=4) -> np.ndarray:
    model = make_model(pretrained=False).to(dev)
    model.load_state_dict(state["model"])
    model.eval()
    data = Tiles(df, state["mean"].numpy(force=True), state["std"].numpy(force=True), False)
    with torch.no_grad(), torch.autocast(dev, enabled=dev == "cuda"), ThreadPoolExecutor(threads) as pool:
        return np.concatenate([model(x.to(dev)).squeeze(1).float().cpu().numpy()
                               for x, _ in batches(data, 32, pool, threads)])


def figures(out, hist, va):
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.plot(hist["epoch"], hist["train_loss"], color=BLUE, lw=2, label="training")
    ax.plot(hist["epoch"], hist["val_loss"], color=ORANGE, lw=2, label="validation")
    b = hist.loc[hist["val_loss"].idxmin()]
    ax.plot(b["epoch"], b["val_loss"], "o", ms=8, color=ORANGE, mec="white", mew=2)
    ax.annotate(f"best {b['val_loss']:.4f}", (b["epoch"], b["val_loss"]), xytext=(0, 10),
                textcoords="offset points", ha="center")
    ax.set(xlabel="epoch", ylabel="mean squared error", title="Stage 1 loss", ylim=(0, None))
    ax.xaxis.get_major_locator().set_params(integer=True)
    ax.grid(axis="y", color=GRID, lw=.8); ax.set_axisbelow(True); ax.legend(frameon=False)
    fig.tight_layout(); fig.savefig(out / "fig_loss.png"); plt.close(fig)

    fig, ax = plt.subplots(figsize=(5.2, 5))
    hi = max(va["viirs_log"].max(), va["pred"].max()) * 1.03
    lo = min(0, va["pred"].min())
    ax.plot([lo, hi], [lo, hi], color="#c2c2c2", lw=1)
    ax.scatter(va["viirs_log"], va["pred"], s=14, color=BLUE, alpha=.45, lw=0)
    ax.set(xlabel="actual ln(1 + radiance)", ylabel="predicted ln(1 + radiance)",
           title="Validation tiles (line = perfect)", xlim=(lo, hi), ylim=(lo, hi))
    ax.grid(color=GRID, lw=.8); ax.set_axisbelow(True)
    fig.tight_layout(); fig.savefig(out / "fig_scatter.png"); plt.close(fig)

    nepal = gpd.read_file(C.DISTRICTS_SHP.with_name("npl_admin0.shp"))
    fig, axes = plt.subplots(2, 1, figsize=(8, 8))
    top = max(va["viirs_log"].quantile(.99), .1)
    for ax, col, name in zip(axes, ["viirs_log", "pred"], ["Actual", "Predicted"]):
        nepal.boundary.plot(ax=ax, color="#c2c2c2", lw=.8)
        p = ax.scatter(va["lon"], va["lat"], c=va[col], s=5, cmap=BLUES, vmin=0, vmax=top, lw=0)
        ax.set_title(f"{name} nightlight, validation tiles only"); ax.set_axis_off()
    fig.colorbar(p, ax=axes, shrink=.6, label="ln(1 + radiance)", extend="max")
    fig.savefig(out / "fig_map.png", bbox_inches="tight"); plt.close(fig)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", default=str(SAVE))
    out = Path(ap.parse_args().out)
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    df, hist = pd.read_csv(out / "tiles.csv"), pd.read_csv(out / "history.csv")
    state = torch.load(out / "best.pt", map_location=dev)
    tr, va = df[~df["val"]], df[df["val"]].copy()
    va["pred"] = predict(va, state, dev)
    va.to_csv(out / "predictions.csv", index=False)

    y, p = va["viirs_log"].to_numpy(), va["pred"].to_numpy()
    m = {"best_epoch": int(state["epoch"]), "epochs_run": int(hist["epoch"].max()), "train_tiles": len(tr),
         "val_tiles": len(va), "val_lit_tiles": int((y > np.log1p(1.0)).sum()),
         **{f"model_{k}": v for k, v in scores(y, p).items()},
         "baseline_mse": float(((y - tr["viirs_log"].mean()) ** 2).mean()),
         "baseline_rmse_lit": float(np.sqrt(((y - tr["viirs_log"].mean())[y > np.log1p(1.0)] ** 2).mean()))
         if (y > np.log1p(1.0)).any() else float("nan")}
    (out / "metrics.json").write_text(json.dumps(m, indent=2), encoding="utf-8")
    figures(out, hist, va)

    small = "\n**Dry run: too few tiles for these scores to mean anything. It only shows that the code works.**\n" \
        if len(tr) < 5000 else ""
    (out / "report.md").write_text(f"""# Stage 1 report: nightlight pretraining
{small}
ResNet-18 (ImageNet weights, bands R G B NIR) predicts ln(1 + VIIRS radiance) of a 2.24 km Sentinel-2 tile, {C.SURVEY_YEAR}.

| | Model | Baseline (always predict the training mean) |
|---|---|---|
| Mean squared error | {m['model_loss']:.4f} | {m['baseline_mse']:.4f} |
| RMSE on lit tiles (> 1 nW/cm2/sr) | {m['model_rmse_lit']:.4f} | {m['baseline_rmse_lit']:.4f} |
| R2 | {m['model_r2']:.3f} | about 0 |
| Pearson r | {m['model_pearson']:.3f} | none |

- Training tiles: {m['train_tiles']}. Validation tiles: {m['val_tiles']}, of which {m['val_lit_tiles']} are lit.
- Best epoch: {m['best_epoch']} of {m['epochs_run']} run.
- Validation tiles come from whole 45 km blocks. The same tiles chose the best epoch, so these scores are slightly optimistic.
- This measures nightlight prediction, **not** wealth prediction. Wealth needs Stage 2 and the DHS files.

![Loss](fig_loss.png)
![Scatter](fig_scatter.png)
![Map](fig_map.png)
""", encoding="utf-8")
    print(json.dumps(m, indent=2))
    print(f"Report: {out / 'report.md'}")


if __name__ == "__main__":
    main()
