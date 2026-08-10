### We define the logic of geometry converter FG-JSON <-> MESH DATA (serialization)

from typing import Any

def _collect_polyhedron_rings(node: dict) -> list:
    children = node.get("children")
    if children:
        rings = []
        for child in children:
            rings.extend(_collect_polyhedron_rings(child))
        return rings
    coordinates = node.get("coordinates")
    if coordinates:
        return [coordinates[0]]  # outer ring only
    return []

def mesh_to_place(mesh_data: dict, feature_id: str, crs: str = "https://www.opengis.net/def/crs/EPSG/0/2056") -> dict:

    vertices = mesh_data["vertices"]
    faces = mesh_data["faces"]
    origin = mesh_data["origin"]

    leaves = []
    for i, face in enumerate(faces):
        # add origin back to each vertex (reverse the origin subtraction)
        ring = [
            [vertices[j][0] + origin[0],
             vertices[j][1] + origin[1],
             vertices[j][2] + origin[2]]
            for j in face
        ]
        ring.append(ring[0])  # close the ring (GeoJSON convention)

        objectid = f"{feature_id}_{i}"
        leaves.append({"type": 5, "objectid": objectid, "geometryIndex": i, "coordinates": [ring]})

    return {
        "type": "Polyhedron",
        "geometries": [
            {"type": 9, "children": [
                {"type": 6, "children": leaves}
            ]}
        ],
        "coordRefSys": crs
    }
    


def fgjson_to_mesh(fgjson_geometry: dict[str, Any]) -> dict[str, Any]:

    geom_type = fgjson_geometry.get("type")

    if geom_type == "Polyhedron":
        # place.geometries is a recursive tree (type/children/coordinates), not flat GeoJSON
        polygons = []
        for geom_node in fgjson_geometry.get("geometries", []):
            polygons.extend(_collect_polyhedron_rings(geom_node))

    elif geom_type == "GeometryCollection":
        # PolyhedralSurface comes through as GeometryCollection of Polygons
        polygons = [
            g["coordinates"][0]  # outer ring only
            for g in fgjson_geometry["geometries"]
            if g["type"] == "Polygon"
        ]

    elif geom_type == "MultiPolygon":
        polygons = [poly[0] for poly in fgjson_geometry["coordinates"]]

    elif geom_type == "Polygon":
        polygons = [fgjson_geometry["coordinates"][0]]

    else:
        raise ValueError(f"Unsupported geometry type: {geom_type}")

    return _build_mesh_data(polygons)

def mesh_to_fgjson(mesh_data: dict, crs: str = "https://www.opengis.net/def/crs/EPSG/0/2056") -> dict:
    vertices = mesh_data["vertices"]
    faces = mesh_data["faces"]
    origin = mesh_data["origin"]

    polygons = []
    for face in faces:
        # add origin back to each vertex (reverse the origin subtraction)
        ring = [
            [vertices[i][0] + origin[0],
             vertices[i][1] + origin[1],
             vertices[i][2] + origin[2]]
            for i in face
        ]
        ring.append(ring[0])  # close the ring (GeoJSON convention)
        polygons.append([ring])

    return {
        "type": "MultiPolygon", # based o fgjson this should be Polyhedral or Multipolygon
        "coordinates": polygons,
        "coordRefSys": crs
    }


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
    return (first[0], first[1], first[2])
