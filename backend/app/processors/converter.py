### Coverting the endcodings ###

from functools import lru_cache
from pyproj import Transformer

# one transformer per source CRS; building one is slow, so they're cached
@lru_cache
def _to_wgs84(srid: int) -> Transformer:
    return Transformer.from_crs(f"EPSG:{srid}", "EPSG:4326", always_xy=True)

def polygons_of(geometry: dict) -> list:
    
    if geometry["type"] == "GeometryCollection":
        return [g["coordinates"] for g in geometry["geometries"] if g["type"] == "Polygon"]
    if geometry["type"] == "MultiPolygon":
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

def geometry_to_wgs84(geometry: dict, srid: int) -> dict:
    transformer = _to_wgs84(srid)
    polygons = [
        [
            [list(transformer.transform(pt[0], pt[1])) + list(pt[2:]) for pt in ring]
            for ring in polygon
        ]
        for polygon in polygons_of(geometry)
    ]
    return {"type": "MultiPolygon", "coordinates": polygons}

def geojson_to_fgjson(geometry: dict, crs: str) -> dict:
    result = {"type": geometry["type"], "coordRefSys": crs}
    if geometry["type"] == "GeometryCollection":
        result["geometries"] = geometry["geometries"]
    else:
        result["coordinates"] = geometry["coordinates"]
    return result

def fgjson_to_geojson(place: dict) -> dict:
    return {
        "type": place["type"],
        "coordinates": place["coordinates"]   # strip coordRefSys back out
    }

def _collect_polygon_coordinates(node: dict) -> list:
    polygons = []
    if node.get("coordinates") is not None:
        polygons.append(node["coordinates"])
    for child in node.get("children") or []:
        polygons.extend(_collect_polygon_coordinates(child))
    return polygons

def place_to_geojson(place: dict) -> dict:
    polygons = []
    for geometry in place["geometries"]:
        polygons.extend(_collect_polygon_coordinates(geometry))
    return {"type": "MultiPolygon", "coordinates": polygons}

