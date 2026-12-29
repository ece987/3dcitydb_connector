import json
from datetime import timezone
from app.database.queries import fetch_item, fetch_collection, fetch_collection_count, fetch_texture, NotFound
from app.models.feature import Feature, FeatureCollection
from app.processors.converter import geometry_to_wgs84, polygons_of, merge_geometry_tree, _collect_polygon_coordinates, valid_polygons
from app.models.collection import COLLECTIONS
from app.database.connection import get_srid, crs_uri

###====== FOR ITEMS ======###
###=======================###

### In here geojson format coming from DB response is being turned into FG-JSON object
## GET METHOD ##

CONFORMS_TO = [
    "http://www.opengis.net/spec/json-fg-1/1.0/conf/core",
    "http://www.opengis.net/spec/json-fg-1/1.0/conf/types-schemas",
    "http://www.opengis.net/spec/json-fg-1/1.0/conf/polyhedra",
]

OBJECTCLASS_TO_NAME = {c["objectclass_id"]: c["name"] for c in COLLECTIONS.values()}

# root "type" code of citydb.geometry_properties -> JSON-FG geometry type
GEOMETRY_TYPE = {
    1: "Point",
    2: "MultiPoint",
    3: "LineString",
    4: "MultiLineString",   # MultiCurve, e.g. lod0MultiCurve
    5: "Polygon",
    6: "MultiPolygon",      # CompositeSurface
    7: "MultiPolygon",      # TriangulatedSurface (TIN): triangles are polygons
    8: "MultiPolygon",      # MultiSurface
    9: "Polyhedron",        # Solid
    10: "MultiPolyhedron",  # CompositeSolid
    11: "MultiPolyhedron",  # MultiSolid
}

### I re-unite each geometry (WKT leaf) with its geometry_properties.
def _build_place(geometry_rows: list) -> dict | None:

    geometries = []
    appearance = []
    for geo_row in geometry_rows or []:
        rings = polygons_of(geo_row["geometry"])
        tree = merge_geometry_tree(geo_row["properties"], rings)
        tree["lod"] = geo_row["lod"]
        tree["lod_name"] = geo_row["lod_name"]
        # root becomes a JSON-FG geometry; the citydb code is kept so push writes the same type back
        tree["geometry_type"] = tree.get("type")
        tree["type"] = GEOMETRY_TYPE.get(tree["geometry_type"])
        tree["stored_type"] = geo_row.get("stored_type") or tree["geometry_type"]  # what an UPDATE has to fit
        tree["coordinates"] = _root_coordinates(tree)
        # appearance rows are keyed by ring objectid - hang each one on its polygon
        by_objectid = {}
        for entry in geo_row.get("appearance") or []:
            by_objectid.setdefault(entry.get("objectid"), []).append(entry)
        _attach_appearance(tree, by_objectid)
        geometries.append(tree)
        appearance.extend(e for entries in by_objectid.values() for e in entries)

    # JSON-FG allows no Polyhedron inside a GeometryCollection, so place is one geometry:
    # the most detailed LOD. Every LOD stays in "geometries" (extension member, ignored by the schema).
    if not geometries:
        return None  # JSON-FG: no place geometry -> "place": null
    primary = max(geometries, key=lambda g: g["lod"] if g["lod"] is not None else -1)
    return {"type": primary["type"], "geometries": geometries,
            "coordinates": primary["coordinates"], "appearance": appearance}

### JSON-FG coordinates of one root, nested by its type:
### MultiPolygon = polygons, Polyhedron = shells > polygons, MultiPolyhedron = solids > shells > polygons.
### citydb keeps children flat; a child points to its shell/solid by its index in "parent".
def _root_coordinates(tree: dict) -> list | None:
    code = tree["geometry_type"]
    children = tree.get("children") or []

    def polygons_under(k):
        found = []
        for child in children:
            if child.get("coordinates") is None:
                continue
            p = child.get("parent")
            while p is not None and p != k:
                p = children[p].get("parent")
            if p == k:
                found.append(child["coordinates"])
        return valid_polygons(found)

    def parts_of(k):  # non-polygon children directly under k (None = under the root)
        return [i for i, c in enumerate(children) if c.get("parent") == k and c.get("geometryIndex") is None]

    if code in (1, 3, 5):  # single point / line / polygon
        return tree.get("coordinates")
    if code in (2, 4):  # collections of points / lines
        return _collect_polygon_coordinates(tree)
    if code in (6, 7, 8):  # collections of polygons (broken ones left out, see valid_polygons)
        return valid_polygons(_collect_polygon_coordinates(tree))
    if code == 9:
        return [polygons_under(shell) for shell in parts_of(None)] or [valid_polygons(_collect_polygon_coordinates(tree))]
    if code in (10, 11):
        return [[polygons_under(shell) for shell in parts_of(solid)] for solid in parts_of(None)]
    return None

### Hang appearance on each polygon leaf; a ring with none stays null.
### Entries also get the geometryIndex so Blender can address the face positionally.
def _attach_appearance(node: dict, by_objectid: dict) -> None:
    if node.get("geometryIndex") is not None:
        oid = node.get("objectId") or node.get("objectid")
        entries = by_objectid.get(oid)
        if entries:
            for entry in entries:
                entry["geometryIndex"] = node["geometryIndex"]
        node["appearance"] = entries or None
    for child in node.get("children") or []:
        _attach_appearance(child, by_objectid)

