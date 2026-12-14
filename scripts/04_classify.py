"""Classify JP POIs, assign to CBSAs, aggregate per metro, emit web data.

Inputs : build/overture_jp_pois.parquet, build/overture_jp_named.parquet,
         data/metro_population.json, data/metro_geo.json, build/cbsa_polys.pkl
Outputs: data/web/metros.json, data/web/points.json, data/classify_report.txt
"""
import json, pickle, re, collections
import duckdb
from shapely.geometry import Point
from shapely.strtree import STRtree

# ---------------------------------------------------------------- vocabularies
JP_FOOD_CATS = {"japanese_restaurant", "sushi_restaurant", "ramen_restaurant"}

MARKET_BRANDS = [
    "mitsuwa", "nijiya", "marukai", "tokyo central", "seiwa", "uwajimaya",
    "nakata", "maruichi", "sunrise mart", "katagiri", "daido", "fujiya",
    "yaohan", "ebisu", "asahi imports", "tokyo fish market", "nijiya market",
    "japan village", "maruichi japanese", "sakura ya", "sakura-ya",
]
RETAIL_BRANDS = [
    "daiso", "kinokuniya", "muji", "uniqlo", "book-off", "bookoff", "teso life",
    "don quijote", "sanrio", "pokemon center", "tokyu hands", "plaza japan",
    "tokyo japanese lifestyle",
]
# in-store sushi counters inside supermarkets — not markets
SUSHI_COUNTER = ["kikka sushi", "genji sushi", "zenshi sushi", "bento sushi",
                 "fuji sushi", "advanced fresh concepts", "sushi with gusto"]

FOOD_TOKENS = ["sushi", "ramen", "izakaya", "yakitori", "udon", "soba", "donburi",
               "tonkatsu", "shabu", "onigiri", "mochi", "okonomiyaki", "takoyaki",
               "teppanyaki", "hibachi", "bento", "matcha", "wagyu", "tempura",
               "kaiseki", "omakase", "teriyaki", "ramem", "yakiniku", "japanese",
               "nihon", "nippon", "tokyo", "osaka", "kyoto", "sapporo", "okinawa"]

HEALTH_CATS = {"dental_clinic", "dentist", "doctor", "medical_clinic", "clinic",
               "primary_care_or_general_clinic", "chiropractor", "optometrist",
               "pharmacy", "physical_therapy_clinic", "acupuncture_clinic",
               "medical_center", "hospital", "health_and_medical"}
WORSHIP_CATS = {"place_of_worship", "christian_place_of_worship",
                "buddhist_place_of_worship", "temple", "shrine",
                "religious_organization", "church", "cathedral", "synagogue"}
CULTURE_CATS = {"cultural_center", "community_center", "non_profit",
                "nonprofit_organization", "community_organization",
                "museum", "embassy", "government_office", "social_service_organization",
                "event_venue", "performing_arts_theater", "art_gallery"}
EDU_CATS = {"school", "language_school", "specialty_school", "elementary_school",
            "high_school", "middle_school", "preschool", "day_care_preschool",
            "school_district_office", "college_university", "tutoring_center",
            "music_school", "place_of_learning", "specialty_school"}
REST_CATS = {"restaurant", "casual_eatery", "fast_food_restaurant", "cafe",
             "food_court", "deli", "bakery", "dessert_shop", "food_truck",
             "buffet_restaurant", "steakhouse", "noodle_shop"}

JP_NAME = re.compile(r"\b(japanese|japan|nihon|nippon|nikkei|issei|nisei|okinawan|jacl)\b", re.I)
# kana is unambiguously Japanese
KANA = re.compile(r"[\u3041-\u309f\u30a0-\u30ff\uff66-\uff9f]")
CJK = re.compile(r"[\u4e00-\u9faf]")
# Japanese institutional vocabulary written in kanji
JP_KANJI = re.compile(r"(寺|神社|教会|学校|学園|学院|協会|会館|商店|市場|本願寺|布教|宗|道場|"
                      r"幼稚園|保育園|塾|短大|大学|語学|文化|センター)")
# Chinese-specific markers — a hit disqualifies the kanji heuristic
CN_MARK = re.compile(r"(中文|华|華人|台湾|台灣|臺|佛|觀|观|庙|廟|禪|禅寺|虛雲|虚云|侨|僑|超級市場|"
                     r"超市|华人|中国|中國|国民|黨|駐|護國|真佛|三藩市|恩典|財神|華埠|唐人街)")
# American/fusion chains Overture mis-tags as Japanese
NOT_JP_CHAINS = ["noodles & company", "noodles and company", "p.f. chang", "panda express",
                 "pei wei", "wagamama"]
