### Coverting the endcodings ###

from functools import lru_cache
from pyproj import Transformer

# one transformer per source CRS; building one is slow, so they're cached
@lru_cache
def _to_wgs84(srid: int) -> Transformer:
    return Transformer.from_crs(f"EPSG:{srid}", "EPSG:4326", always_xy=True)

# the parts of a geometry in geometryIndex order: polygons, or lines/points for curves and point sets
def polygons_of(geometry: dict) -> list:

    if geometry["type"] == "GeometryCollection":
        return [g["coordinates"] for g in geometry["geometries"] if g["type"] == "Polygon"]
    if geometry["type"] in ("MultiPolygon", "MultiLineString", "MultiPoint"):
        return geometry["coordinates"]
    if geometry["type"] == "Polygon":
        return [geometry["coordinates"]]
    return []

def merge_geometry_tree(properties: dict, rings: list) -> dict:

    merged = dict(properties)
    if "geometryIndex" in properties:
        merged["coordinates"] = rings[properties["geometryIndex"]]
    if "children" in properties:
        merged["children"] = [merge_geometry_tree(child, rings) for child in properties["children"]]
    return merged

# transforms every point however deeply it's nested, so it works for points, lines and polygons alike
def _transform(coords: list, transformer: Transformer) -> list:
    if isinstance(coords[0], (int, float)):
        return list(transformer.transform(coords[0], coords[1])) + list(coords[2:])
    return [_transform(c, transformer) for c in coords]

# JSON-FG needs every ring closed with >= 4 positions; a broken polygon in the source data
# (e.g. a 2-point "ring") is left out of the JSON-FG coordinates. It stays in place.geometries with its objectId.
def valid_polygons(polygons: list) -> list:
    return [p for p in polygons if all(len(ring) >= 4 for ring in p)]

def geometry_to_wgs84(geometry: dict, srid: int) -> dict:
    if geometry["type"] in ("GeometryCollection", "MultiPolygon"):
        geometry = {"type": "MultiPolygon", "coordinates": valid_polygons(polygons_of(geometry))}
    return {"type": geometry["type"], "coordinates": _transform(geometry["coordinates"], _to_wgs84(srid))}

def _collect_polygon_coordinates(node: dict) -> list:
    polygons = []
    if node.get("coordinates") is not None:
        polygons.append(node["coordinates"])
    for child in node.get("children") or []:
        polygons.extend(_collect_polygon_coordinates(child))
    return polygons
