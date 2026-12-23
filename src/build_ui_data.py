"""Data for the web interface in ui/ -> ui/data.js

    .venv\\Scripts\\python.exe src/build_ui_data.py      # about a minute, no model and no DHS data needed

Real values per municipality, district and province: night lights, elevation, distance to a paved road, and households
with someone abroad. The wealth values are MADE UP (sample_wealth) and only show how the interface works.
To connect a model, see ui/README.md. Nothing here has to change.
"""
import json
import re

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from PIL import Image

import config as C
from download_tiles import CRS, SIZE
from s03_roads import PAVED
from s04_migration import norm

OUT = C.ROOT / "ui" / "data.js"
MAP_CRS = "+proj=tmerc +lat_0=28 +lon_0=84 +datum=WGS84"      # centred on Nepal, so the country is not tilted
UNIT = 100                                                  # metres per drawing unit
KINDS = {"1": "metro", "2": "submetro", "3": "muni", "4": "rural", "5": "park"}
SPELLING = {"melanchi": "melamchi", "manangngisyang": "ngisyang"}      # census: map
NEPALI = dict(p.split(":") for p in """
Koshi:कोशी|Madhesh:मधेश|Bagmati:बागमती|Gandaki:गण्डकी|Lumbini:लुम्बिनी|Karnali:कर्णाली|Sudur Paschim:सुदूरपश्चिम|
Taplejung:ताप्लेजुङ|Panchthar:पाँचथर|Ilam:इलाम|Jhapa:झापा|Morang:मोरङ|Sunsari:सुनसरी|Dhankuta:धनकुटा|Terhathum:तेह्रथुम|
Sankhuwasabha:सङ्खुवासभा|Bhojpur:भोजपुर|Solukhumbu:सोलुखुम्बु|Khotang:खोटाङ|Okhaldhunga:ओखलढुङ्गा|Udayapur:उदयपुर|
Saptari:सप्तरी|Siraha:सिराहा|Dhanusa:धनुषा|Mahottari:महोत्तरी|Sarlahi:सर्लाही|Rautahat:रौतहट|Bara:बारा|Parsa:पर्सा|
Sindhuli:सिन्धुली|Ramechhap:रामेछाप|Dolakha:दोलखा|Sindhupalchok:सिन्धुपाल्चोक|Kavrepalanchok:काभ्रेपलाञ्चोक|
Lalitpur:ललितपुर|Bhaktapur:भक्तपुर|Kathmandu:काठमाडौँ|Nuwakot:नुवाकोट|Rasuwa:रसुवा|Dhading:धादिङ|Makwanpur:मकवानपुर|
Chitawan:चितवन|Gorkha:गोरखा|Lamjung:लमजुङ|Manang:मनाङ|Kaski:कास्की|Tanahu:तनहुँ|Syangja:स्याङ्जा|Parbat:पर्वत|
Baglung:बागलुङ|Myagdi:म्याग्दी|Mustang:मुस्ताङ|Nawalparasi East:नवलपरासी (बर्दघाट सुस्ता पूर्व)|Palpa:पाल्पा|
Nawalparasi West:नवलपरासी (बर्दघाट सुस्ता पश्चिम)|Rupandehi:रुपन्देही|Kapilbastu:कपिलवस्तु|Arghakhanchi:अर्घाखाँची|
Gulmi:गुल्मी|Rukum East:रुकुम (पूर्वी भाग)|Rolpa:रोल्पा|Pyuthan:प्युठान|Dang:दाङ|Banke:बाँके|Bardiya:बर्दिया|
Rukum West:रुकुम (पश्चिम भाग)|Salyan:सल्यान|Surkhet:सुर्खेत|Jajarkot:जाजरकोट|Dailekh:दैलेख|Dolpa:डोल्पा|Jumla:जुम्ला|
Kalikot:कालिकोट|Mugu:मुगु|Humla:हुम्ला|Bajhang:बझाङ|Bajura:बाजुरा|Achham:अछाम|Doti:डोटी|Kailali:कैलाली|
Kanchanpur:कञ्चनपुर|Dadeldhura:डडेलधुरा|Baitadi:बैतडी|Darchula:दार्चुला""".replace("\n", "").split("|"))


