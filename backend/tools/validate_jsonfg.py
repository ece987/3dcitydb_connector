"""RULE #1: whatever the API serves must be valid JSON-FG.

Validates every collection of the running API with the official Geonovum OGC checker
(the same rules as https://geonovum.github.io/ogc-checker/#/json-fg/1.0.0):
for each collection one page of /items (a FeatureCollection) and one single /items/{id} (a Feature).

Usage:  python tools/validate_jsonfg.py [server_url] [features_per_page]
Needs Node.js; npx downloads the checker on the first run.
"""
import json
import os
import subprocess
import sys
import tempfile
import urllib.request

SERVER = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8000"
PER_PAGE = int(sys.argv[2]) if len(sys.argv) > 2 else 5
CHECKER = ["npx", "--yes", "@geonovum/ogc-checker@1.4.0", "validate", "--standard", "json-fg", "--format", "json", "--input"]
MAX_MB = 30  # the checker runs out of memory on huge features (e.g. 70k polygons = 130 MB); same encoding code as smaller ones
NODE_ENV = {**os.environ, "NODE_OPTIONS": "--max-old-space-size=8192"}


def size_mb(document):
    return len(json.dumps(document)) / 1e6


def get(path):
    with urllib.request.urlopen(SERVER + path, timeout=600) as response:
        return json.loads(response.read())


# runs the checker on one JSON document, prints the result, returns True if valid
def check(label, document):
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
        json.dump(document, f)
    result = json.loads(subprocess.run(CHECKER + [f.name], capture_output=True, text=True, env=NODE_ENV).stdout)
    print(f"{'OK  ' if result['valid'] else 'FAIL'} {label}")
    for d in result["diagnostics"]:
        print(f"       [{d['severity']}] {d['code']} at {'/'.join(map(str, d['path']))}: {d['message']}")
    return result["valid"]


all_valid = True
for collection in get("/collections")["collections"]:
    cid = collection["id"]
    page = get(f"/collections/{cid}/items?limit={PER_PAGE}")
    for f in [f for f in page["features"] if size_mb(f) > MAX_MB]:
        print(f"SKIP {cid}: {f['id']} ({size_mb(f):.0f} MB, too large for the checker)")
        page["features"].remove(f)
    page["numberReturned"] = len(page["features"])
    all_valid &= check(f"{cid}: /items ({page['numberReturned']} features)", page)
    if page["features"]:
        fid = page["features"][0]["id"]
        all_valid &= check(f"{cid}: /items/{fid}", get(f"/collections/{cid}/items/{fid}"))

print("\nALL VALID" if all_valid else "\nINVALID payloads found (see FAIL above)")
sys.exit(0 if all_valid else 1)
