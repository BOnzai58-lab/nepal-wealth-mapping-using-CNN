"""Stage 1 (report section 3.2.2): ResNet-18 learns to predict ln(1 + VIIRS radiance) from a tile.

    python train_stage1.py                    # full training, early stopping on validation loss
    python train_stage1.py --resume           # continue after an interruption
    python train_stage1.py --batch 16         # if the 4 GB GPU runs out of memory

Settings from the report: ImageNet weights, 4 input channels (R G B NIR), MSE loss, Adam 1e-4, batch 32.
Validation tiles come from whole 45 km blocks, so a validation tile is rarely next to a training tile.

Writes to outputs/stage1/: best.pt (used by Stage 2), last.pt (for --resume), history.csv,
tiles.csv (tiles used and their split). Then run report_stage1.py for figures and a report.
"""
import argparse
import os
import subprocess
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd
import rasterio
import torch
from torch import nn
from torchvision.models import ResNet18_Weights, resnet18

import config as C

TILES = C.RAW / "tiles" / "grid"
SAVE = C.OUT / "stage1"
BLOCK_M = 44800         # 20 tiles
VAL_FRACTION = 0.15
HOT_C, COOL_C = 85, 72  # pause at HOT_C, continue at COOL_C (the GPU's own target limit is 87)