def unit_key(name: str) -> str:
    """'Pokhara Metropolitian City' -> 'pokhara' (the census file spells it this way)."""
    name = re.sub(r"(sub[\s-]*)?metropolit\w* city|municipality|gaunpalika", "", str(name).lower())
    key = re.sub(r"[^a-z0-9]", "", name)
    return SPELLING.get(key, key)


def municipalities() -> gpd.GeoDataFrame:
    """Borders and type of each unit, with households and households that have someone abroad (Census 2021)."""
    u = gpd.read_file(C.DISTRICTS_SHP.with_name("npl_admin3.shp"))
    u["kind"] = u["adm3_srcid"].str[-3].map(KINDS)
    census = pd.read_csv(C.MIGRATION_CSV)
    census = census[census["gapa"] > 0]
    census["key"] = [f"{norm(d)}/{unit_key(n)}" for d, n in zip(census["dname"], census["gapaname"])]
    u["key"] = [None if k == "park" else f"{norm(d)}/{unit_key(n)}" for k, d, n in zip(u["kind"], u["adm2_name"], u["adm3_name"])]
    u = u.merge(census[["key", "TotHhld", "absntHhld"]], on="key", how="left")
    assert len(u) == 775 and u["TotHhld"].notna().sum() == len(census) == 753, "census and map municipalities do not match"
    return u[["adm3_pcode", "adm3_name", "adm2_pcode", "adm2_name", "adm1_pcode", "adm1_name", "kind", "TotHhld", "absntHhld", "geometry"]]


def tiles(u: gpd.GeoDataFrame) -> pd.DataFrame:
    """Night lights, elevation and road distance of every map tile, with the municipality it lies in."""
    t = pd.read_csv(C.RAW / "tiles" / "grid" / "labels.csv").drop_duplicates("tile_id")
    t = gpd.GeoDataFrame(t, geometry=gpd.points_from_xy(t["x_min"] + SIZE / 2, t["y_max"] - SIZE / 2), crs=CRS)
    roads = gpd.read_file(C.ROADS_SHP, columns=["fclass", "geometry"])
    roads = roads.loc[roads["fclass"].isin(PAVED), ["geometry"]].to_crs(CRS)
    near = gpd.sjoin_nearest(t[["geometry"]], roads, distance_col="road")["road"]
    t["road"] = near.groupby(level=0).min() / 1000
    u = u[["adm3_pcode", "geometry"]].to_crs(CRS)
    inside = gpd.sjoin(t, u, predicate="within")
    small = u[~u["adm3_pcode"].isin(inside["adm3_pcode"])]      # smaller than a tile: give it the nearest one
    nearest = gpd.sjoin_nearest(small.set_geometry(small.representative_point()), t)
    return pd.concat([inside, nearest])[["adm3_pcode", "viirs_mean", "elev_2km", "road"]]


def sample_wealth(u: gpd.GeoDataFrame) -> pd.Series:
    """Made-up values: smooth waves over the map plus noise. They say nothing about any real place."""
    p = u.to_crs(MAP_CRS).representative_point()
    x, y = p.x / 1e5, p.y / 1e5
    v = np.sin(1.7 * x + 0.6) + np.cos(2.9 * y - 1.1 * x) + np.random.default_rng(C.SEED).normal(0, 0.45, len(u))
    return ((v - v.mean()) / v.std() * 0.8).where(u["kind"] != "park")


def svg_path(shape) -> str:
    """Outline in whole drawing units, as relative moves to keep the file small."""
    out = []
    for poly in getattr(shape, "geoms", [shape]):
        for ring in (poly.exterior, *poly.interiors):
            p = np.round(np.array(ring.coords)[:-1] / [UNIT, -UNIT]).astype(int)
            step = np.diff(p, axis=0)
            step = step[step.any(axis=1)]
            if len(step) > 1:
                out.append(f"M{p[0][0]} {p[0][1]}l" + " ".join(f"{a} {b}" for a, b in step) + "z")
    return "".join(out)


