"""Step 7: 1 km prediction grid over settled Nepal, with the same features as training.

Runs on Earth Engine and exports CSVs to Google Drive (folder ndip_grid), one task per
1-degree longitude strip so tasks run in parallel. Download the CSVs into data/raw/grid/.

Cells with fewer than ~5 people/km2 (WorldPop) are dropped as unsettled.
Buffer per cell matches training: 2 km where the cell is dense (urban-like), else 5 km.
"""
import ee

import config as C
from gee_layers import layers

URBAN_DENSITY = 10      # people per 100 m pixel (= 1,000 per km2) -> treat as urban-like
MIN_DENSITY = 0.05      # people per 100 m pixel (= 5 per km2) -> settled


def strip_tasks(year: int):
    nepal = (ee.FeatureCollection("FAO/GAUL/2015/level0")
             .filter(ee.Filter.eq("ADM0_NAME", "Nepal")).geometry())
    pop = (ee.ImageCollection("WorldPop/GP/100m/pop").filter(ee.Filter.eq("country", "NPL"))
           .filter(ee.Filter.eq("year", min(year, 2020))).first())
    for lon0 in range(80, 89):
        strip = nepal.intersection(ee.Geometry.Rectangle([lon0, 26, lon0 + 1, 31]), 100)
        grid = strip.coveringGrid(ee.Projection("EPSG:32645"), 1000)
        grid = pop.reduceRegions(grid, ee.Reducer.mean().setOutputs(["cell_pop"]), 100)
        grid = grid.filter(ee.Filter.gte("cell_pop", MIN_DENSITY))

        def to_buffer(f):
            c = f.geometry().centroid(10)
            urban = ee.Number(f.get("cell_pop")).gte(URBAN_DENSITY)
            r = ee.Number(ee.Algorithms.If(urban, C.BUFFER_M["U"], C.BUFFER_M["R"]))
            ll = c.coordinates()
            return ee.Feature(c.buffer(r), {
                "cell_id": ee.String(f.id()), "lon": ll.get(0), "lat": ll.get(1),
                "cell_pop": f.get("cell_pop"), "urban_rural": ee.Algorithms.If(urban, "U", "R")})

        fc = grid.map(to_buffer)
        for prefix, img, red, scale in layers(year):
            if prefix:
                img = img.rename(img.bandNames().map(lambda b: ee.String(prefix).cat(b)))
            fc = img.reduceRegions(collection=fc, reducer=red, scale=scale, tileScale=8)
        fc = fc.map(lambda f: f.setGeometry(None))
        yield lon0, fc


def main():
    ee.Initialize(project=C.GEE_PROJECT)
    for lon0, fc in strip_tasks(C.SURVEY_YEAR):
        task = ee.batch.Export.table.toDrive(
            collection=fc, description=f"ndip_grid_{lon0}", folder="ndip_grid",
            fileNamePrefix=f"grid_{lon0}", fileFormat="CSV")
        task.start()
        print(f"Started export for strip {lon0}-{lon0 + 1} E (task {task.id})")
    print("Watch progress in the Earth Engine Tasks tab. Download the CSVs to data/raw/grid/.")


if __name__ == "__main__":
    main()
