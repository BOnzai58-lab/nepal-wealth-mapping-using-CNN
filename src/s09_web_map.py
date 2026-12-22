"""Step 9: interactive web map -> web/index.html (open in any browser, no server needed).

Layers: estimated wealth index by district (and ward, if available), uncertainty,
and a table of the 15 lowest-wealth units. Wording follows the blueprint: this is a
relative asset-wealth proxy, not an official poverty rate.
"""
import pickle

import folium
import geopandas as gpd

import config as C
import models  # noqa: F401  (needed to unpickle final_model.pkl)

WEB = C.ROOT / "web"


def layer(m, gdf, name_field, value, title, show, colors):
    folium.Choropleth(
        geo_data=gdf.to_json(), data=gdf, columns=[name_field, value],
        key_on=f"feature.properties.{name_field}", fill_color=colors, fill_opacity=0.75,
        line_opacity=0.3, nan_fill_color="#dddddd", legend_name=title, name=title, show=show,
    ).add_to(m)


def main():
    WEB.mkdir(exist_ok=True)
    bundle = pickle.load(open(C.OUT / "final_model.pkl", "rb"))
    units = [("District", C.OUT / "district_predictions.geojson", C.DISTRICT_NAME_FIELD)]
    ward = C.OUT / "ward_predictions.geojson"
    if ward.exists():
        units.append(("Ward", ward, None))

    m = folium.Map(location=[28.3, 84.1], zoom_start=7, tiles="OpenStreetMap")
    first = True
    for label, path, field in units:
        gdf = gpd.read_file(path)
        field = field or gdf.columns[0]
        gdf["wealth"] = gdf["wealth"].round(3)
        gdf["uncertainty"] = gdf["uncertainty"].round(3)
        layer(m, gdf, field, "wealth", f"{label}: estimated wealth index", first, "YlGnBu")
        layer(m, gdf, field, "uncertainty", f"{label}: uncertainty (model spread)", False, "OrRd")
        folium.GeoJson(gdf, name=f"{label} details", style_function=lambda f: {"fillOpacity": 0, "weight": 0},
                       tooltip=folium.GeoJsonTooltip(
                           fields=[field, "wealth", "uncertainty", "percentile", "rank_poorest_first", "n_cells"],
                           aliases=[label, "Wealth index", "Uncertainty", "Percentile", "Rank (1 = lowest)", "1 km cells"]),
                       ).add_to(m)
        first = False
        low = gdf.nsmallest(15, "wealth")[[field, "wealth", "uncertainty"]]

    folium.LayerControl(collapsed=False).add_to(m)
    rows = "".join(f"<tr><td>{r[0]}</td><td>{r[1]:.2f}</td><td>{r[2]:.2f}</td></tr>"
                   for r in low.itertuples(index=False))
    panel = f"""
    <div style="position:fixed;bottom:20px;left:20px;z-index:9999;background:white;padding:10px 14px;
         border-radius:6px;box-shadow:0 1px 6px rgba(0,0,0,.3);font:13px sans-serif;max-width:330px">
      <b>Nepal Development Intelligence Platform</b><br>
      Estimated relative asset-wealth index (DHS 2022 style), not an official poverty rate.<br>
      Model out-of-fold R&sup2; = {bundle['r2_oof']:.2f} (district-grouped 5-fold spatial CV).
      <details><summary><b>15 lowest-wealth units</b></summary>
      <table style="width:100%"><tr><th align=left>Unit</th><th>Wealth</th><th>&plusmn;</th></tr>{rows}</table>
      </details></div>"""
    m.get_root().html.add_child(folium.Element(panel))
    m.save(WEB / "index.html")
    print(f"Wrote {WEB / 'index.html'}")


if __name__ == "__main__":
    main()
