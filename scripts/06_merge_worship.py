"""Merge the OSM Japanese-temple supplement into the web payload.

Overture under-maps religious institutions (Hawaii's Hongwanji network in
particular), so OSM supplies the worship layer's missing spines. Dedupe is
proximity-based: a temple within ~120 m of an existing worship POI is the
same building.

Outputs (in place): data/web/points.json, data/web/metros.json
"""
import json, pickle
from shapely.geometry import Point
from shapely.strtree import STRtree

points = json.load(open("data/web/points.json"))
mdata  = json.load(open("data/web/metros.json"))
osm    = json.load(open("data/osm_jp_worship.json"))
polys  = pickle.load(open("build/cbsa_polys.pkl", "rb"))
geoids = list(polys)
tree   = STRtree([polys[g] for g in geoids])

LAYERS = mdata["layers"]
DEDUPE_DEG = 0.0011          # ~120 m

def metro_of(lat, lon):
    pt = Point(lon, lat)
    for i in tree.query(pt):
        if polys[geoids[i]].contains(pt):
            return geoids[i]
    return None

added = skipped_dup = skipped_out = 0
for t in osm:
    g = metro_of(t["y"], t["x"])
    if not g or g not in points:
        skipped_out += 1
        continue
    near = [p for p in points[g] if p[1] == "worship"
            and abs(p[2] - t["y"]) < DEDUPE_DEG and abs(p[3] - t["x"]) < DEDUPE_DEG]
    if near:
        skipped_dup += 1
        continue
    points[g].append([t["n"], "worship", t["y"], t["x"], t.get("denom") or None,
                      t.get("st") or None, t.get("ct"), t.get("rg"),
                      t.get("ph"), t.get("w")])
    added += 1

# recompute per-metro aggregates
for m in mdata["metros"]:
    arr = points.get(m["g"], [])
    c = {l: 0 for l in LAYERS}
    for p in arr:
        if p[1] in c:
            c[p[1]] += 1
    m["c"] = c
    m["n"] = sum(c.values())
    jp = m["jp"] or 0
    m["per10k"] = round(m["n"] / (jp / 10000), 1) if jp else None
    m["dining_per10k"] = round(c["dining"] / (jp / 10000), 1) if jp else None

mdata["us_total"] = 1715404          # ACS 2024 1-yr, B02018_004 (alone or in any combination)
mdata["covered"] = int(sum(m["jp"] for m in mdata["metros"]))
mdata["n_metros_total"] = 935

json.dump(mdata, open("data/web/metros.json", "w"), separators=(",", ":"))
json.dump(points, open("data/web/points.json", "w"), separators=(",", ":"))

tot = {l: sum(m["c"][l] for m in mdata["metros"]) for l in LAYERS}
print(f"osm temples: added {added}, dup-skipped {skipped_dup}, outside-metro {skipped_out}")
print("layer totals now:", tot, "all:", sum(tot.values()))
hap = [m for m in mdata["metros"] if m["short"] == "Urban Honolulu"][0]
print("Honolulu worship now:", hap["c"]["worship"], "| total POIs:", hap["n"])
print("coverage: %.1f%% of US total in %d metros" %
      (100 * mdata["covered"] / mdata["us_total"], len(mdata["metros"])))
