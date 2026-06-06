# We define the logic of geometry converter WKT <-> GeoJSON (serialization)
# First I'll start with the safest way JSON as encoding.
# Once we succeed, I will shoot my shot with JSON FG

# services/geometry.py
"""
Converts PostGIS GeoJSON output (PolyhedralSurface → GeometryCollection of Polygons)
into a clean, Blender-ready vertex/face structure.

CRS: EPSG:25832 (UTM zone 32N) — coordinates in meters.
The origin offset is computed per feature so Blender receives
manageable floats rather than full UTM easting/northing values.
"""

from typing import Any


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def geojson_to_mesh_data(geojson_geometry: dict[str, Any]) -> dict[str, Any]:
    """
    Entry point. Takes a GeoJSON geometry dict (as returned by ST_AsGeoJSON)
    and returns a dict ready to serialize and send to Blender:

    {
        "vertices": [[x, y, z], ...],   # local coords, origin subtracted
        "faces":    [[i, i, i, i], ...], # vertex index lists per face
        "origin":   [x, y, z]           # UTM origin that was subtracted
    }
    """
    geom_type = geojson_geometry.get("type")

    if geom_type == "GeometryCollection":
        # PolyhedralSurface comes through as GeometryCollection of Polygons
        polygons = [
            g["coordinates"][0]  # outer ring only
            for g in geojson_geometry["geometries"]
            if g["type"] == "Polygon"
        ]

    elif geom_type == "MultiPolygon":
        polygons = [poly[0] for poly in geojson_geometry["coordinates"]]

    elif geom_type == "Polygon":
        polygons = [geojson_geometry["coordinates"][0]]

    else:
        raise ValueError(f"Unsupported geometry type: {geom_type}")

    return _build_mesh_data(polygons)


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _build_mesh_data(polygons: list[list[list[float]]]) -> dict[str, Any]:
    """
    Takes a list of polygon rings (each a list of [x, y, z] coords)
    and packs them into a deduplicated vertex + face structure.
    """
    all_verts: list[tuple[float, float, float]] = []
    faces: list[list[int]] = []

    # Collect all raw verts first so we can compute a stable origin
    raw_rings = []
    for ring in polygons:
        # GeoJSON rings close on themselves (last == first) — drop the last
        coords = ring[:-1] if ring[0] == ring[-1] else ring
        pts = [(c[0], c[1], c[2] if len(c) > 2 else 0.0) for c in coords]
        raw_rings.append(pts)

    origin = _compute_origin(raw_rings)

    # Now build verts and faces with origin subtracted
    vert_map: dict[tuple[float, float, float], int] = {}

    for ring_pts in raw_rings:
        face_indices = []
        for pt in ring_pts:
            local = (
                pt[0] - origin[0],
                pt[1] - origin[1],
                pt[2] - origin[2],
            )
            if local not in vert_map:
                vert_map[local] = len(all_verts)
                all_verts.append(local)
            face_indices.append(vert_map[local])

        if len(face_indices) >= 3:
            faces.append(face_indices)

    return {
        "vertices": [list(v) for v in all_verts],
        "faces": faces,
        "origin": list(origin),
    }


def _compute_origin(rings: list[list[tuple[float, float, float]]]) -> tuple[float, float, float]:
    """
    Uses the first vertex of the first face as the local origin.
    This keeps all coordinates small (offsets in meters from that point)
    without needing to compute a centroid.
    """
    if not rings or not rings[0]:
        return (0.0, 0.0, 0.0)
    first = rings[0][0]
    return (first[0], first[1], 0.0)  # keep Z absolute (ground = 0)
