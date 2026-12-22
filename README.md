# Nepal Development Intelligence Platform (NDIP)

Remittance-aware, ward/district-level **relative asset-wealth** mapping for Nepal
(DHS 2022 HV271 proxy, not an official poverty rate).

The pipeline summarises Earth Engine layers over buffers around each DHS cluster.
It does not export image tiles, so the full pipeline runs in hours, not days.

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