def rows(u: gpd.GeoDataFrame, t: pd.DataFrame, code: str, name: str, parent: str | None) -> list[dict]:
    lived = u[u["kind"] != "park"]
    shapes = u.dissolve(code)
    land = t.merge(u[["adm3_pcode", code]].rename(columns={code: "unit"}) if code != "adm3_pcode" else u[["adm3_pcode"]].assign(unit=u["adm3_pcode"]), on="adm3_pcode")
    if code != "adm3_pcode":
        land = land[land["adm3_pcode"].isin(lived["adm3_pcode"])]
    land = land.groupby("unit")[["viirs_mean", "elev_2km", "road"]].mean()
    out = []
    for c, s in shapes.iterrows():
        part = lived[lived[code] == c] if code != "adm3_pcode" else u[u[code] == c]
        homes = part["TotHhld"].sum()
        point = s.geometry.representative_point()
        r = {"id": c, "name": s[name], "ne": NEPALI.get(s[name]) if code != "adm3_pcode" else None,
             "up": s[parent] if parent else None, "kind": s["kind"] if code == "adm3_pcode" else None,
             "at": [round(point.x / UNIT), round(-point.y / UNIT)], "d": svg_path(s.geometry),
             "homes": int(homes) or None,
             "wealth": round(float((part["wealth"] * part["TotHhld"]).sum() / homes), 2) if homes else None,
             "lights": round(float(land.loc[c, "viirs_mean"]), 2), "elev": round(float(land.loc[c, "elev_2km"])),
             "road": round(float(land.loc[c, "road"]), 1),
             "abroad": round(float(part["absntHhld"].sum() / homes * 100), 1) if homes else None}
        out.append({k: v for k, v in r.items() if v is not None})
    return out


def pictures():
    """Three Sentinel-2 map tiles for the 'How it works' page. They are grid tiles, not survey places."""
    t = pd.read_csv(C.RAW / "tiles" / "grid" / "labels.csv")
    for name, lat, lon in (("town", 27.705, 85.32), ("farm", 26.80, 85.95), ("hill", 28.60, 83.88)):
        tile = t.loc[((t["lat"] - lat) ** 2 + (t["lon"] - lon) ** 2).idxmin(), "tile_id"]
        with rasterio.open(C.RAW / "tiles" / "grid" / f"{tile}.tif") as r:
            rgb = r.read([1, 2, 3]).astype(float)
        lo, hi = np.percentile(rgb, [1, 99])
        path = OUT.parent / "img" / f"{name}.jpg"
        path.parent.mkdir(exist_ok=True)
        Image.fromarray((np.clip((rgb - lo) / (hi - lo), 0, 1) ** 0.8 * 255).astype("uint8").transpose(1, 2, 0)).save(path, quality=88)


def main():
    pictures()
    u = municipalities()
    t = tiles(u)
    u["wealth"] = sample_wealth(u)
    u = u.to_crs(MAP_CRS)
    u["geometry"] = u.geometry.simplify_coverage(250)       # keeps shared borders closed
    data = {"provinces": rows(u, t, "adm1_pcode", "adm1_name", None),
            "districts": rows(u, t, "adm2_pcode", "adm2_name", "adm1_pcode"),
            "munis": rows(u, t, "adm3_pcode", "adm3_name", "adm2_pcode")}
    assert [len(data[k]) for k in ("provinces", "districts", "munis")] == [7, 77, 775]
    assert all("ne" in r for k in ("provinces", "districts") for r in data[k]), "a Nepali name is missing"
    assert all(np.isfinite([r["lights"], r["elev"], r["road"]]).all() for k in ("districts", "munis") for r in data[k])
    # Census total row: 1,555,961 of 6,660,841 households have someone abroad.
    assert sum(r.get("homes", 0) for r in data["munis"]) == 6660841
    OUT.write_text("const DATA = " + json.dumps(data, ensure_ascii=False, separators=(",", ":")) + ";\n", encoding="utf-8")
    print(f"{OUT}: {OUT.stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    main()
