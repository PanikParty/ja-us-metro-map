"""Extract all Japan-related POIs from Overture Maps places (single national scan).

Output: build/overture_jp_pois.parquet  (one row per place)
"""
import duckdb, time

SRC = "s3://overturemaps-us-west-2/release/2026-11-18.0/theme=places/type=place/*.parquet"

# Japanese-specific categories that may appear anywhere in the taxonomy arrays
JP_CATS = [
    "japanese_restaurant", "sushi_restaurant", "japanese_grocery_store",
    "japanese_confectionery_shop", "ramen_restaurant", "japanese_specialty_store",
]

# Brand / name evidence (used for categories Overture does not tag as Japanese)
NAME_RX = (
    r"(?i)(japan|nihon|nippon|tokyo|osaka|kyoto|nagoya|yokohama|sapporo|kobe|okinawa|"
    r"sakura|sushi|ramen|izakaya|yakitori|udon|soba|donburi|tonkatsu|shabu|onigiri|mochi|"
    r"okonomiyaki|takoyaki|teppanyaki|hibachi|bento|matcha|wagyu|tempura|kaiseki|omakase|"
    r"katsu|marukai|mitsuwa|nijiya|uwajimaya|yaohan|maruichi|sunrise mart|"
    r"katagiri|daido|fujiya|nakata|teso|daiso|kinokuniya|book-off|muji|uniqlo|hoshuko|"
    r"japanese|issei|nisei|kibei|jacl)"
)

c = duckdb.connect()
c.execute("INSTALL httpfs; LOAD httpfs; INSTALL spatial; LOAD spatial;")
c.execute("SET s3_region='us-west-2'; SET threads=8;")

cats_sql = "[" + ",".join(f"'{x}'" for x in JP_CATS) + "]"

q = f"""
COPY (
SELECT
  id,
  names.primary                                        AS name,
  basic_category,
  taxonomy.primary                                     AS cat,
  taxonomy.hierarchy                                   AS hierarchy,
  coalesce(taxonomy.alternates, [])                    AS alternates,
  brand.names.primary                                  AS brand,
  ST_Y(geometry)                                       AS lat,
  ST_X(geometry)                                       AS lon,
  addresses[1].freeform                                AS street,
  addresses[1].locality                                AS city,
  addresses[1].region                                  AS region,
  addresses[1].postcode                                AS postcode,
  phones                                               AS phones,
  websites                                             AS websites,
  confidence,
  operating_status
FROM read_parquet('{SRC}')
WHERE addresses[1].country = 'US'
  AND (
        list_has_any(taxonomy.hierarchy, {cats_sql})
     OR list_has_any(coalesce(taxonomy.alternates, []), {cats_sql})
     OR ( regexp_matches(names.primary, '{NAME_RX}')
          AND ( basic_category IN ('restaurant','grocery_store','supermarket','specialty_store',
                                   'book_store','clothing_store','retail','store','cafe',
                                   'bakery','confectionery','deli','food_store','market',
                                   'clinic','dentist','doctor','medical_clinic','school',
                                   'language_school','tutoring_center','place_of_worship',
                                   'temple','shrine','community_center','non_profit',
                                   'cultural_center','travel_agency','spa','massage')
                OR taxonomy.primary LIKE '%restaurant%'
                OR taxonomy.primary LIKE '%store%'
                OR taxonomy.primary LIKE '%clinic%'
                OR taxonomy.primary LIKE '%school%'
                OR taxonomy.primary LIKE '%temple%'
                OR taxonomy.primary LIKE '%worship%' ) )
      )
) TO 'build/overture_jp_pois.parquet' (FORMAT PARQUET, COMPRESSION ZSTD);
"""

t = time.time()
c.execute(q)
print("done secs", round(time.time() - t, 1))
print("rows:", c.execute("SELECT count(*) FROM 'build/overture_jp_pois.parquet'").fetchone()[0])