def load_index() -> pd.DataFrame:
    df = pd.read_csv(TILES / "labels.csv").dropna(subset=["viirs_log"]).drop_duplicates("tile_id")
    have = {p.stem for p in TILES.glob("*.tif")}
    df = df[df["tile_id"].isin(have)].sort_values("tile_id").reset_index(drop=True)
    block = (df["x_min"] // BLOCK_M).astype(str) + "_" + (df["y_max"] // BLOCK_M).astype(str)
    names = np.sort(block.unique())
    np.random.default_rng(C.SEED).shuffle(names)
    df["val"] = block.isin(names[:max(1, round(len(names) * VAL_FRACTION))])
    return df


def read_tile(tile_id: str) -> np.ndarray:
    with rasterio.open(TILES / f"{tile_id}.tif") as r:
        return r.read().astype("float32") / 10000


class Tiles:
    """NumPy only: PyTorch 2.14 on Python 3.15 crashes when Python threads use it."""
    def __init__(self, df, mean, std, augment, seed=C.SEED):
        self.ids, self.y = df["tile_id"].tolist(), df["viirs_log"].to_numpy("float32")
        self.mean, self.std, self.augment = mean.reshape(4, 1, 1), std.reshape(4, 1, 1), augment
        self.rng = np.random.default_rng(seed)

    def __len__(self):
        return len(self.ids)

    def load(self, idx, turns):
        x = np.stack([read_tile(self.ids[i]) for i in idx])
        x = (x - self.mean) / self.std
        for j, t in enumerate(turns):       # a tile has no "up": use all 8 flips and quarter turns
            r = np.rot90(x[j], t % 4, (1, 2))
            x[j] = (r[:, :, ::-1] if t >= 4 else r).copy()
        return x, self.y[idx]


def gpu_temp() -> float:
    out = subprocess.check_output(["nvidia-smi", "--query-gpu=temperature.gpu", "--format=csv,noheader,nounits"])
    return float(out)


def cool_down():
    """Pause while the GPU is hot: this laptop reached 94 C within two minutes of steady training."""
    if torch.cuda.is_available() and gpu_temp() >= HOT_C:
        while gpu_temp() > COOL_C:
            time.sleep(3)


def batches(data: Tiles, size: int, pool: ThreadPoolExecutor, threads: int, shuffle: bool = False):
    """Yield (x, y) tensors; threads read a few batches ahead."""
    for i, b in enumerate(_batches(data, size, pool, threads, shuffle)):
        if i % 10 == 0:
            cool_down()
        yield b


def _batches(data, size, pool, threads, shuffle):
    n = len(data)
    order = data.rng.permutation(n) if shuffle else np.arange(n)
    turns = data.rng.integers(0, 8, n) if data.augment else np.zeros(n, int)
    waiting = deque()
    for k in range(0, n, size):
        waiting.append(pool.submit(data.load, order[k:k + size], turns[k:k + size]))
        if len(waiting) > 2 * threads:
            yield tuple(map(torch.from_numpy, waiting.popleft().result()))
    while waiting:
        yield tuple(map(torch.from_numpy, waiting.popleft().result()))


def make_model(pretrained: bool = True) -> nn.Module:
    """ResNet-18 with 4 input channels and one output. NIR starts from the mean RGB filter."""
    m = resnet18(weights=ResNet18_Weights.IMAGENET1K_V1 if pretrained else None)
    rgb = m.conv1.weight.data
    m.conv1 = nn.Conv2d(4, 64, 7, stride=2, padding=3, bias=False)
    if pretrained:              # x 3/4 keeps the activations at the size the next layers expect
        m.conv1.weight.data = torch.cat([rgb, rgb.mean(1, keepdim=True)], 1) * 0.75
    m.fc = nn.Linear(512, 1)
    return m


def scores(y, p) -> dict:
    err = p - y
    lit = y > np.log1p(1.0)     # tiles brighter than 1 nW/cm2/sr: most of Nepal is dark
    return {"loss": float((err ** 2).mean()), "r2": float(1 - (err ** 2).sum() / ((y - y.mean()) ** 2).sum()),
            "pearson": float(np.corrcoef(y, p)[0, 1]),
            "rmse_lit": float(np.sqrt((err[lit] ** 2).mean())) if lit.any() else float("nan")}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--epochs", type=int, default=40, help="maximum; early stopping usually ends sooner")
    ap.add_argument("--patience", type=int, default=5)
    ap.add_argument("--batch", type=int, default=32)
    ap.add_argument("--lr", type=float, default=1e-4)
    ap.add_argument("--workers", type=int, default=6, help="loading threads")
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--out", default=str(SAVE), help="output folder")
    a = ap.parse_args()
    out = type(SAVE)(a.out)
    out.mkdir(parents=True, exist_ok=True)

    torch.manual_seed(C.SEED)
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    if a.resume:                # same tiles and same split as before, even if more have arrived
        df = pd.read_csv(out / "tiles.csv")
    else:
        df = load_index()
        df.to_csv(out / "tiles.csv", index=False)
    tr, va = df[~df["val"]], df[df["val"]]
    print(f"{len(tr)} training tiles, {len(va)} validation tiles, device {dev}", flush=True)

    model = make_model(pretrained=not a.resume).to(dev)
    opt = torch.optim.Adam(model.parameters(), a.lr)
    scaler = torch.amp.GradScaler(dev, enabled=dev == "cuda")
    start, best, stale, history = 0, float("inf"), 0, []
    if a.resume:
        s = torch.load(out / "last.pt", map_location=dev)
        model.load_state_dict(s["model"]); opt.load_state_dict(s["opt"]); scaler.load_state_dict(s["scaler"])
        start, best, stale, history = s["epoch"], s["best"], s["stale"], s["history"]
        mean, std = s["mean"].numpy(force=True), s["std"].numpy(force=True)
    else:                       # band statistics from training tiles only
        x = np.stack([read_tile(t) for t in tr["tile_id"].sample(min(500, len(tr)), random_state=C.SEED)])
        mean, std = x.mean((0, 2, 3)), x.std((0, 2, 3))

    pool = ThreadPoolExecutor(a.workers)
    train_set, val_set = Tiles(tr, mean, std, True, C.SEED + start), Tiles(va, mean, std, False)
    n_batches = len(range(0, len(tr), a.batch))

    for epoch in range(start + 1, a.epochs + 1):
        if stale >= a.patience:
            break
        t0, total, seen = time.time(), 0.0, 0
        model.train()
        for i, (x, y) in enumerate(batches(train_set, a.batch, pool, a.workers, shuffle=True), 1):
            x, y = x.to(dev, non_blocking=True), y.to(dev, non_blocking=True)
            opt.zero_grad()
            with torch.autocast(dev, enabled=dev == "cuda"):
                loss = nn.functional.mse_loss(model(x).squeeze(1), y)
            scaler.scale(loss).backward()
            scaler.step(opt)
            scaler.update()
            total += loss.item() * len(y); seen += len(y)
            if i % 20 == 0:
                speed = seen / (time.time() - t0)
                print(f"  epoch {epoch} batch {i}/{n_batches} loss {total / seen:.4f} {speed:.0f} tiles/s"
                      f"{f' {gpu_temp():.0f} C' if dev == 'cuda' else ''}"
                      f" {(len(tr) - seen) / speed / 60:.0f} min left in epoch", flush=True)
        model.eval()
        ys, ps = [], []
        with torch.no_grad(), torch.autocast(dev, enabled=dev == "cuda"):
            for x, y in batches(val_set, a.batch, pool, a.workers):
                ps.append(model(x.to(dev)).squeeze(1).float().cpu()); ys.append(y)
        s = scores(torch.cat(ys).numpy(), torch.cat(ps).numpy())

        history.append({"epoch": epoch, "train_loss": total / seen, **{f"val_{k}": v for k, v in s.items()},
                        "seconds": round(time.time() - t0)})
        print(" ".join(f"{k}={v:.4g}" for k, v in history[-1].items()), flush=True)
        pd.DataFrame(history).to_csv(out / "history.csv", index=False)
        improved = s["loss"] < best
        best, stale = (s["loss"], 0) if improved else (best, stale + 1)
        state = {"model": model.state_dict(), "mean": torch.from_numpy(mean), "std": torch.from_numpy(std), "epoch": epoch, "val": s}
        if improved:
            torch.save(state, out / "best.pt")
        torch.save({**state, "opt": opt.state_dict(), "scaler": scaler.state_dict(), "best": best,
                    "stale": stale, "history": history}, out / "last.pt")
    print(f"Finished. Best validation loss {best:.4f} -> {out / 'best.pt'}", flush=True)
    os._exit(0)     # everything is saved; PyTorch 2.14 on Python 3.15 crashes in normal shutdown after GPU training


if __name__ == "__main__":
    main()
