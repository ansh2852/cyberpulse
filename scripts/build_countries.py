"""
Builds backend/app/data/countries.json and frontend/public/world.geojson
from the Natural Earth world map file (scripts/source_data/ne_110m_countries.geojson).

Run once (already done, the output is committed):
    python scripts/build_countries.py

For every country on the map we keep:
  - iso2:    two-letter code, e.g. "AU" (used everywhere as the country's id)
  - name:    the name users see, e.g. "Australia"
  - lat/lng: a rough centre point, so the globe can fly there
  - aliases: other names people or newspapers use ("USA", "Aussie", ...)
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAP_FILE = ROOT / "scripts" / "source_data" / "ne_110m_countries.geojson"
OUT_FILE = ROOT / "backend" / "app" / "data" / "countries.json"
SLIM_MAP_FILE = ROOT / "frontend" / "public" / "world.geojson"

# The map file has "-99" for a few countries. These are the real codes.
CODE_FIXES = {"France": "FR", "Norway": "NO", "Kosovo": "XK"}

# Extra names, so search and news matching are forgiving.
# Demonyms ("Australian") matter because headlines often say
# "Australian company hit by ..." rather than "Australia".
ALIASES = {
    "US": ["US", "USA", "U.S.", "United States", "America", "American"],
    "GB": ["UK", "U.K.", "Britain", "Great Britain", "British", "England", "Scotland", "Wales"],
    "AE": ["UAE", "Emirates", "Dubai", "Abu Dhabi"],
    "AU": ["Australian", "Aussie"],
    "NZ": ["New Zealander", "Kiwi"],
    "IN": ["Indian"],
    "CN": ["Chinese", "PRC"],
    "RU": ["Russian", "Russia"],
    "KR": ["South Korea", "Korea", "South Korean"],
    "KP": ["North Korea", "North Korean", "DPRK"],
    "JP": ["Japanese"],
    "DE": ["German"],
    "FR": ["French"],
    "IT": ["Italian"],
    "ES": ["Spanish"],
    "CA": ["Canadian"],
    "BR": ["Brazilian"],
    "MX": ["Mexican"],
    "UA": ["Ukrainian"],
    "IL": ["Israeli"],
    "IR": ["Iranian"],
    "NL": ["Dutch", "Netherlands", "Holland"],
    "SG": ["Singaporean"],
    "ID": ["Indonesian"],
    "PH": ["Filipino", "Philippine"],
    "ZA": ["South African"],
    "TW": ["Taiwanese"],
    "VN": ["Vietnamese"],
    "PK": ["Pakistani"],
    "SA": ["Saudi"],
    "TR": ["Turkish", "Turkiye", "Türkiye"],
    "CZ": ["Czech Republic", "Czech"],
    "CD": ["DR Congo", "DRC"],
}


def rough_centre(geometry):
    """Average of the points of the country's biggest shape. Good enough to aim a camera."""
    if geometry["type"] == "Polygon":
        polygons = [geometry["coordinates"]]
    else:  # MultiPolygon
        polygons = geometry["coordinates"]
    biggest = max(polygons, key=lambda p: len(p[0]))
    ring = biggest[0]
    lng = sum(pt[0] for pt in ring) / len(ring)
    lat = sum(pt[1] for pt in ring) / len(ring)
    return round(lat, 2), round(lng, 2)


def main():
    features = json.loads(MAP_FILE.read_text())["features"]
    countries = []
    slim_features = []
    for f in features:
        p = f["properties"]
        name = p["ADMIN"]
        iso2 = CODE_FIXES.get(name, p["ISO_A2"])
        if len(iso2) != 2 or not iso2.isalpha():
            continue  # skip disputed areas with no code (e.g. Somaliland)
        lat, lng = rough_centre(f["geometry"])
        # Keep only what the globe needs: the shape plus the code and name.
        slim_features.append({"type": "Feature", "properties": {"iso2": iso2, "name": name},
                              "geometry": f["geometry"]})
        extra = {p["NAME"], p["NAME_LONG"], p.get("NAME_ALT") or ""} - {name, ""}
        countries.append({
            "iso2": iso2,
            "name": name,
            "lat": lat,
            "lng": lng,
            "aliases": sorted(extra | set(ALIASES.get(iso2, []))),
        })
    countries.sort(key=lambda c: c["name"])
    OUT_FILE.write_text(json.dumps(countries, indent=1, ensure_ascii=False))
    print(f"Wrote {len(countries)} countries to {OUT_FILE}")
    SLIM_MAP_FILE.write_text(json.dumps({"type": "FeatureCollection", "features": slim_features}))
    print(f"Wrote the globe's map to {SLIM_MAP_FILE}")


if __name__ == "__main__":
    main()
