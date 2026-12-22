# Stage 1 report: nightlight pretraining

ResNet-18 (ImageNet weights, bands R G B NIR) predicts ln(1 + VIIRS radiance) of a 2.24 km Sentinel-2 tile, 2022.

| | Model | Baseline (always predict the training mean) |
|---|---|---|
| Mean squared error | 0.0048 | 0.0241 |
| RMSE on lit tiles (> 1 nW/cm2/sr) | 0.2830 | 0.7086 |
| R2 | 0.794 | about 0 |
| Pearson r | 0.904 | none |

- Training tiles: 24657. Validation tiles: 4802, of which 164 are lit.
- Best epoch: 7 of 12 run.
- Validation tiles come from whole 45 km blocks. The same tiles chose the best epoch, so these scores are slightly optimistic.
- This measures nightlight prediction, **not** wealth prediction. Wealth needs Stage 2 and the DHS files.

![Loss](fig_loss.png)
![Scatter](fig_scatter.png)
![Map](fig_map.png)
