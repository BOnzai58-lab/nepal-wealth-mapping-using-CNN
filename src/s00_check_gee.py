"""Step 0: 1-minute smoke test of every Earth Engine layer on 3 points.

Run this first. If a dataset ID or band name is wrong, it fails here, not after 30 minutes.
"""
import ee

import config as C
from gee_layers import summarise

POINTS = [("Kathmandu", 85.324, 27.717, 2000), ("Jumla", 82.184, 29.274, 5000),
          ("Janakpur", 85.926, 26.728, 2000)]


def main():
    ee.Initialize(project=C.GEE_PROJECT)
    fc = ee.FeatureCollection([ee.Feature(ee.Geometry.Point([x, y]).buffer(r), {"id": i})
                               for i, (_, x, y, r) in enumerate(POINTS)])
    rows = summarise(fc, C.SURVEY_YEAR)
    keys = ["ntl_log", "elev", "slope", "ndvi", "ndbi", "emb_A00", "bld_presence", "bld_height", "pop"]
    for (name, *_), r in zip(POINTS, sorted(rows, key=lambda d: d["id"])):
        print(name, {k: (round(r[k], 3) if isinstance(r.get(k), float) else r.get(k)) for k in keys})
    print("\nOK if Kathmandu has the highest ntl_log, bld_presence and pop. None = layer problem.")


if __name__ == "__main__":
    main()