# in-store kiosks and car dealers: presence says nothing about a Japanese community
KIOSK_RX = re.compile(r"(verizon|wireless|\batm\b|western union|money transfer|redbox|vending)", re.I)
AUTO_RX  = re.compile(r"(auto (parts|repair|body|sales)|used parts|car parts|\bnissan\b|\btoyota\b|\bmotors?\b|dealership)", re.I)


def jp_signal(name):
    """Strong JP evidence: English/romaji token or kana."""
    return bool(JP_NAME.search(name)) or bool(KANA.search(name))


def jp_institutional(name):
    """Weaker but usable: kanji institutional vocabulary, no Chinese markers."""
    if jp_signal(name):
        return True
    return bool(CJK.search(name)) and bool(JP_KANJI.search(name)) and not CN_MARK.search(name)
SCHOOL_HINT = re.compile(r"(school|gakuen|gakko|hoshuko|academy|language|class|tutor|"
                         r"学園|学校|補習校|教室|日本語|にほんご)", re.I)


def brand_hit(text, brands):
    if not text:
        return False
    t = text.lower()
    for b in brands:
        if re.search(r"\b" + re.escape(b) + r"\b", t):
            return True
    return False


def classify(name, cat, hierarchy, alternates, brand):
    name = name or ""
    cats = set(hierarchy or []) | set(alternates or []) | ({cat} if cat else set())
    blob = f"{name} {brand or ''}"
    jp_strong = jp_signal(name)          # romaji/English token or kana
    jp_inst = jp_institutional(name)      # + kanji institutional vocabulary
    low = name.lower()
    is_rest = bool(cats & REST_CATS) or any("restaurant" in (c or "") for c in cats) \
              or any(x in low for x in ("steak house", "steakhouse", "sushi bar", "grill"))

    # 0. kill known non-Japanese chains, in-store kiosks and car dealers
    if any(x in low for x in NOT_JP_CHAINS) or KIOSK_RX.search(name) or AUTO_RX.search(name):
        return None

    # 1. grocery / market (mutually exclusive with restaurants and cosmetics)
    if not is_rest and not (cats & {"cosmetics_store", "clothing_store", "fashion_and_apparel_store"}):
        if "japanese_grocery_store" in cats and not brand_hit(blob, SUSHI_COUNTER):
            return "grocery"
        if brand_hit(blob, MARKET_BRANDS) and not brand_hit(blob, SUSHI_COUNTER):
            return "grocery"
        if "asian_grocery_store" in cats and jp_strong and not brand_hit(blob, SUSHI_COUNTER):
            return "grocery"
        if jp_strong and re.search(r"(\bmarket\b|\bgrocery\b|マーケット|スーパー)", name, re.I) \
           and (cats & {"grocery_store", "supermarket", "food_and_beverage_store",
                        "specialty_store", "asian_grocery_store", "market"}):
            return "grocery"

    # 2. education
    if (cats & EDU_CATS or re.search(r"school|academy", name, re.I)) and jp_inst \
       and SCHOOL_HINT.search(name) and not (cats & JP_FOOD_CATS):
        return "education"

    # 3. health
    if (cats & HEALTH_CATS) and jp_strong:
        return "health"

    # 4. worship
    if (cats & WORSHIP_CATS) and jp_inst:
        return "worship"

    # 5. culture / civic
    if (cats & CULTURE_CATS) and jp_inst:
        return "culture"
    if not is_rest and re.search(r"(japanese american|jacl|nikkei (association|community|"
                 r"institute|foundation)|consulate general of japan|japan society|"
                 r"japanese cultural|japanese community)", name, re.I):
        return "culture"

    # 6. retail
    if jp_strong and re.search(r"(language|tutor|language school)", name, re.I) and not is_rest:
        return "education"
    if brand_hit(blob, RETAIL_BRANDS):
        return "retail"
    if jp_strong and (cats & {"book_store", "clothing_store", "specialty_store",
                             "gift_shop", "cosmetics_store", "toy_store",
                             "department_store", "retail", "store"}):
        return "retail"

    # 7. dining
    if brand_hit(blob, SUSHI_COUNTER):
        return None      # supermarket sushi kiosks: ubiquity of Safeway, not of a Japanese community
    if cats & JP_FOOD_CATS:
        return "dining"
    if (cats & REST_CATS or any("restaurant" in (c or "") for c in cats)) and \
       any(re.search(r"\b" + re.escape(t) + r"\b", name, re.I) for t in FOOD_TOKENS):
        return "dining"
    return None


# ---------------------------------------------------------------- load POIs
con = duckdb.connect()
con.execute("SET threads=8;")
rows = con.execute("""
    SELECT id, name, cat, hierarchy, alternates, brand, lat, lon, street, city,
           region, postcode, phones, websites, confidence, operating_status
    FROM 'build/overture_jp_pois.parquet'
    UNION ALL
    SELECT id, name, cat, hierarchy, alternates, brand, lat, lon, street, city,
           region, postcode, phones, websites, confidence, operating_status
    FROM 'build/overture_jp_named.parquet'
""").fetchall()
print("raw rows (both passes):", len(rows))

