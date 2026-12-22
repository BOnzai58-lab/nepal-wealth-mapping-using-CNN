# Stage 2 results

476 DHS clusters, 75 districts, district-grouped 5-fold cross-validation.

| Model | R2 | RMSE | MAE | Pearson r | Spearman |
|---|---|---|---|---|---|
| B1 | 0.512 | 0.584 | 0.474 | 0.724 | 0.801 |
| B2 | 0.576 | 0.545 | 0.394 | 0.769 | 0.773 |
| B3 | 0.745 | 0.422 | 0.334 | 0.864 | 0.831 |
| M | 0.761 | 0.409 | 0.319 | 0.874 | 0.849 |

R2 gain of M over B3 (auxiliary features): +0.016. 95% bootstrap interval: -0.002 to +0.036.

Every prediction is for a cluster whose district was not used in training that model.
