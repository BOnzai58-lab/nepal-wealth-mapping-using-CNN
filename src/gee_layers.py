"""Earth Engine layers shared by the cluster features (s02) and the grid (s07).

Every layer is summarised over a buffer, so no image tiles are exported.
"""
import ee

NEPAL_BBOX = [80.0, 26.3, 88.3, 30.5]


def layers(year: int):
    """Return a list of (prefix, image, reducer, scale_m)."""
    start, end = f"{year}-01-01", f"{year + 1}-01-01"
    aoi = ee.Geometry.Rectangle(NEPAL_BBOX)

    viirs = (ee.ImageCollection("NOAA/VIIRS/DNB/ANNUAL_V22").filterDate(start, end)
             .first().select(["average", "cf_cvg"], ["ntl", "ntl_cloudfree_obs"]))
    viirs = viirs.addBands(viirs.select("ntl").max(0).add(1).log().rename("ntl_log"))

    dem = ee.Image("USGS/SRTMGL1_003").select("elevation")
    terrain = dem.rename("elev").addBands(ee.Terrain.slope(dem).rename("slope"))

    # Sentinel-2 surface reflectance, cloud-masked with Cloud Score+ (cs >= 0.6 = clear)
    cs = ee.ImageCollection("GOOGLE/CLOUD_SCORE_PLUS/V1/S2_HARMONIZED")
    s2 = (ee.ImageCollection("COPERNICUS/S2_SR_HARMONIZED").filterBounds(aoi).filterDate(start, end)
          .linkCollection(cs, ["cs"])
          .map(lambda im: im.updateMask(im.select("cs").gte(0.6)))
          .select(["B2", "B3", "B4", "B8", "B11", "B12"]).median().divide(10000))
    s2 = s2.addBands([
        s2.normalizedDifference(["B8", "B4"]).rename("ndvi"),
        s2.normalizedDifference(["B11", "B8"]).rename("ndbi"),
        s2.normalizedDifference(["B3", "B8"]).rename("ndwi"),
    ]).rename(["s2_b2", "s2_b3", "s2_b4", "s2_b8", "s2_b11", "s2_b12", "ndvi", "ndbi", "ndwi"])

    # AlphaEarth Foundations satellite embeddings: 64 bands A00..A63 at 10 m
    emb = (ee.ImageCollection("GOOGLE/SATELLITE_EMBEDDING/V1/ANNUAL").filterDate(start, end)
           .filterBounds(aoi).mosaic())

    # Building presence/height (Open Buildings 2.5D Temporal); nearest year available is used
    by = min(max(year, 2016), 2023)
    bld = (ee.ImageCollection("GOOGLE/Research/open-buildings-temporal/v1")
           .filterDate(f"{by}-01-01", f"{by + 1}-01-01").filterBounds(aoi).mosaic()
           .select(["building_presence", "building_height"], ["bld_presence", "bld_height"]))

    pop = (ee.ImageCollection("WorldPop/GP/100m/pop").filter(ee.Filter.eq("country", "NPL"))
           .filter(ee.Filter.eq("year", min(year, 2020))).first().rename("pop"))

    mean = ee.Reducer.mean()
    return [
        ("", viirs, mean, 463.83),
        ("", terrain, mean, 30),
        ("", s2, mean, 20),
        ("emb_", emb, mean, 30),
        ("", bld, mean, 20),
        ("", pop, ee.Reducer.mean().setOutputs(["pop"]), 100),  # people per 100 m pixel: comparable across buffer sizes
    ]


def summarise(fc: ee.FeatureCollection, year: int, chunk: int = 60) -> list[dict]:
    """Reduce every layer over every feature; return a list of property dicts."""
    n = fc.size().getInfo()
    lst = fc.toList(n)
    rows = {}
    for prefix, img, red, scale in layers(year):
        if prefix:
            img = img.rename(img.bandNames().map(lambda b: ee.String(prefix).cat(b)))
        for i in range(0, n, chunk):
            part = ee.FeatureCollection(lst.slice(i, min(i + chunk, n)))
            res = img.reduceRegions(collection=part, reducer=red, scale=scale, tileScale=4).getInfo()
            for f in res["features"]:
                rows.setdefault(f["properties"]["id"], {}).update(f["properties"])
        print(f"  done layer {img.bandNames().getInfo()[:3]}...")
    return list(rows.values())
