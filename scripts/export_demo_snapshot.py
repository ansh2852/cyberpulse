"""
Saves the server's sample-data answers into one file, for the static demo build
(a version of the web app that needs no Python server, e.g. to open on a phone).

    1. Start the server with sample data:  DEMO_DATA=true uvicorn app.main:app   (in backend/)
    2. python scripts/export_demo_snapshot.py path/to/frontend/public/snapshot.json
    3. In frontend/:  VITE_STATIC_DEMO=true npm run build   ->  frontend/dist is the whole demo
"""
import json
import sys
import urllib.request

API = "http://localhost:8000/api"


def get(path):
    with urllib.request.urlopen(API + path) as response:
        return json.load(response)


def main(out_path):
    countries = get("/countries")
    snapshot = {
        "countries": countries,
        "world": get("/world"),
        "status": get("/status"),
        "details": {c["iso2"]: get(f"/countries/{c['iso2']}") for c in countries},
    }
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(snapshot, f, separators=(",", ":"))
    print(f"Saved {len(countries)} countries to {out_path}")


if __name__ == "__main__":
    main(sys.argv[1])
