"""Build metro-level Japanese population table from Census Reporter (ACS 2024 5-yr).

Output: data/metro_population.json
"""
import json, os

D = "build"
def load(t):
    return json.load(open(f"{D}/cr_{t}.json"))

tables = {t: load(t) for t in ["B02018", "B02015", "B01003", "B19013"]}
meta   = {t: v["tables"][t] for t, v in tables.items()}
release = tables["B02018"]["release"]

def geos():
    return tables["B02018"]["geography"]

def est(tbl, geoid, col):
    d = tables[tbl]["data"].get(geoid, {}).get(tbl, {}).get("estimate") or {}
    return d.get(col)

def moe(tbl, geoid, col):
    d = tables[tbl]["data"].get(geoid, {}).get(tbl, {}).get("error") or {}
    return d.get(col)

out = {}
for geoid, g in geos().items():
    if not geoid.startswith("31000US"):
        continue
    jp_all = est("B02018", geoid, "B02018004")
    if jp_all is None:
        continue
    pop = est("B01003", geoid, "B01003001")
    rec = {
        "geoid": geoid,
        "cbsa_code": geoid.replace("31000US", ""),
        "name": g["name"],
        "jp_any": jp_all,                        # Japanese alone or in any combination
        "jp_any_moe": moe("B02018", geoid, "B02018004"),
        "jp_alone": est("B02015", geoid, "B02015004"),
        "jp_alone_moe": moe("B02015", geoid, "B02015004"),
        "okinawan": est("B02015", geoid, "B02015007"),
        "asian_total": est("B02015", geoid, "B02015001"),
        "pop_total": pop,
        "median_hh_income": est("B19013", geoid, "B19013001"),
    }
    rec["micro"] = "Micro Area" in g["name"]
    if pop:
        rec["jp_pct"] = round(100.0 * rec["jp_any"] / pop, 3)
    out[geoid] = rec

with open(f"{D}/metro_population.json", "w") as f:
    json.dump({"release": release, "metros": out}, f, indent=1)

rows = sorted(out.values(), key=lambda r: -(r["jp_any"] or 0))
print("release:", release["name"], "| CBSAs:", len(rows))
print(f'{"jp_any":>8} {"jp_alone":>8} {"%":>6} {"pop":>10}  name')
for r in rows[:20]:
    print(f'{r["jp_any"]:>8,} {r["jp_alone"]:>8,} {r["jp_pct"]:>6.2f} {r["pop_total"]:>10,}  {r["name"]}')
print("US total (sum of CBSAs):", f'{sum(r["jp_any"] for r in rows):,}')
print("CBSAs with jp_any >= 1000:", sum(1 for r in rows if r["jp_any"] >= 1000))
print("CBSAs with jp_any >= 5000:", sum(1 for r in rows if r["jp_any"] >= 5000))
