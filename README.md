# Japanese population & infrastructure in US metro areas

An interactive map of the Japanese population in 502 US metropolitan areas, overlaid with the
Japanese-serving infrastructure inside each one — restaurants, grocery markets, Japanese retail
brands, clinics, schools, temples/churches and civic organisations.

**Live (LAN):** http://192.168.2.144:8009/ja-map/

Click a metro bubble to fly to it, draw its CBSA boundary, break the numbers down by category and
plot the individual places. Zoom past level 8 without selecting to see under the cursor.

## What the numbers are

| Metric | Meaning |
|---|---|
| Japanese population | ACS `B02018_004` — Japanese alone **or in any combination** |
| Japanese share | same, as a percentage of the metro's total population |
| POIs | places mapped in that metro (filtered by layer toggles) |
| POIs per 10k Japanese | infrastructure density relative to the community |
| Restaurants per 10k | the sharpest signal in the set — see Findings |

`B02015_004` (Japanese **alone**) and `B02015_007` (Okinawan) are carried in the payload alongside
Medicare-free demographics: total population (`B01003`) and median household income (`B19013`).

## Findings

- **Honolulu is the outlier in every dimension** — 241,669 people, **24.1%** of the metro. Nothing
  else is close on share: Hilo 18.7%, Kapaa 18.6%, Kahului 14.5%, then a cliff to San Jose at 2.0%.
- **The biggest counts are not the densest communities.** Los Angeles holds 203,919 people but they
  are 1.57% of the metro; New York holds 72,320 and 0.36%.
- **Restaurants per 10k Japanese separates two different phenomena.** Honolulu 24, Los Angeles 166,
  San Francisco 177, **New York 516**. Honolulu's Japanese community cooks at home; Manhattan's
  doesn't. Above the low hundreds, the metric is measuring how much sushi the *non-Japanese*
  population eats, not the size of the Japanese community. Read it as commercial penetration of
  Japanese cuisine, not as community infrastructure.
- **Coverage is not uniform.** 502 metros hold 96% of the 1,715,404 Japanese in the US.

Top metros by Japanese population (ACS 2024 5-yr):

| Metro | Japanese | % of metro |
|---|---:|---:|
| Urban Honolulu, HI | 241,669 | 24.14% |
| Los Angeles–Long Beach–Anaheim, CA | 203,919 | 1.57% |
| San Francisco–Oakland–Fremont, CA | 77,057 | 1.66% |
| New York–Newark–Jersey City, NY–NJ | 72,320 | 0.36% |
| Seattle–Tacoma–Bellevue, WA | 68,477 | 1.69% |
| San Diego–Chula Vista–Carlsbad, CA | 42,308 | 1.29% |
| San Jose–Sunnyvale–Santa Clara, CA | 38,934 | 1.98% |
| Hilo–Kailua, HI (micro) | 38,478 | 18.70% |

## Data sources