### A feature without own geometry (shape stored in its child surfaces) would get "geometry": null,
### which GeoJSON clients like QGIS can't draw. Its place already holds those child polygons:
### flatten them into one MultiPolygon (a copy; place itself is not changed).
def _place_polygons(place: dict | None) -> dict | None:
    depth = {"MultiPolygon": 0, "Polyhedron": 1, "MultiPolyhedron": 2}.get(place["type"]) if place else None
    if depth is None or not place.get("coordinates"):
        return None
    polygons = place["coordinates"]
    for _ in range(depth):  # Polyhedron: shells > polygons; MultiPolyhedron: solids > shells > polygons
        polygons = [p for part in polygons for p in part]
    return {"type": "MultiPolygon", "coordinates": polygons} if polygons else None

### Sub-features related via property.val_feature_id (depth 0 is the feature itself, skip it).
### role = property.name, relation_type = property.val_relation_type, parent = the feature holding that property.
### link is left unset for now (not part of the 3DCityDB schema).
def _build_topological(hierarchy: list) -> list[dict]:
    return [
        {"type": h["classname"], "objectid": h["objectid"], "role": h["role"],
         "relation_type": h["relation_type"], "parent_objectid": h["parent_objectid"], "link": None}
        for h in hierarchy
        if h["depth"] > 0
    ]

### Shared row -> Feature assembly, used by both single-item and collection fetches ##
def _feature_from_row(row: dict, srid: int) -> Feature:
    geometry = row["geometry"]  # NULL when the feature has no geometry of its own
    if isinstance(geometry, str):
        geometry = json.loads(geometry)
    geometry_rows = row["geometry_rows"] if isinstance(row["geometry_rows"], list) else json.loads(row["geometry_rows"] or "[]")
    # fetch_collection rows don't compute a hierarchy at all - only fetch_item does
    hierarchy = row.get("hierarchy") or []
    if isinstance(hierarchy, str):
        hierarchy = json.loads(hierarchy)
    properties = row["properties"] if isinstance(row["properties"], list) else json.loads(row["properties"])
    properties = {p["name"]: p["value"] for p in properties}

    envelope = row["envelope"]
    if envelope and any(v is None for v in envelope):
        envelope = None

    # fetch_collection doesn't select addresses; fetch_item does
    address = row.get("address") or []
    if isinstance(address, str):
        address = json.loads(address)

    def _ts(key):
        # JSON-FG timestamps are UTC with "Z", e.g. 2024-03-01T10:00:00Z (schema pattern in time.json)
        return row[key].astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ") if row.get(key) else None

    # valid_from/valid_to are real-world validity -> JSON-FG "time"; open ends are ".."
    valid_from, valid_to = _ts("valid_from"), _ts("valid_to")
    time = {"interval": [valid_from or "..", valid_to or ".."]} if (valid_from or valid_to) else None

    place = _build_place(geometry_rows)
    geometry = geometry or _place_polygons(place)  # no own geometry -> WGS84 shape from the child polygons

    return Feature(
        id=row["gmlid"],
        conformsTo=CONFORMS_TO,
        coordRefSys=crs_uri(srid),
        featureType=OBJECTCLASS_TO_NAME.get(row["objectclass_id"]) or row["classname"],  # unknown (ADE) class: 3DCityDB's own name
        geometry=geometry_to_wgs84(geometry, srid) if geometry else None,
        # citydb.feature columns
        feature={
            "objectid": row["gmlid"],
            "envelope": envelope,
            "objectclass_id": row["objectclass_id"],
            "identifier": row.get("identifier"),
            "identifier_codespace": row.get("identifier_codespace"),
            "lineage": row.get("lineage"),
            "last_modification_date": _ts("last_modification_date"),
            "updating_person": row["updating_person"],
            "reason_for_update": row["reason_for_update"],
            "creation_date": _ts("creation_date"),
            "termination_date": _ts("termination_date"),
        },
        time=time,
        # 3DCityDB metadata schema (CRS, class, namespace, ADE) + the change log of this feature
        metadata={**_json(row.get("db_metadata"), {}), "log": _json(row.get("log"), [])},
        place=place,
        topological=_build_topological(hierarchy),
        # only a single fetch computes these; none found -> null
        object_to_object=[{"relation": r["relation"], "type": r["classname"], "objectid": r["objectid"]}
                          for r in row.get("object_relations") or []] or None,
        properties=properties,
        address=address,
    )

# asyncpg returns json columns as text; NULL (no rows) -> the empty default
def _json(value, empty):
    if isinstance(value, str):
        value = json.loads(value)
    return value or empty

## For a Single Feature ##
async def get_feature(collection_id: str, object_id : str):
    row = await fetch_item(collection_id, object_id) #db response directly lands here as geojson

    if row is None:
        raise NotFound(f"Feature not found: {object_id}")

    return _feature_from_row(row, await get_srid())

async def get_texture(tex_image_id: int):
    row = await fetch_texture(tex_image_id)
    if row is None:
        return None

    return row

## For Collections ##
async def get_collection(collection_id: str, bbox=None, limit: int = 1000, offset: int = 0, base_url: str = ""):

    collection = COLLECTIONS.get(collection_id)
    if collection is None:
        raise NotFound(f"Unknown collection: {collection_id}")

    rows = await fetch_collection(collection_id, bbox, limit, offset)
    number_matched = await fetch_collection_count(collection_id, bbox)

    srid = await get_srid()
    features = []
    for row in rows:
        try:
            features.append(_feature_from_row(row, srid))
        except (ValueError, KeyError) as e:
            print(f"Skipping {row['gmlid']}: {e}")
            continue

    return FeatureCollection(
        conformsTo=CONFORMS_TO,
        coordRefSys=crs_uri(srid),
        features=features,
        numberReturned=len(features),
        numberMatched=number_matched,
        links=[{"rel": "self", "type": "application/geo+json", "href": f"{base_url}/collections/{collection_id}/items"}],
    )

