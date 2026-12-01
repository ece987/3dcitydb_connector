"""RULE #1 check against the JSON-FG 1.0 standard itself (OGC 21-045r1), without a third-party checker.

Two parts:
  1. /req/core/schema-valid: validation against the official OGC JSON Schemas (draft 2020-12),
     stored offline in tools/jsonfg_schemas/json-fg (from https://schemas.opengis.net/json-fg/json-fg-1_0_0.zip).
  2. Requirements a JSON Schema cannot express. Each check names the requirement it tests; the wording is from
     the standard's source (github.com/opengeospatial/ogc-feat-geo-json, core/clause_8_core.adoc, clause_9_polyhedra.adoc,
     clause_12_measures.adoc, clause_13_feature_types_and_schemas.adoc).

Usage:  venv/bin/python tools/check_jsonfg_spec.py <file or URL> [<file or URL> ...]
   e.g. venv/bin/python tools/check_jsonfg_spec.py http://localhost:8000/collections/buildings/items/kindergarten
Works for a Feature or a FeatureCollection (fetch response or push payload). Exit code 1 if any requirement fails.
Needs: pip install jsonschema  (pyproj is already a backend dependency)
"""
import json
import pathlib
import sys
import urllib.request

from jsonschema import Draft202012Validator
from pyproj import CRS
from referencing import Registry, Resource

SCHEMA_DIR = pathlib.Path(__file__).parent / "jsonfg_schemas" / "json-fg"
CONF = "http://www.opengis.net/spec/json-fg-1/1.0/conf/"
POLYHEDRA = ("Polyhedron", "MultiPolyhedron")
SHOW = 3  # examples printed per failed requirement


# ---------- loading ----------

def load(source: str):
    if source.startswith(("http://", "https://")):
        with urllib.request.urlopen(source, timeout=600) as r:
            return json.loads(r.read())
    return json.loads(pathlib.Path(source).read_text())


def schema_validator(root_type: str) -> Draft202012Validator:
    resources = []
    for f in SCHEMA_DIR.glob("*.json"):
        if f.name.endswith(".min.json"):
            continue
        schema = json.loads(f.read_text())
        resources.append((schema["$id"], Resource.from_contents(schema)))
    registry = Registry().with_resources(resources)
    main = "featurecollection.json" if root_type == "FeatureCollection" else "feature.json"
    return Draft202012Validator(registry.contents(f"https://schemas.opengis.net/json-fg/{main}"), registry=registry)


# ---------- helpers ----------

def positions(coords):
    """every position in a (nested) coordinate array"""
    if coords and isinstance(coords[0], (int, float)):
        yield coords
    else:
        for c in coords or []:
            yield from positions(c)


def polygons_of(geom: dict) -> list:
    """the polygons (lists of rings) of a geometry, whatever its type"""
    t, c = geom.get("type"), geom.get("coordinates") or []
    if t == "Polygon":
        return [c]
    if t == "MultiPolygon":
        return c
    if t == "Polyhedron":
        return [p for shell in c for p in shell]
    if t == "MultiPolyhedron":
        return [p for solid in c for shell in solid for p in shell]
    if t == "GeometryCollection":
        return [p for g in geom.get("geometries") or [] for p in polygons_of(g)]
    return []


def shells_of(geom: dict) -> list:
    if geom.get("type") == "Polyhedron":
        return geom.get("coordinates") or []
    if geom.get("type") == "MultiPolyhedron":
        return [shell for solid in geom.get("coordinates") or [] for shell in solid]
    return []


def crs_dimension(crs) -> int | None:
    """number of axes of a coordRefSys value: URI string, {"href": ...} object, or array (ad hoc compound CRS)"""
    if isinstance(crs, list):
        dims = [crs_dimension(c) for c in crs]
        return None if None in dims else sum(dims)
    if isinstance(crs, dict):
        crs = crs.get("href")
    if not isinstance(crs, str):
        return None
    parts = crs.rstrip("/").split("/")
    authority, code = parts[-3], parts[-1]
    if authority == "OGC" and code in ("CRS84", "CRS84h"):
        return 2 if code == "CRS84" else 3
    try:
        return len(CRS.from_authority(authority, code).axis_info)
    except Exception:
        return None


def nested_keys(node, key, path="$", root=True):
    """paths of every object below the root that has member `key`"""
    if isinstance(node, dict):
        if key in node and not root:
            yield f"{path}.{key}"
        for k, v in node.items():
            yield from nested_keys(v, key, f"{path}.{k}", False)
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from nested_keys(v, key, f"{path}[{i}]", False)


# ---------- the checks ----------

