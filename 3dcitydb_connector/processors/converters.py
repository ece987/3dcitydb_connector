### We define the logic of geometry converter FG-JSON <-> MESH DATA (serialization)

import json
import uuid
from typing import Any

### Blender stores the CRS as text; a compound CRS (JSON-FG array) is kept as its JSON text, e.g. '["…/3946", "…/5720"]'
def crs_to_text(crs) -> str:
    return json.dumps(crs) if isinstance(crs, list) else (crs or "")

def crs_from_text(text: str):
    return json.loads(text) if text and text.startswith("[") else text

def _collect_polyhedron_rings(node: dict) -> list:
    children = node.get("children")
    if children:
        rings = []
        for child in children:
            rings.extend(_collect_polyhedron_rings(child))
        return rings
    coordinates = node.get("coordinates")
    appearance_entry = _pick_appearance(node.get("appearance"))
    objectid = node.get("objectId") or node.get("objectid")
    # only polygons (rings of points) become faces; lines and points are skipped
    if coordinates and coordinates[0] and isinstance(coordinates[0], list) and isinstance(coordinates[0][0], list):
        return [(coordinates[0], appearance_entry, objectid)]  # outer ring only
    return []

# root "type" code of citydb.geometry_properties -> JSON-FG geometry type
GEOMETRY_TYPE = {
    6: "MultiPolygon",      # CompositeSurface
    8: "MultiPolygon",      # MultiSurface
    9: "Polyhedron",        # Solid
    10: "MultiPolyhedron",  # CompositeSolid
    11: "MultiPolyhedron",  # MultiSolid
}

# face_objectids: one stored polygon id per face (UPDATE), aligned with mesh_data["faces"]; None = invent ids (CREATE/REPLACE)
# lod: written on the root so the backend knows which geometry row to overwrite
# face_textures: per textured face a dict {uvs, tex_image_id | image_uri + mime_type (+ image_data)}, else None
# face_classes: per face the surface class tagged in Blender (e.g. 709 WallSurface), 0 = none (CREATE)
def mesh_to_place(mesh_data: dict, feature_id: str, geometry_type: int = 9,
                  face_objectids: list[str | None] | None = None, lod: int | None = None,
                  face_textures: list | None = None, face_classes: list[int] | None = None,
                  face_attributes: list[dict] | None = None, lineage: str | None = None) -> dict:

    vertices = mesh_data["vertices"]
    faces = mesh_data["faces"]
    origin = mesh_data["origin"]

    seen = set()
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

        if face_objectids is None:
            objectid = f"{feature_id}_{i}"
        else:
            # extrude/duplicate copies the id to new faces: the lowest index keeps it,
            # later copies and faces without an id get a fresh one
            objectid = face_objectids[i]
            if not objectid or objectid in seen:
                objectid = f"face_{uuid.uuid4()}"
            seen.add(objectid)
        leaf = {"type": 5, "objectid": objectid, "geometryIndex": i, "coordinates": [ring]}
        if face_objectids and face_objectids[i] and face_objectids[i] != objectid:
            leaf["split_from"] = face_objectids[i]  # piece of a stored face (subdivide, extrude): server adds it to that face's surface
        if face_textures and face_textures[i]:
            texture = dict(face_textures[i])
            uvs = texture.pop("uvs")
            # same shape as a fetched appearance entry; the UV ring is closed like the coordinate ring
            leaf["appearance"] = [{**texture, "texture_mapping": [uvs + [uvs[0]]]}]
        if face_classes and face_classes[i]:
            leaf["objectclass_id"] = face_classes[i]  # the server makes this face part of a child surface
            if face_attributes:
                leaf["attributes"] = face_attributes[i]  # ... and stores these on that surface
        leaves.append(leaf)

    # only a Solid wraps its polygons in a shell (6); surfaces hold them directly
    if geometry_type == 9:
        root = {"type": 9, "children": [{"type": 6, "children": leaves}]}
    else:
        root = {"type": geometry_type, "children": leaves}
    if lod is not None:
        root["lod"] = lod
    if lineage:
        root["lineage"] = lineage  # where this LOD comes from: stored on its surfaces

    # JSON-FG geometry for validators and other clients (the server reads "geometries"):
    # a Polyhedron is one shell of polygons, a MultiPolygon the polygons themselves.
    # No coordRefSys here: JSON-FG allows it only on the root object (/req/core/same-crs A).
    place_type = GEOMETRY_TYPE.get(geometry_type, "Polyhedron")
    polygons = [leaf["coordinates"] for leaf in leaves]
    return {
        "type": place_type,
        "coordinates": [polygons] if place_type == "Polyhedron" else polygons,
        "geometries": [root],
    }

