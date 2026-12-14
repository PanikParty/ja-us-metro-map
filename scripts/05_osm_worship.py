"""Supplemental pass: Japanese Buddhist / Shinto institutions from OpenStreetMap.

Overture's places dataset under-maps religious institutions (e.g. Hawaii's
Hongwanji temples). This pulls every Buddhist/Shinto place of worship in the
US from Overpass and keeps the Japanese ones by denomination + name evidence.

Output: data/osm_jp_worship.json
"""
import urllib.request, urllib.parse, json, re, sys, time

EPS = [
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
]

QUERIES = [
    # USA bbox; Buddhist + Shinto places of worship
    '''[out:json][timeout:300];
       (nwr["amenity"="place_of_worship"]["religion"="buddhist"](24.0,-126.0,49.5,-66.0);
        nwr["amenity"="place_of_worship"]["religion"="shinto"](24.0,-126.0,49.5,-66.0);
        nwr["amenity"="place_of_worship"]["religion"="buddhist"](51.0,-179.0,72.0,-129.0);
        nwr["amenity"="place_of_worship"]["religion"="shinto"](51.0,-179.0,72.0,-129.0);
        nwr["amenity"="place_of_worship"]["religion"="buddhist"](18.5,-161.0,22.5,-154.0);
        nwr["amenity"="place_of_worship"]["religion"="shinto"](18.5,-161.0,22.5,-154.0););
       out center tags;''',
]

JP_DENOM = re.compile(r"(jodo|shin|soto|shingon|nichiren|tendai|zen|rissho|kosei|"
                      r"higashi|honganji|honbushin|konko|tenrikyo|shinto|buddhist mission)", re.I)
JP_NAME_W = re.compile(r"(hongwanji|honganji|jodo shinshu|jodo mission|soto mission|shingon|"
                       r"nichiren|tenrikyo|konko|seicho-no-ie|shinto|"
                       r"japanese (buddhist|temple|church|mission)|日本|禅寺|本願寺|"
                       r"honpa|honbushin|rissho|kosei-kai)", re.I)
# non-Japanese Buddhist traditions
NOT_JP = re.compile(r"(thai|wat |lao|khmer|cambod|vietnam|chua |korean|mu-ryang|tibetan|"
                    r"gompa|chenrezig|fo guang|buddha.s light|diamond way|"
                    r"vajra|dzogchen|shambhala|soka gakkai international-usa inc|"
                    r"chinese|taiwan|佛光|觀音|观音|禪|禅宗|庙|廟|kwan yin|kuan yin|"
                    r"theravada|diamond way|kadampa|new kadampa)", re.I)


def fetch(q):
    last = None
    for ep in EPS:
        for attempt in range(2):
            try:
                req = urllib.request.Request(ep, data=urllib.parse.urlencode({"data": q}).encode(),
                       headers={"User-Agent": "ja-metro-map/0.1 (personal research)"})
                with urllib.request.urlopen(req, timeout=360) as r:
                    return json.loads(r.read().decode())
            except Exception as e:
                last = e
                print(f"  {ep} attempt {attempt+1} failed: {type(e).__name__}", file=sys.stderr)
                time.sleep(3)
    raise last


keep = []
for qi, q in enumerate(QUERIES):
    print(f"query {qi}: running…", file=sys.stderr)
    d = fetch(q)
    els = d.get("elements", [])
    print(f"query {qi}: {len(els)} elements", file=sys.stderr)
    for e in els:
        t = e.get("tags", {})
        name = (t.get("name") or t.get("name:en") or "").strip()
        if not name:
            continue
        ja = t.get("name:ja") or ""
        denom = (t.get("denomination") or "") + " " + (t.get("religion") or "")
        blob = f"{name} {ja} {denom}"
        if NOT_JP.search(blob) and not JP_NAME_W.search(blob):
            continue
        if not (JP_NAME_W.search(blob) or JP_DENOM.search(denom)):
            continue
        lat = e.get("lat") or (e.get("center") or {}).get("lat")
        lon = e.get("lon") or (e.get("center") or {}).get("lon")
        if lat is None or lon is None:
            continue
        keep.append({
            "n": name or ja, "ja": ja, "denom": t.get("denomination"),
            "y": round(lat, 6), "x": round(lon, 6),
            "st": (t.get("addr:street") or "") + (" " + t.get("addr:housenumber") if t.get("addr:housenumber") else ""),
            "ct": t.get("addr:city"), "rg": t.get("addr:state"),
            "w": t.get("website") or t.get("contact:website"),
            "ph": t.get("phone"),
        })

json.dump(keep, open("data/osm_jp_worship.json", "w"), ensure_ascii=False, indent=1)
print("kept:", len(keep))
for k in keep[:15]:
    print("  ", k["n"], "|", k["denom"], "|", k["ct"], k["rg"])
