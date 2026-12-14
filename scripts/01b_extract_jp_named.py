"""Second Overture pass: every US place whose NAME self-identifies as Japanese.

Catches institutions the category filter missed (consulates, churches, schools,
clinics, community centres, markets) without relying on Overture's taxonomy.

Output: build/overture_jp_named.parquet
"""
import duckdb, time

SRC = "s3://overturemaps-us-west-2/release/2026-11-18.0/theme=places/type=place/*.parquet"

c = duckdb.connect()
c.execute("INSTALL httpfs; LOAD httpfs; INSTALL spatial; LOAD spatial;")
c.execute("SET s3_region='us-west-2'; SET threads=8;")

JP_RANGE = "[\u3040-\u30ff\u4e00-\u9faf]"   # hiragana, katakana, CJK

q = f"""
COPY (
SELECT
  id, names.primary AS name, basic_category, taxonomy.primary AS cat,
  taxonomy.hierarchy AS hierarchy, coalesce(taxonomy.alternates, []) AS alternates,
  brand.names.primary AS brand,
  ST_Y(geometry) AS lat, ST_X(geometry) AS lon,
  addresses[1].freeform AS street, addresses[1].locality AS city,
  addresses[1].region AS region, addresses[1].postcode AS postcode,
  phones, websites, confidence, operating_status
FROM read_parquet('{SRC}')
WHERE addresses[1].country = 'US'
  AND (
        names.primary ILIKE '%japan%'
     OR names.primary ILIKE '%nihon%'
     OR names.primary ILIKE '%nippon%'
     OR names.primary ILIKE '%okinawan%'
     -- Japanese-script names are unambiguous
     OR regexp_matches(names.primary, '{JP_RANGE}')
  )
) TO 'build/overture_jp_named.parquet' (FORMAT PARQUET, COMPRESSION ZSTD);
"""

t = time.time()
c.execute(q)
print("done secs", round(time.time() - t, 1))
print("rows:", c.execute("SELECT count(*) FROM 'build/overture_jp_named.parquet'").fetchone()[0])
