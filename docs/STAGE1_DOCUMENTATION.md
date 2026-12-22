# Stage 1 documentation: nightlight model

This document covers the satellite tiles and the first of the two CNN training stages in the project report.
Measured results are not copied here. They are in `outputs/stage1/report.md`, which is written when training ends.

## Purpose

There are few DHS survey clusters (476), which is too few to train a CNN from the start. Stage 1 first teaches the
network to predict night-time light brightness from daytime satellite images, using tiles from all of Nepal.
Stage 2 then reuses the trained network to predict the DHS wealth index.

## Data

| Item | Value |
|---|---|
| Tiles | 29,459, non-overlapping, with centres inside Nepal |
| Tile size | 224 x 224 pixels at 10 m (2.24 km x 2.24 km) |
| Source | Sentinel-2, 2022 median image, scenes under 20 % cloud, clouds masked with the SCL band |
| Bands | B4 (red), B3 (green), B2 (blue), B8 (near infrared) |
| Format | GeoTIFF, uint16, reflectance x 10,000, EPSG:32645 |
| Label | ln(1 + mean VIIRS night-time radiance) of the tile |
| Location | `data/raw/tiles/grid/*.tif`, labels in `labels.csv` |

### Data quality

Every pixel of every tile was read with `src/check_tiles.py`. The result for each tile is in `outputs/tile_check.csv`.

| Check | Tiles |
|---|---|
| Corrupt or wrong format | 0 |
| Constant band | 0 |
| Missing nightlight label | 0 |
| More than 10 % empty pixels | 8 |
| More than 50 % snow or very bright | 2,983 |

Snow is kept, because high mountain areas are part of Nepal. This should be stated in the methodology chapter.

Only 4.9 % of tiles have a mean radiance above 1. Most of Nepal is dark at night, so a model that always predicts
"dark" already gets a low error. For this reason the report compares the model with a baseline that always predicts
the mean, and gives a separate error for lit tiles.

## Model and training

| Setting | Value |
|---|---|
| Network | ResNet-18, ImageNet weights, first layer changed to 4 input bands, one output |
| Loss | Mean squared error |
| Optimiser | Adam, learning rate 0.0001 |
| Batch size | 32 |
| Epochs | At most 40. Stops early after 5 epochs without a better validation loss |
| Augmentation | Random flips and 90 degree rotations (8 variants) |
| Training / validation | 24,657 / 4,802 tiles |
| Split | By 45 km blocks, so neighbouring tiles do not appear on both sides |

Early stopping means that the run can end before epoch 40. The best epoch is the one that is kept.

The validation tiles choose the best epoch, so the reported validation scores are slightly optimistic. There is no
separate test set in Stage 1. The project's main test is the district-grouped cross-validation in Stage 2.

## How to run

`Ctrl+Shift+B` in VS Code trains the whole model, starting with Stage 1 (see `STAGE2_DOCUMENTATION.md`).
To run only Stage 1, use this in a terminal in the project folder:

```powershell
.venv\Scripts\python.exe src\run_stage1.py
```

- **Stop:** `Ctrl+C`.
- **Continue:** run the same command again. It continues from the last completed epoch.
- **Start again from epoch 1:** first move or rename the `outputs/stage1` folder.

### Reading the live output

```text
epoch 1 batch 200/771 loss 0.0579 89 tiles/s 65 C 3 min left in epoch
```

`loss` is the average training error so far in this epoch; lower is better. `65 C` is the GPU temperature.
At the end of each epoch there is one summary line. `val_loss` matters most, because it uses tiles the model did not
train on. `val_r2` of 0 is no better than predicting the mean, and 1 is perfect.

### Heat protection

This laptop's GPU reached 94 C in earlier runs. Training now reads the temperature every 10 batches, pauses at 85 C
and continues at 72 C. A pause in the output is therefore normal. The pauses do not change the result.
The limits are `HOT_C` and `COOL_C` in `src/train_stage1.py`.

## Saved files (`outputs/stage1/`)

| File | Content |
|---|---|
| `training.log` | Everything printed, with start times |
| `history.csv` | Losses and scores of each epoch |
| `best.pt` | Model of the best epoch, used by Stage 2 |
| `last.pt` | Last completed epoch, used to continue |
| `tiles.csv` | Which tiles are training and which are validation |
| `report.md`, `metrics.json` | Final results and the comparison with the baseline |
| `predictions.csv` | Prediction for each validation tile |
| `fig_loss.png`, `fig_scatter.png`, `fig_map.png` | Figures for the report |

## Code

| File | Task |
|---|---|
| `src/download_tiles.py` | Downloads tiles and labels from Google Earth Engine |
| `src/check_tiles.py` | Checks every tile |
| `src/train_stage1.py` | Trains the network |
| `src/report_stage1.py` | Writes the results and figures |
| `src/run_stage1.py` | Runs training and then the report, and saves the log |

## Not done yet

- **The ward wealth map.** It needs a ward boundary file and one tile for each ward.

Stage 2 (wealth prediction) is finished. See `STAGE2_DOCUMENTATION.md`.
