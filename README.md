# Nepal Wealth Mapping using CNN

Estimates **relative household wealth** in Nepal from satellite images, using transfer learning with a CNN (ResNet-18).
The target is the DHS 2022 wealth index (HV271). It is not an official poverty rate.

## How it works

1. **Stage 1, nightlights:** ResNet-18 with ImageNet weights learns to predict night-time brightness from 29,459
   Sentinel-2 tiles that cover Nepal. All layers are trained.
2. **Stage 2, wealth:** the Stage 1 network is fine-tuned to predict the mean wealth of 476 DHS survey clusters. The
   backbone is frozen for 50 epochs, then all layers train for 20 epochs. Elevation, migration rate and road distance are
   added as extra features.

## Results

Stage 1 reaches R² 0.794 on 4,802 validation tiles (nightlights, not wealth).

Stage 2 uses 5-fold cross-validation, with each district kept in one fold. Every score is for districts that were not used
in Stage 2 training of that model.

| Model | R² | RMSE | Pearson r |
|---|---|---|---|
| B1: linear regression on nightlights | 0.512 | 0.584 | 0.724 |
| B2: CNN from random weights | 0.576 | 0.545 | 0.769 |
| B3: Stage 1 CNN, images only | 0.745 | 0.422 | 0.864 |
| **M: B3 with the extra features** | **0.761** | **0.409** | **0.874** |

![Predicted against surveyed wealth for the four models](outputs/stage2/fig_scatter.png)

- **Transfer learning helps:** B3 beats B2 by 0.169 R² (95% interval +0.077 to +0.321).
- **The extra features have no proven gain:** M beats B3 by 0.016 R² (95% interval -0.008 to +0.046).

**Limits:** rural clusters are harder (R² 0.547, against 0.775 in urban clusters). The poorest places are predicted too rich
and the richest too poor. DHS shifts survey positions by up to 2 km (urban) or 5 km (rural, 1% up to 10 km), so some tiles do
not show the surveyed place. A ward-level map is not made yet.

## Where to look

| File | Content |
|---|---|
| `Nepal_Wealth_Mapping.ipynb` | All training code and results in one notebook |
| `src/train_stage1.py`, `src/train_stage2.py` | Training scripts of the two stages |
| `src/train_all.py` | Runs the training from start to finish |
| `ui/index.html` | Web interface, English and Nepali. Open it in a browser. Its wealth values are samples until a model is connected: see `ui/README.md` |
| `src/build_ui_data.py` | Makes `ui/data.js` and `ui/img/`, which the interface needs, from the downloaded map tiles, borders, night lights, roads and census |
| `docs/` | Documentation and explanations (PDF) |
| `outputs/` | Scores, reports and figures |

**No datasets or trained models are in this repository.** DHS does not allow its data to be shared. To run the code, get the
data yourself as described below.

## Setup (once)

```
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\earthengine.exe authenticate
```
Conda users can run `conda env create -f environment.yml` instead.
GPU training needs an NVIDIA driver that supports CUDA 12.6; otherwise PyTorch uses the CPU.

Then open `src/config.py` and set `GEE_PROJECT`.

## Data you must download yourself (put in `data/raw/`)

| Folder / file | Source | Notes |
|---|---|---|
| `NPGE82FL/` | dhsprogram.com, Nepal DHS 2022, GPS dataset | unzip whole folder |
| `NPHR82DT/` | dhsprogram.com, household recode (Stata) | contains `NPHR82FL.DTA` |
| `districts/npl_admin2.shp` | data.humdata.org/dataset/cod-ab-npl (77 districts) | name field `adm2_name` (set in config) |
| `nepal_osm_roads/gis_osm_roads_free_1.*` | download.geofabrik.de/asia/nepal.html | keep .shp .shx .dbf .prj .cpg |
| `census_2021/Hhld17_AbsentHousehold.csv` | censusresults.nsonepal.gov.np/downloads/census-dataset, Table 17 | use as downloaded |
| `wards/wards.shp` (optional) | official ward boundaries | set `WARD_NAME_FIELD` in s08 |

DHS files are licensed to your account. Never commit or share them (`.gitignore` blocks them).

## Train the CNN (from the project folder)

This repository includes the result reports, and `train_all.py` skips a stage that already has one. To train again, first
rename `outputs/stage1` and `outputs/stage2`.

```
.venv\Scripts\python.exe src\download_tiles.py grid
.venv\Scripts\python.exe src\check_tiles.py
.venv\Scripts\python.exe src\train_all.py
```

`train_all.py` trains Stage 1, downloads the cluster tiles, builds the DHS table and trains Stage 2. It took about 3 hours on
an RTX 3050 Laptop GPU (4 GB). If it stops, run it again: it continues from the last saved point.
The notebook needs the tiles and the trained models, so run it after this.

# Older method: tables instead of images

The scripts `s00` to `s09` are a separate method. They summarise Earth Engine layers around each DHS cluster and use ridge
regression and gradient boosting, not a CNN. Their model names (B1, B2, ...) do not mean the same as those above.
The CNN also uses `s01`, `s03`, `s04`, `s05` and parts of `s06`.

## Run order (from inside `src/`)

| Step | Command | Time | Output |
|---|---|---|---|
| 0 | `python s00_check_gee.py` | 1 min | checks every GEE layer on 3 towns |
| 1 | `python s01_dhs_clusters.py` | 1 min | `clusters.csv` (476 clusters, weighted mean HV271) |
| 2 | `python s02_gee_features.py` | 10-30 min | VIIRS, terrain, Sentinel-2, AlphaEarth embeddings, buildings, population |
| 3 | `python s03_roads.py` | 2 min | distance to nearest paved road |
| 4 | `python s04_migration.py` | 1 min | district migration proxy |
| 5 | `python s05_build_table.py` | 1 min | `training_table.csv` |
| 6 | `python s06_train_eval.py` | 2-5 min | metrics, ablation, subgroups, final model |
| 7 | `python s07_grid_export.py` | 1-4 h (GEE) | 1 km grid features -> Drive `ndip_grid/` -> copy to `data/raw/grid/` |
| 8 | `python s08_grid_predict.py` | 5 min | grid + district (+ ward) predictions |
| 9 | `python s09_web_map.py` | 1 min | `web/index.html` interactive map |

Start step 7 as soon as step 6 works: it is the slowest.

## Model ladder (same district-grouped 5 folds for every model)

| ID | Model | Features |
|---|---|---|
| B0 | Province x urban/rural mean | none |
| B1 | Linear regression | log nightlights |
| B2 | Gradient boosting | nightlights, Sentinel-2 bands/indices, buildings, population, roads, terrain |
| B3 | Ridge | AlphaEarth 64-d embeddings |
| M1 | Ridge + gradient boosting blend | all of the above + migration proxy |
| A_* | Ablations of M1 | without migration / nightlights / embeddings; image-only; structured-only |

Metrics: R2, RMSE, MAE, Pearson r, Spearman, quintile and adjacent-quintile accuracy,
poor/non-poor (bottom 40%) accuracy, balanced accuracy and MCC. Thresholds come from
training folds only. Ablation deltas carry 95% bootstrap intervals.