class Report:
    def __init__(self):
        self.results = {}  # requirement -> (title, [problems] or None when not applicable)

    def check(self, req: str, title: str, problems, applies=True):
        # problems None = not applicable; a requirement checked on several features collects all problems
        new = list(problems) if applies else None
        old = self.results.get(req, (title, None))[1]
        merged = old if new is None else new if old is None else old + new
        self.results[req] = (title, merged)

    def print(self):
        ok = True
        for req, (title, problems) in self.results.items():
            if problems is None:
                state = "n/a "
            elif problems:
                state, ok = "FAIL", False
            else:
                state = "PASS"
            print(f"  {state}  {req:<44} {title}")
            for p in (problems or [])[:SHOW]:
                print(f"          - {p}")
            if problems and len(problems) > SHOW:
                print(f"          ... {len(problems) - SHOW} more")
        return ok


def check_feature(r: Report, f: dict, path: str, root_crs, conforms: list):
    geometry, place = f.get("geometry"), f.get("place")

    # --- geometry member (always WGS 84, GeoJSON) ---
    if geometry:
        pos = list(positions(geometry.get("coordinates")))
        r.check("/req/core/geometry-wgs84 A", "geometry: longitude in [-180, 180]",
                [f"{path}.geometry {p}" for p in pos if not -180 <= p[0] <= 180])
        r.check("/req/core/geometry-wgs84 B", "geometry: latitude in [-90, 90]",
                [f"{path}.geometry {p}" for p in pos if not -90 <= p[1] <= 90])
        r.check("/req/core/coordinate-dimension A", "geometry: all positions have the same dimension",
                [] if len({len(p) for p in pos}) <= 1 else [f"{path}.geometry dimensions {sorted({len(p) for p in pos})}"])
        r.check("/req/core/geometry-no-jsonfg-extension A", "geometry: no coordRefSys / measures member",
                [f"{path}.geometry.{k}" for k in ("coordRefSys", "measures") if k in geometry])

    # --- place member ---
    if place:
        pos = list(positions(place.get("coordinates")))
        dims = {len(p) for p in pos}
        r.check("/req/core/coordinate-dimension B", "place: all positions have the same dimension",
                [] if len(dims) <= 1 else [f"{path}.place dimensions {sorted(dims)}"])

        # effective CRS of place: the root coordRefSys, else the default CRS84 (2D) / CRS84h (3D)
        in_crs84 = root_crs is None and "measures" not in place
        r.check("/req/core/place-geometries A", "place: a GeoJSON-type geometry is not in CRS84/CRS84h",
                [f"{path}.place is a {place.get('type')} without coordRefSys (= CRS84/CRS84h)"] if in_crs84 else [],
                applies=place.get("type") not in POLYHEDRA)

        if geometry:
            r.check("/req/core/fallback A", "place and geometry are not identical",
                    [f"{path}: place == geometry"] if place == geometry else [])

        # measures: a geometry has m values only if "measures": {"enabled": true} (clause 12, determine-m)
        has_m = any((o or {}).get("measures", {}).get("enabled") for o in (place, f))
        crs_dim = crs_dimension(root_crs) if root_crs else (max(dims) if dims else None)

        if place.get("type") in POLYHEDRA:
            want = {4} if has_m else {3}
            r.check("/req/polyhedra/coordinates A", "polyhedron positions have 3 values (4 with measures)",
                    [f"{path}.place has dimension {sorted(dims)}"] if dims - want else [])
            r.check("/req/polyhedra/coordinates B", "the CRS of a polyhedron has three dimensions",
                    [] if crs_dim == 3 else [f"{path}.place: CRS {root_crs!r} has {crs_dim} dimension(s)"])

            # /req/polyhedra/valid-geometry A: each shell is closed. Approximate test: every edge is shared by
            # exactly two polygons of the shell. A T-junction (an edge split in the neighbouring face) fails it
            # although the shell may be watertight, so failures here need a look before being called errors.
            bad = []
            for i, shell in enumerate(shells_of(place)):
                edges = {}
                for polygon in shell:
                    for ring in polygon:
                        for a, b in zip(ring, ring[1:]):
                            e = tuple(sorted((tuple(a), tuple(b))))
                            edges[e] = edges.get(e, 0) + 1
                open_edges = sum(1 for n in edges.values() if n != 2)
                if open_edges:
                    bad.append(f"{path}.place shell {i}: {open_edges} of {len(edges)} edges not shared by exactly 2 polygons")
            r.check("/req/polyhedra/valid-geometry A (closed)", "each shell is closed (edge test, see note)", bad)

        if has_m:
            want = (crs_dim or 0) + 1
            r.check("/req/measures/coordinates A", "with measures: CRS dimension + 1 values per position",
                    [f"{path}.place has dimension {sorted(dims)}, expected {want}"] if dims != {want} else [])
        else:
            r.check("/req/measures/coordinates A", "only applies to geometries with measures", [], applies=False)

    # --- rings of every polygon in geometry and place (GeoJSON RFC 7946 3.1.6, part of a valid geometry) ---
    for member, geom in (("geometry", geometry), ("place", place)):
        if not geom:
            continue
        bad = []
        for i, polygon in enumerate(polygons_of(geom)):
            for ring in polygon:
                if len(ring) < 4 or ring[0] != ring[-1]:
                    bad.append(f"{path}.{member} polygon {i}: {len(ring)} positions, closed={ring[0] == ring[-1] if ring else False}")
        polyhedron = geom.get("type") in POLYHEDRA
        req = "/req/polyhedra/valid-geometry A (rings)" if polyhedron else "/req/core/valid-geometry A (rings)"
        r.check(req, f"{member}: every ring is closed with >= 4 positions", bad)

    # --- time ---
    time = f.get("time") or {}
    stamps = [time.get("timestamp")] + [v for v in time.get("interval") or [] if v and "T" in v]
    r.check("/req/core/utc A", "timestamps in time use Z (UTC)",
            [f"{path}.time {s}" for s in stamps if s and not s.endswith("Z")])
    interval = time.get("interval")
    if interval and len(interval) == 2 and ".." not in interval:
        r.check("/req/core/interval D", "interval start is not after its end",
                [f"{path}.time.interval {interval}"] if interval[0] > interval[1] else [])

    # --- featureType (types-schemas) ---
    if CONF + "types-schemas" in conforms:
        r.check("/req/types-schemas/feature-type A", "a feature has featureType",
                [] if f.get("featureType") else [f"{path} has no featureType"])