**Population — US Census ACS 2024 5-year, at CBSA level.**
Fetched through the [Census Reporter](https://censusreporter.org) API. The Census API itself now
requires a key (it 302s to `missing_key.html` without one); Census Reporter does not, and serves the
same ACS tables.

**Places — [Overture Maps](https://overturemaps.org) places, release `2026-11-18.0`.**
Queried directly out of `s3://overturemaps-us-west-2` with DuckDB — 18.8M US places, filtered
server-side, two national passes of ~130 s each:

1. **Taxonomy pass** — anything whose Overture category hierarchy contains `japanese_restaurant`,
   `sushi_restaurant`, `ramen_restaurant`, `japanese_grocery_store` or `japanese_confectionery_shop`.
2. **Name pass** — anything whose name self-identifies as Japanese (romaji tokens, kana, or kanji
   institutional vocabulary with no Chinese markers).

**Religious institutions — OpenStreetMap** (ODbL), via Overpass. Overture under-maps temples: Hawaii's
Hongwanji network was largely absent, leaving Honolulu with 3 temples against a real count in the
twenties. A national Buddhist/Shinto query recovers them; 147 were merged after proximity dedupe
(120 m).

**Geography —** TIGER 2023 CBSA boundaries (Census) for polygons, centroids and point-in-polygon
assignment. **Basemap —** Esri World Dark Gray Canvas (keyless).

## Layers and how they are derived

| Layer | Rule |
|---|---|
| dining | Overture Japanese food taxonomy, or a Japanese food token in the name on a restaurant category |
| grocery | `japanese_grocery_store`, or a known Japanese-American market brand/name; `asian_grocery_store` only when the name is Japanese |
| retail | Daiso, Kinokuniya, Muji, Uniqlo, Book-Off, Teso Life, Don Quijote, Sanrio, or Japanese-named specialty retail |
| health | Japanese-named practice on a health category |
| education | Japanese-named school / language school / gakuen / hoshuko |
| worship | Japanese-named church or Buddhist temple; plus OSM Japanese Buddhist/Shinto institutions |
| culture | cultural centres, community organisations, JACL, Japan Society, consulates |

### Exclusion rules (deliberate, and they change the numbers)

- **Supermarket sushi kiosks are excluded** (Zenshi alone had 2,426 US locations, plus Kikka, Genji,
  Bento Sushi). They measure how far Safeway's sushi programme reaches, not the presence of a Japanese
  community. Counting them makes Phoenix look like Little Tokyo.
- **Known non-Japanese chains** mis-tagged by the source taxonomy (Noodles & Company is tagged
  `ramen_restaurant`) are dropped.
- **In-store kiosks and car dealers** — a Verizon counter inside Mitsuwa is not a Japanese market.
- **Chinese-script false positives** are excluded via kana detection plus a Chinese-marker blocklist
  (a Taiwanese trade office is not a Japanese cultural centre).
- **Permanently closed** venues are dropped.

## Known limits

- **Health is the thinnest layer (32 nationally).** Japanese-speaking clinics carry family names —
  "Tanaka Dental" is undetectable without a source that states the language. Only explicitly
  Japanese-named practices are caught. Treat this layer as a floor, not a count.
- **Counts are mapped places, not registers.** Overture coverage varies by city; a low count may mean
  a thin dataset rather than a thin community.
- **Restaurants dominate** (36,461 of 37,865 places). That is the real composition, not a bug.
- Metro assignment uses CBSA polygons, so a place just outside a metro boundary is not counted in it.

## Running the pipeline

```bash
python3 -m venv .venv && ./.venv/bin/pip install duckdb shapely pyshp requests pandas pyarrow

./.venv/bin/python scripts/01_extract_overture.py     # taxonomy pass   -> build/
./.venv/bin/python scripts/01b_extract_jp_named.py    # name pass       -> build/
# fetch ACS tables from Census Reporter into build/cr_*.json, and TIGER CBSA into build/
./.venv/bin/python scripts/02_population.py           # ACS  -> data/metro_population.json
./.venv/bin/python scripts/03_geometry.py             # CBSA -> data/metro_geo.json
./.venv/bin/python scripts/04_classify.py             # classification + aggregation -> data/web/
./.venv/bin/python scripts/05_osm_worship.py          # OSM temple supplement
./.venv/bin/python scripts/06_merge_worship.py        # merge + recount
./scripts/deploy.sh                                   # assemble the site
```

Steps 01/01b/03/04/05 need network access to Overture's S3 bucket, Census Reporter, and an Overpass
mirror respectively. Point `01_extract_overture.py` at a newer Overture release when one lands.

## Repo layout

```
index.html              the map (Leaflet, no build step)
vendor/                 Leaflet 1.9.4, vendored
data/web/metros.json    per-metro payload + simplified CBSA outlines  (committed)
data/web/points.json    every classified place, indexed by metro      (committed)
data/                   small derived inputs (metro population, geometry, OSM temples)
scripts/                the pipeline
build/                  raw downloads and intermediates (gitignored)
```

## Attribution

Population: US Census Bureau, ACS 2024 5-year (public domain).
Places: Overture Maps Foundation (ODbL / CDLA-Permissive-2.0 as applicable).
Temples: © OpenStreetMap contributors, ODbL.
Basemap: Esri. Leaflet: BSD-2-Clause.