seen, pois = set(), []
for r in rows:
    (pid, name, cat, hier, alt, brand, lat, lon, street, city, region,
     postcode, phones, websites, conf, status) = r
    if pid in seen or status == "permanently_closed" or lat is None or lon is None:
        continue
    seen.add(pid)
    layer = classify(name, cat, hier, alt, brand)
    if not layer:
        continue
    pois.append({"id": pid, "n": name, "l": layer, "c": cat, "b": brand,
                 "y": round(lat, 6), "x": round(lon, 6),
                 "a": (street or ""), "ct": city, "st": region,
                 "ph": (phones[0] if phones else None),
                 "w": (websites[0] if websites else None)})
print("deduped + classified:", len(pois))
# collapse near-duplicates (same name within ~50 m) that Overture lists twice
_dd, uniq = {}, []
for p in pois:
    key = ((p["n"] or "").strip().lower(), round(p["y"], 3), round(p["x"], 3))
    if key in _dd:
        continue
    _dd[key] = 1
    uniq.append(p)
print("after near-dup collapse:", len(uniq))
pois = uniq
cnt = collections.Counter(p["l"] for p in pois)
print("layer counts:", dict(cnt))

# ---------------------------------------------------------------- metro assign
polys = pickle.load(open("build/cbsa_polys.pkl", "rb"))
geoids = list(polys)
tree = STRtree([polys[g] for g in geoids])
pop = json.load(open("data/metro_population.json"))
geo = json.load(open("data/metro_geo.json"))

buckets = collections.defaultdict(list)
unassigned = 0
for p in pois:
    pt = Point(p["x"], p["y"])
    idx = tree.query(pt)
    hit = None
    for i in idx:
        if polys[geoids[i]].contains(pt):
            hit = geoids[i]
            break
    if hit is None:
        unassigned += 1
        continue
    buckets[hit].append(p)
print("assigned:", len(pois) - unassigned, "unassigned (outside sampled metros):", unassigned)

# ---------------------------------------------------------------- emit
LAYERS = ["dining", "grocery", "retail", "health", "education", "worship", "culture"]
metros = []
for g, ginfo in geo.items():
    meta = pop["metros"].get(g)
    if not meta:
        continue
    plist = buckets.get(g, [])
    counts = collections.Counter(p["l"] for p in plist)
    short = meta["name"]
    for suf in (" Metro Area", " Micro Area"):
        short = short.replace(suf, "")
    short = short.split("-")[0].split(",")[0]
    total = sum(counts.values())
    jp = meta["jp_any"] or 0
    metros.append({
        "g": g,
        "name": meta["name"],
        "short": short,
        "lat": ginfo["lat"], "lon": ginfo["lon"],
        "b": ginfo["bounds"],
        "o": ginfo["outline"],
        "jp": jp, "jp_alone": meta["jp_alone"], "jp_moe": meta["jp_any_moe"],
        "pct": meta["jp_pct"], "pop": meta["pop_total"],
        "inc": meta["median_hh_income"], "micro": meta["micro"],
        "n": total,
        "c": {l: counts.get(l, 0) for l in LAYERS},
        "per10k": round(total / (jp / 10000), 1) if jp else None,
        "dining_per10k": round(counts.get("dining", 0) / (jp / 10000), 1) if jp else None,
    })

metros.sort(key=lambda m: -m["jp"])
points = {g: [[p["n"], p["l"], p["y"], p["x"], p["b"], p["a"], p["ct"], p["st"], p["ph"], p["w"]]
              for p in sorted(buckets.get(g, []), key=lambda z: z["l"])] for g in geo}

json.dump({"release": pop["release"], "layers": LAYERS, "metros": metros},
          open("data/web/metros.json", "w"), separators=(",", ":"))
json.dump(points, open("data/web/points.json", "w"), separators=(",", ":"))

with open("data/classify_report.txt", "w") as f:
    f.write(f"release: {pop['release']}\npois: {len(pois)}  unassigned: {unassigned}\n")
    f.write(f"layers: {dict(cnt)}\n")
    for m in metros[:30]:
        f.write(f'{m["jp"]:>8,} {m["pct"]:>6.2f}% {m["n"]:>6}  {m["c"]}  {m["short"]}\n')

print("\nTop metros by Japanese population:")
for m in metros[:15]:
    print(f'{m["jp"]:>8,} {m["pct"]:>5.2f}%  pois={m["n"]:>5}  {m["short"]:<22} {m["c"]}')
print("\nmetros.json", len(json.dumps({"m": metros})) , "bytes approx")
