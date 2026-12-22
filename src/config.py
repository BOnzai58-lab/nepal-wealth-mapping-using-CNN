"""Shared settings. Edit GEE_PROJECT and the raw-data paths, nothing else."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
PROC = ROOT / "data" / "processed"
OUT = ROOT / "outputs"

GEE_PROJECT = "1063003569655"   # e.g. the project you used for earthengine authenticate

# DHS files (re-download from dhsprogram.com, unzip into data/raw/)
DHS_GPS_SHP = RAW / "NPGE82FL" / "NPGE82FL.shp"
DHS_HR_DTA = RAW / "NPHR82DT" / "NPHR82FL.DTA"

# Optional district polygons, only needed if the household file has no district code.
# HDX COD-AB Nepal, 77 districts: https://data.humdata.org/dataset/cod-ab-npl (geoBoundaries has only the old 75)
DISTRICTS_SHP = RAW / "districts" / "npl_admin2.shp"
DISTRICT_NAME_FIELD = "adm2_name"

ROADS_SHP = RAW / "nepal_osm_roads" / "gis_osm_roads_free_1.shp"
MIGRATION_CSV = RAW / "census_2021" / "Hhld17_AbsentHousehold.csv"   # Census 2021 Table 17, see README

SURVEY_YEAR = 2022
# DHS displacement: urban up to 2 km, rural up to 5 km (1% of rural up to 10 km)
BUFFER_M = {"U": 2000, "R": 5000}
SEED = 42
N_FOLDS = 5

PROC.mkdir(parents=True, exist_ok=True)
OUT.mkdir(parents=True, exist_ok=True)