def short(message: str) -> str:
    """jsonschema messages start with the whole offending value; keep the end, which says what is wrong"""
    return message if len(message) <= 160 else "..." + message[-120:]


def check_document(doc) -> bool:
    kind = doc.get("type")
    r = Report()

    # 1. official schemas
    errors = sorted(schema_validator(kind).iter_errors(doc), key=lambda e: list(e.absolute_path))
    r.check("/req/core/schema-valid A", "valid against the official JSON-FG schemas",
            [f"$.{'.'.join(map(str, e.absolute_path))}: {short(e.message)}" for e in errors])

    # 2. root-level requirements
    conforms = doc.get("conformsTo") or []
    r.check("/req/core/metadata A", "root has conformsTo", [] if "conformsTo" in doc else ["$ has no conformsTo"])
    r.check("/req/core/metadata B", "conformsTo includes core", [] if CONF + "core" in conforms else ["core missing"])
    r.check("/req/core/metadata C", "no conformsTo below the root", nested_keys(doc, "conformsTo"))
    r.check("/req/core/same-crs A", "coordRefSys only in the root object", nested_keys(doc, "coordRefSys"))

    features = (doc.get("features") or []) if kind == "FeatureCollection" else [doc]
    places = [f.get("place") or {} for f in features]
    uses_polyhedra = any(p.get("type") in POLYHEDRA for p in places)
    r.check("/req/polyhedra/metadata A", "conformsTo includes polyhedra when a polyhedron is used",
            [] if CONF + "polyhedra" in conforms else ["polyhedra missing"], applies=uses_polyhedra)
    uses_types = any(f.get("featureType") for f in features) or doc.get("featureType")
    r.check("/req/types-schemas/metadata A", "conformsTo includes types-schemas when featureType is used",
            [] if CONF + "types-schemas" in conforms else ["types-schemas missing"], applies=bool(uses_types))
    uses_measures = any(nested_keys({"x": doc}, "measures"))
    r.check("/req/measures/metadata A", "conformsTo includes measures when measures are used",
            [] if CONF + "measures" in conforms else ["measures missing"], applies=uses_measures)
    if kind == "FeatureCollection" and CONF + "types-schemas" in conforms:
        r.check("/req/types-schemas/feature-type B", "the collection or every feature has featureType",
                [] if doc.get("featureType") or all(f.get("featureType") for f in features)
                else ["some features have no featureType"])

    # 3. per feature
    for i, f in enumerate(features):
        check_feature(r, f, "$" if kind == "Feature" else f"$.features[{i}]", doc.get("coordRefSys"), conforms)

    ok = r.print()
    print("  not checked: polygon orientation (/req/polyhedra/valid-geometry A asks clients to be tolerant),"
          " shell intersections, full Simple Features validity")
    return ok


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    all_ok = True
    for source in sys.argv[1:]:
        doc = load(source)
        n = len(doc.get("features") or []) if doc.get("type") == "FeatureCollection" else None
        print(f"\n{source}  ({doc.get('type')}{f', {n} features' if n is not None else ''})")
        all_ok &= check_document(doc)
    print("\nALL REQUIREMENTS PASS" if all_ok else "\nSOME REQUIREMENTS FAIL (see FAIL above)")
    sys.exit(0 if all_ok else 1)