### A ring can carry several appearance entries (front/back, themes); Blender shows one.
# Texture beats color. Textures have is_front=None, so test "is not False", not "== True".
def _pick_appearance(entries: list | None) -> dict | None:
    if not entries:
        return None
    for entry in entries:
        if entry.get("tex_image_id") is not None:
            return entry
    for entry in entries:
        if entry.get("is_front") is not False:
            return entry
    return None


# origin: real-world point subtracted from every vertex; None = use the first vertex
def fgjson_to_mesh(fgjson_geometry: dict[str, Any], origin: list[float] | None = None) -> dict[str, Any]:

    geom_type = fgjson_geometry.get("type")

    if geom_type == "Polyhedron":
        # place.geometries is a recursive tree (type/children/coordinates), not flat GeoJSON
        polygons = []
        for geom_node in fgjson_geometry.get("geometries", []):
            polygons.extend(_collect_polyhedron_rings(geom_node))

    elif geom_type == "GeometryCollection":
        # PolyhedralSurface comes through as GeometryCollection of Polygons
        polygons = [
            (g["coordinates"][0], None, None)  # outer ring only, no appearance
            for g in fgjson_geometry["geometries"]
            if g["type"] == "Polygon"
        ]

    elif geom_type == "MultiPolygon":
        polygons = [(poly[0], None, None) for poly in fgjson_geometry["coordinates"]]

    elif geom_type == "Polygon":
        polygons = [(fgjson_geometry["coordinates"][0], None, None)]

    else:
        raise ValueError(f"Unsupported geometry type: {geom_type}")

    return _build_mesh_data(polygons, origin)



# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _build_mesh_data(polygons: list[tuple], origin: list[float] | None = None) -> dict[str, Any]:
    """
    Takes a list of (ring, appearance_entry, objectid) tuples, ring = list of [x, y, z] coords,
    and packs them into a deduplicated vertex + face structure.
    face_appearance[i] and face_objectids[i] always belong to faces[i].
    """
    all_verts: list[tuple[float, float, float]] = []
    faces: list[list[int]] = []
    face_appearance: list[dict | None] = []
    face_objectids: list[str | None] = []

    # Collect all raw verts first so we can compute a stable origin
    raw_rings = []
    raw_extras = []  # (appearance, objectid) per ring, same index as raw_rings
    for ring, entry, objectid in polygons:
        # GeoJSON rings close on themselves (last == first) — drop the last
        coords = ring[:-1] if ring[0] == ring[-1] else ring
        pts = [(c[0], c[1], c[2] if len(c) > 2 else 0.0) for c in coords]
        raw_rings.append(pts)
        raw_extras.append((_face_appearance(entry), objectid))

    origin = tuple(origin) if origin is not None else _compute_origin(raw_rings)

    # Now build verts and faces with origin subtracted
    vert_map: dict[tuple[float, float, float], int] = {}

    for ring_pts, (appearance, objectid) in zip(raw_rings, raw_extras):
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

        # appended together, so a skipped ring never shifts the other lists
        if len(face_indices) >= 3:
            faces.append(face_indices)
            face_appearance.append(appearance)
            face_objectids.append(objectid)

    return {
        "vertices": [list(v) for v in all_verts],
        "faces": faces,
        "face_appearance": face_appearance,
        "face_objectids": face_objectids,
        "origin": list(origin),
    }


def _face_appearance(entry: dict | None) -> dict | None:
    """
    Reduces a picked appearance entry to what Blender needs for one face.
    UV ring is closed like the coordinate ring, so the last pair is dropped the same way.
    """
    if entry is None:
        return None
    uvs = None
    mapping = entry.get("texture_mapping")
    if mapping and mapping[0]:  # broken source data can have an empty UV ring: the face stays untextured
        ring_uvs = mapping[0]  # outer ring only, matching the coordinates
        uvs = ring_uvs[:-1] if ring_uvs[0] == ring_uvs[-1] else ring_uvs
    return {
        "tex_image_id": entry.get("tex_image_id"),
        "uvs": uvs,
        "diffuse_color": entry.get("diffuse_color"),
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
