import json
from app.database.queries import fetch_item, fetch_collection, fetch_collection_count
from app.models.feature import Feature, FeatureCollection
from app.processors.converter import geometry_to_wgs84, polygons_of, merge_geometry_tree, _collect_polygon_coordinates
from app.models.collection import COLLECTIONS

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

### I re-unite each geometry (WKT leaf) with its geometry_properties.
def _build_place(geometry_rows: list) -> dict:

    geometries = []
    for geo_row in geometry_rows or []:
        rings = polygons_of(geo_row["geometry"])
        geometries.append(merge_geometry_tree(geo_row["properties"], rings))

    polygons = []
    for geom in geometries:
        polygons.extend(_collect_polygon_coordinates(geom))

    return {"type": "Polyhedron", "geometries": geometries, "coordinates": [polygons]}

### Sub-features related via property.val_feature_id (depth 0 is the feature itself, skip it).
### link is left unset for now.
def _build_topological(hierarchy: list) -> list[dict]:
    return [
        {"type": h["classname"], "objectid": h["objectid"], "link": None}
        for h in hierarchy
        if h["depth"] > 0
    ]

### Shared row -> Feature assembly, used by both single-item and collection fetches ##
def _feature_from_row(row: dict) -> Feature:
    geometry = row["geometry"] if isinstance(row["geometry"], dict) else json.loads(row["geometry"])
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

    return Feature(
        id=row["gmlid"],
        conformsTo=CONFORMS_TO,
        coordRefSys="https://www.opengis.net/def/crs/EPSG/0/2056",
        featureType=OBJECTCLASS_TO_NAME.get(row["objectclass_id"]),
        geometry=geometry_to_wgs84(geometry),
        feature={
            "objectid": row["gmlid"],
            "envelope": envelope,
            "objectclass_id": row["objectclass_id"],
            "last_modification_date": str(row["last_modification_date"]) if row["last_modification_date"] else None,
            "updating_person": row["updating_person"],
            "reason_for_update": row["reason_for_update"],
            "creation_date": str(row["creation_date"]) if row["creation_date"] else None,
            "termination_date": str(row["termination_date"]) if row["termination_date"] else None,
        },
        place=_build_place(geometry_rows),
        topological=_build_topological(hierarchy),
        properties=properties,
    )

## For a Single Feature ##
async def get_feature(collection_id: str, object_id : str):
    row = await fetch_item(collection_id, object_id) #db response directly lands here as geojson

    if row is None:
        return None

    return _feature_from_row(row)

## For Collections ##
async def get_collection(collection_id: str, bbox=None, limit: int = 1000, offset: int = 0, base_url: str = ""):

    collection = COLLECTIONS.get(collection_id)
    if collection is None:
        raise ValueError(f"Unknown Collection: {collection_id}")

    rows = await fetch_collection(collection_id, bbox, limit, offset)
    number_matched = await fetch_collection_count(collection_id, bbox)

    features = []
    for row in rows:
        try:
            features.append(_feature_from_row(row))
        except (ValueError, KeyError) as e:
            print(f"Skipping {row['gmlid']}: {e}")
            continue

    return FeatureCollection(
        features=features,
        numberReturned=len(features),
        numberMatched=number_matched,
        links=[{"rel": "self", "type": "application/geo+json", "href": f"{base_url}/collections/{collection_id}/items"}],
    )

