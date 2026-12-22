# Whole-model training and Stage 2 documentation

## One command for everything

In VS Code press `Ctrl+Shift+B`, or run this from the project folder:

```powershell
.venv\Scripts\python.exe src\train_all.py
```

It does these steps in order:

1. Stage 1 training and report (see `STAGE1_DOCUMENTATION.md`)
2. Download one satellite tile for each DHS cluster
3. Build the DHS cluster table with migration rate and road distance
4. Stage 2 training, comparison models and report

Finished steps are skipped. A failed step is tried up to 5 times, and training continues from the last saved point.
If Stage 1 is already training in another window, the script waits for it. It is safe to run it again at any time.
Everything printed is saved to `outputs/train_all.log`.

### Notebook

`Nepal_Wealth_Mapping.ipynb` in the project folder contains the full training code of both stages, and the results. It trains
Stage 1 on a small sample and fine-tunes one Stage 2 fold live. Switches in part 1 turn on the full training. It saves to
`outputs/notebook/`, never over the real results. If you change the method in `src/`, change the notebook too. In VS Code it needs the Python and Jupyter extensions, with `.venv` chosen as the kernel.

### DHS files

Stage 2 needs these files from the DHS Program. Without them the script stops after Stage 1 and says so.

- `data/raw/NPGE82FL/NPGE82FL.shp` (with its `.shx`, `.dbf` and `.prj` files)
- `data/raw/NPHR82DT/NPHR82FL.DTA`

## Stage 2 method

Stage 2 predicts the mean DHS wealth score of a cluster from its satellite tile and three other features: elevation
(mean within 2 km), overseas migration rate of the district, and distance to the nearest paved road.

| Setting | Value |
|---|---|
| Input | 512 CNN features + 3 auxiliary features |
| Head | Fully connected 256, ReLU, dropout 0.3, fully connected 1 |
| Phase A | Stage 1 backbone frozen, 50 epochs, Adam, learning rate 0.0001 |
| Phase B | Whole network, 20 epochs, Adam, learning rate 0.00001 |
| Batch size | 32 |
| Validation | 5 folds. All clusters of a district are in the same fold |

### Models compared

| Name | Description |
|---|---|
| B1 | Linear regression on log nightlight radiance |
| B2 | ResNet-18 with random starting weights, trained on wealth only (70 epochs, learning rate 0.0001) |
| B3 | Stage 1 backbone, without the auxiliary features |
| M | Full model |

M minus B3 shows the effect of all three auxiliary features together, not of migration alone.

### Choices the project report does not specify, or that differ from it

- **Scaling:** wealth and auxiliary features are scaled with the training folds only. The report scales wealth over all
  clusters, which lets a little test information into training. The methodology chapter should state the method used here.
- **Batch normalisation:** in B3 and M it keeps the statistics learned in Stage 1, because there are few clusters.
- **B2 epochs and learning rate:** the report gives none, so the values above were chosen to match the 70 epochs of M.

## Results (22 December 2026)

476 DHS clusters in 75 districts. Every score is for clusters whose district was not used in Stage 2 training of that
model. Stage 1 did see nightlight tiles from the whole country, but never any wealth values.

| Model | R² | RMSE | MAE | Pearson r | Spearman |
|---|---|---|---|---|---|
| B1 | 0.512 | 0.584 | 0.474 | 0.724 | 0.801 |
| B2 | 0.576 | 0.545 | 0.394 | 0.769 | 0.773 |
| B3 | 0.745 | 0.422 | 0.334 | 0.864 | 0.831 |
| M | 0.761 | 0.409 | 0.319 | 0.874 | 0.849 |

R² of M in the five folds: 0.861, 0.592, 0.659, 0.773, 0.743.

### Is each difference real?

The intervals below resample whole districts (4,000 times), because clusters of one district are alike. The interval in
`report.md` resamples single clusters, so it is narrower.

| Comparison | R² gain | 95% interval | Meaning |
|---|---|---|---|
| B3 over B2 | +0.169 | +0.077 to +0.321 | Transfer learning helps |
| M over B1 | +0.249 | +0.195 to +0.310 | The full model beats nightlights alone |
| M over B3 | +0.016 | -0.008 to +0.046 | No proven gain from the auxiliary features |

### Limits

- **Rural areas are harder.** R² of M is 0.547 in rural clusters and 0.775 in urban clusters. Part of the overall score
  comes from telling towns from villages.
- **Extremes are pulled to the middle.** The poorest fifth is predicted 0.37 too rich on average, and the richest fifth
  0.24 too poor.
- **One extreme error.** For one high mountain cluster, B2 predicts about 4 units too low and M about 1.1 too low. Its
  tile is the brightest of all 476, probably snow or bare ground, so it is unlike the training tiles. Expect similar errors
  on high mountain wards. Without this cluster B2 has R² 0.622, and the gain of B3 over B2 stays clear (interval +0.067 to
  +0.195). The reported scores include it.
- **Moved GPS points.** DHS moves urban points by up to 2 km and rural points by up to 5 km (1% of them up to 10 km). Tiles
  are 2.24 km wide, so some tiles do not show the surveyed village, and road distances are approximate.

## Saved files (`outputs/stage2/`)

| File | Content |
|---|---|
| `report.md`, `metrics.csv` | Scores of the four models |
| `predictions.csv` | Prediction for each cluster, made without its own district |
| `folds.csv` | Fold of each cluster |
| `folds_done.json` | Finished folds, used to continue |
| `fig_scatter.png` | Predicted against surveyed wealth |
| `final.pt` | M trained on all clusters, for the ward map |

## Not done yet

- The ward map is not written. It needs a ward boundary file and one tile for each of the 6,743 wards.
