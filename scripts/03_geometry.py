"""CBSA geometry: centroids, bounds, simplified outlines for the map.

Input : build/tl_2023_us_cbsa.zip, data/metro_population.json
Output: data/metro_geo.json  (geoid -> {lat, lon, bounds, outline})
        build/cbsa_polys.pkl  (shapely polygons for point-in-polygon assignment)
"""
import json, zipfile, pickle, io
import shapefile
from shapely.geometry import shape, mapping
from shapely.ops import unary_union

ZIP = "build/tl_2023_us_cbsa.zip"
MIN_JP = 100          # keep metros with at least this many Japanese (alone or combo)
SIMPLIFY = 0.02       # degrees, for the web map outlines

with zipfile.ZipFile(ZIP) as z:
    names = [n for n in z.namelist() if n.endswith((".shp", ".shx", ".dbf"))]
    print("shapefile parts:", names)
    r = shapefile.Reader(
        shp=io.BytesIO(z.read([n for n in names if n.endswith(".shp")][0])),
        shx=io.BytesIO(z.read([n for n in names if n.endswith(".shx")][0])),
        dbf=io.BytesIO(z.read([n for n in names if n.endswith(".dbf")][0])),
    )
    fields = [f[0] for f in r.fields[1:]]
    print("fields:", fields)
    recs, shapes = r.records(), r.shapes()

pop = json.load(open("data/metro_population.json"))["metros"]

geo, polys = {}, {}
kept = 0
for rec, shp in zip(recs, shapes):
    d = rec.as_dict()
    code = d.get("CBSAFP")
    geoid = f"31000US{code}"
    if geoid not in pop:
        continue
    if (pop[geoid]["jp_any"] or 0) < MIN_JP:
        continue
    geom = shape(shp.__geo_interface__)
    if geom.is_empty:
        continue
    if not geom.is_valid:
        geom = geom.buffer(0)
    rp = geom.representative_point()
    simple = geom.simplify(SIMPLIFY, preserve_topology=True)
    minx, miny, maxx, maxy = geom.bounds
    geo[geoid] = {
        "lat": round(rp.y, 5), "lon": round(rp.x, 5),
        "bounds": [round(minx, 4), round(miny, 4), round(maxx, 4), round(maxy, 4)],
        "outline": mapping(simple),
    }
    polys[geoid] = geom
    kept += 1

json.dump(geo, open("data/metro_geo.json", "w"))
pickle.dump(polys, open("build/cbsa_polys.pkl", "wb"))
print(f"kept {kept} metros with jp_any >= {MIN_JP}")
print("geo.json bytes:", len(json.dumps(geo)))
