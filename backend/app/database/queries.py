import base64
import json
import re
from collections import Counter
from datetime import date, datetime
from itertools import product
from app.database.connection import get_pool
from app.models.collection import COLLECTIONS
from typing import Any
from fastapi import HTTPException

# raised when a collection, feature or LOD doesn't exist; main.py turns it into HTTP 404
class NotFound(Exception):
    pass


### CHANGE LOG ###
# 3DCityDB has no log table, so the server adds one (once, at startup). Keyed by objectid, not by feature.id:
# a deleted feature's log stays readable, and a feature created again with the same id continues it.
async def ensure_log_table():
    pool = await get_pool()
    async with pool.acquire() as conn:
        await conn.execute("""
            CREATE TABLE IF NOT EXISTS citydb.blender_log (
                id        serial PRIMARY KEY,
                objectid  text NOT NULL,
                time      timestamptz NOT NULL DEFAULT now(),
                operation text NOT NULL,
                message   text,
                person    text,
                steps     jsonb);
            CREATE INDEX IF NOT EXISTS blender_log_objectid ON citydb.blender_log (objectid);""")


async def write_log(objectid: str, operation: str, message: str, person: str | None, steps: list[str]):
    pool = await get_pool()
    async with pool.acquire() as conn:
        await conn.execute("""INSERT INTO citydb.blender_log (objectid, operation, message, person, steps)
                              VALUES ($1, $2, $3, $4, $5::jsonb)""",
                           objectid, operation, message, person, json.dumps(steps))

### GET ####
### Calling items in the Blender scene

# bbox (WGS84 lon/lat) tested against the feature's envelope, so each feature is matched once.
# "&&" compares bounding boxes: works for any envelope type (also PolyhedralSurface, which ST_Intersects rejects)
def _bbox_filter(bbox: list[float] | None) -> str:
    if not bbox:
        return ""
    return f"""AND f.envelope &&
        ST_Transform(ST_MakeEnvelope({bbox[0]}, {bbox[1]}, {bbox[2]}, {bbox[3]}, 4326), (SELECT srid FROM citydb.database_srs))"""

### fetch_items query the objectclass_id from citydb we can list what does the city model includes
async def fetch_collection(collection_id: str, bbox: list[float] | None = None, limit: int = 1000, offset: int = 0) -> list[dict]:
    pool = await get_pool()

    collection = COLLECTIONS.get(collection_id)
    if collection is None:
         raise NotFound(f"Unknown collection: {collection_id}")

    objectclass_id = collection["objectclass_id"]

    # same query as a single fetch, so every feature comes once, with all LODs and textures
    query = FEATURE_SELECT + f"""
        WHERE f.objectclass_id = {objectclass_id} {_bbox_filter(bbox)}
        ORDER BY f.id
        LIMIT {limit} OFFSET {offset}
    """

    async with pool.acquire() as conn:
        rows = await conn.fetch(query)
    return [dict(r) for r in rows]



### object classes present in the DB -> whether they are top-level (a standalone object like Building)
### or only part of another feature (like WallSurface)
async def fetch_avaliable_objectclasses(collection_id: str | None = None) -> dict[int, bool]:
    pool = await get_pool()

    query = """
    SELECT oc.id, oc.is_toplevel
    FROM citydb.objectclass oc
    WHERE oc.id IN (SELECT DISTINCT objectclass_id FROM citydb.feature)"""

    async with pool.acquire() as conn:
        rows = await conn.fetch(query)
    return {r["id"]: bool(r["is_toplevel"]) for r in rows}
        
### fetch_collection_count returns the total number of matching features, ignoring limit/offset
async def fetch_collection_count(collection_id: str, bbox: list[float] | None = None) -> int:
    pool = await get_pool()

    collection = COLLECTIONS.get(collection_id)
    if collection is None:
        raise NotFound(f"Unknown collection: {collection_id}")

    objectclass_id = collection["objectclass_id"]

    query = f"""
        SELECT COUNT(*) AS total
        FROM citydb.feature f
        WHERE f.objectclass_id = {objectclass_id} {_bbox_filter(bbox)}
    """

    async with pool.acquire() as conn:
        row = await conn.fetchrow(query)
    return row["total"]

### fetch_extent computes the WGS84 bounding box of a collection, used for OGC API extent metadata
async def fetch_extent(collection_id: str) -> list[float] | None:
    pool = await get_pool()

    collection = COLLECTIONS.get(collection_id)
    if collection is None:
        return None

    objectclass_id = collection["objectclass_id"]

    query = f"""
        SELECT ST_XMin(bbox) AS minx, ST_YMin(bbox) AS miny,
               ST_XMax(bbox) AS maxx, ST_YMax(bbox) AS maxy
        FROM (
            -- envelope, not geometry_data: LOD3 buildings keep their geometry on child surfaces
            SELECT ST_Extent(ST_Transform(f.envelope, 4326)) AS bbox
            FROM citydb.feature f
            WHERE f.objectclass_id = {objectclass_id}
        ) sub
    """

    async with pool.acquire() as conn:
        row = await conn.fetchrow(query)

    if row is None or row["minx"] is None:
        return None
    return [row["minx"], row["miny"], row["maxx"], row["maxy"]]

### fetch_texture returns the raw image file of one tex_image row.
# JSON-FG only carries tex_image_id per ring; Blender downloads the image separately by that id.
async def fetch_texture(tex_image_id: int) -> dict | None:
    pool = await get_pool()

    query = """
        SELECT image_data, mime_type
        FROM citydb.tex_image
        WHERE id = $1
    """

    async with pool.acquire() as conn:
        row = await conn.fetchrow(query, tex_image_id)

    if row is None or row["image_data"] is None:
        return None
    return {"image_data": row["image_data"], "mime_type": row["mime_type"]}

### One row per feature, shared by fetch_item and fetch_collection: identity, metadata,
### every geometry row (with lod + appearance), properties, address. Callers append WHERE.
FEATURE_SELECT = """
        SELECT
            f.objectid AS gmlid,
            f.objectclass_id,
            (SELECT classname FROM citydb.objectclass WHERE id = f.objectclass_id) AS classname,
            f.identifier,
            f.identifier_codespace,
            f.lineage,
            f.last_modification_date,
            f.updating_person,
            f.reason_for_update,
            f.creation_date,
            f.termination_date,
            f.valid_from,
            f.valid_to,
            -- 3DCityDB metadata schema: CRS, class, namespace, ADE of this feature's class
            (SELECT json_build_object('srid', s.srid, 'srs_name', s.srs_name, 'objectclass', oc.classname,
                                      'is_toplevel', oc.is_toplevel = 1, 'namespace', ns.namespace,
                                      'ade', NULLIF(concat_ws(' ', ade.name, ade.version), ''))
             FROM citydb.objectclass oc
             CROSS JOIN citydb.database_srs s
             LEFT JOIN citydb.namespace ns ON ns.id = oc.namespace_id
             LEFT JOIN citydb.ade ON ade.id = oc.ade_id
             WHERE oc.id = f.objectclass_id) AS db_metadata,
            -- changes pushed from Blender, oldest first (table made by ensure_log_table)
            (SELECT json_agg(json_build_object('time', to_char(l.time AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS"Z"'),
                                               'operation', l.operation, 'message', l.message,
                                               'person', l.person, 'steps', l.steps) ORDER BY l.id)
             FROM citydb.blender_log l WHERE l.objectid = f.objectid) AS log,
            ARRAY[
                ST_XMin(f.envelope), ST_YMin(f.envelope), ST_ZMin(f.envelope),
                ST_XMax(f.envelope), ST_YMax(f.envelope), ST_ZMax(f.envelope)
            ] AS envelope,

            ST_AsGeoJSON(dumped.geom)::json AS geometry,
            NULL::float AS measured_height,

            (SELECT json_agg(json_build_object(
                        'geometry', (SELECT ST_AsGeoJSON(ST_Multi(ST_Collect(d2.geom)))::json
                                     FROM ST_Dump(gd2.geometry::geometry) AS d2),
                        'properties', gd2.geometry_properties,
                        'lod',        p.val_lod,
                        'lod_name',   p.name,
                        -- type of the feature's own geometry at this LOD: differs when its child surfaces are sent instead
                        'stored_type', (SELECT (og.geometry_properties->>'type')::int FROM citydb.property op
                                        JOIN citydb.geometry_data og ON og.id = op.val_geometry_id
                                        WHERE op.feature_id = f.id AND op.val_lod = p.val_lod LIMIT 1),
                        'appearance', (
                            SELECT json_agg(json_build_object(
                                'objectid',         m.key,
                                'objectclass_id',   sd.objectclass_id,
                                'is_front',         sd.is_front::bool,
                                'theme',            a.theme,
                                'shininess',        sd.x3d_shininess,
                                'transparency',     sd.x3d_transparency,
                                'ambient_intensity',sd.x3d_ambient_intensity,
                                'specular_color',   sd.x3d_specular_color,
                                'diffuse_color',    sd.x3d_diffuse_color,
                                'emissive_color',   sd.x3d_emissive_color,
                                'is_smooth',        sd.x3d_is_smooth::bool,
                                'tex_image_id',     sd.tex_image_id,
                                'tex_wrap_mode',    sd.tex_wrap_mode,
                                'tex_texture_type', sd.tex_texture_type,
                                'image_uri',        ti.image_uri,
                                'mime_type',        ti.mime_type,
                                'gt_orientation',   sd.gt_orientation,
                                'texture_mapping',  CASE WHEN jsonb_typeof(m.value)='array'
                                                         THEN m.value ELSE NULL END
                            ))
                            FROM citydb.surface_data_mapping sdm
                            JOIN citydb.surface_data sd ON sd.id = sdm.surface_data_id
                            LEFT JOIN citydb.tex_image ti ON ti.id = sd.tex_image_id
                            LEFT JOIN citydb.appear_to_surface_data a2sd ON a2sd.surface_data_id = sd.id
                            LEFT JOIN citydb.appearance a ON a.id = a2sd.appearance_id
                            CROSS JOIN LATERAL jsonb_each(
                                COALESCE(sdm.material_mapping, sdm.texture_mapping,
                                         sdm.georeferenced_texture_mapping, '{}'::jsonb)
                            ) AS m(key, value)
                            WHERE sdm.geometry_data_id = gd2.id
                        )
                    ))
             -- own rows and child rows as two branches, not one OR: PostgreSQL 18 reused the first
             -- feature's child list for every later feature in a collection (they all came back empty)
             FROM (SELECT gd.*, true AS own FROM citydb.geometry_data gd WHERE gd.feature_id = f.id
                   UNION ALL
                   SELECT gd.*, false FROM citydb.geometry_data gd
                   WHERE gd.feature_id IN (SELECT val_feature_id FROM citydb.property WHERE feature_id = f.id)) gd2
             LEFT JOIN citydb.property p ON p.val_geometry_id = gd2.id
             -- do the child surfaces carry textures at this row's LOD?
             CROSS JOIN LATERAL (SELECT EXISTS (
                 SELECT 1 FROM citydb.property cp
                 JOIN citydb.property gp ON gp.feature_id = cp.val_feature_id AND gp.val_lod = p.val_lod
                 JOIN citydb.surface_data_mapping sm ON sm.geometry_data_id = gp.val_geometry_id
                 WHERE cp.feature_id = f.id) AS textured) child
             -- own geometry, unless textured child surfaces repeat it at the same LOD (e.g. Kuopio: untextured lod2Solid)
             WHERE (gd2.own AND NOT child.textured)
                -- children's geometry: when the feature has none of its own (e.g. Lyon), or they hold the textures
                OR (NOT gd2.own
                    AND (child.textured
                         OR NOT EXISTS (SELECT 1 FROM citydb.geometry_data own WHERE own.feature_id = f.id)))
            ) AS geometry_rows,

            COALESCE((
                SELECT json_agg(json_build_object(
                            'name', p.name,
                            'value', COALESCE(p.val_string, p.val_int::text, p.val_double::text,
                                               p.val_timestamp::text, p.val_uri)
                        ))
                FROM citydb.property p
                WHERE p.feature_id = f.id AND p.parent_id IS NULL
            ), '[]') AS properties,

            COALESCE((
                SELECT json_agg(json_build_object(
                            'objectid',     a.objectid,
                            'street',       a.street,
                            'house_number', a.house_number,
                            'zip_code',     a.zip_code,
                            'city',         a.city,
                            'country',      a.country
                        ))
                FROM citydb.property p
                JOIN citydb.address a ON a.id = p.val_address_id
                WHERE p.feature_id = f.id
            ), '[]') AS address

        FROM citydb.feature f
        -- top-level GeoJSON geometry = the feature's first own geometry row; NULL (row kept) if it has none
        LEFT JOIN LATERAL (
            SELECT ST_Multi(ST_Collect(d.geom)) AS geom
            FROM ST_Dump((SELECT gd.geometry FROM citydb.geometry_data gd
                          WHERE gd.feature_id = f.id ORDER BY gd.id LIMIT 1)::geometry) AS d
        ) dumped ON true
        """

### fetch_item query one single feature with its geometry.
async def fetch_item(collection_id:str, object_id: str):
    pool = await get_pool()

    query = FEATURE_SELECT + "WHERE f.objectid = $1"

    hierarchy_query = """
        WITH RECURSIVE tree AS (
            SELECT f.id, f.objectid, f.objectclass_id, 0 AS depth,
                   NULL::text AS role, NULL::int AS relation_type, NULL::text AS parent_objectid
            FROM citydb.feature f
            WHERE f.objectid = $1

            UNION ALL

            -- the property row linking parent and child: its name is the role (boundary, buildingPart, ...),
            -- val_relation_type says composition (1) or association (0)
            SELECT c.id, c.objectid, c.objectclass_id, t.depth + 1,
                   p.name, p.val_relation_type, t.objectid
            FROM tree t
            JOIN citydb.property p ON p.feature_id = t.id AND p.val_feature_id IS NOT NULL
            JOIN citydb.feature c ON c.id = p.val_feature_id
        )
        SELECT t.depth,
               oc.classname,
               t.objectid,
               t.role,
               t.relation_type,
               t.parent_objectid
        FROM tree t
        JOIN citydb.objectclass oc ON oc.id = t.objectclass_id
        ORDER BY t.depth, t.id
        """

    async with pool.acquire() as conn:
        row = await conn.fetchrow(query, object_id)
        if row is None:
            return None
        hierarchy_rows = await conn.fetch(hierarchy_query, object_id)
        object_rows = await conn.fetch(OBJECT_RELATIONS, object_id)

    result = dict(row)
    result["hierarchy"] = [dict(r) for r in hierarchy_rows]
    result["object_relations"] = [dict(r) for r in object_rows]
    return result


# Object-to-object relations of one feature with its neighbours, computed on request (never stored: an edit
# in Blender would make stored relations wrong). Compared by 2D footprint, the outline of all its polygons and
# its children's (walls, roofs), flattened: walls become lines and drop out, roofs/grounds give the outline.
#   intersects = footprints overlap by more than 0.5 m2;  touches = within 5 cm of each other, no overlap.
# Ground-cover classes (terrain, land use, water, vegetation) lie under every building, so they are left out.
OBJECT_RELATIONS = """
    WITH RECURSIVE
    target AS (
        SELECT f.id, f.envelope FROM citydb.feature f WHERE f.objectid = $1
    ),
    candidates AS (  -- other top-level features whose bounding box is within 5 cm
        SELECT f.id, f.objectid, oc.classname
        FROM citydb.feature f
        JOIN citydb.objectclass oc ON oc.id = f.objectclass_id AND oc.is_toplevel = 1
            AND oc.classname NOT IN ('ReliefFeature', 'LandUse', 'PlantCover', 'WaterBody', 'SolitaryVegetationObject')
        JOIN target t ON f.envelope && ST_Expand(t.envelope, 0.05) AND f.id <> t.id
    ),
    parts(fid, root) AS (  -- each feature and everything below it
        SELECT id, id FROM (SELECT id FROM target UNION ALL SELECT id FROM candidates) roots
        UNION
        SELECT p.val_feature_id, parts.root
        FROM parts JOIN citydb.property p ON p.feature_id = parts.fid AND p.val_feature_id IS NOT NULL
    ),
    footprint AS (
        SELECT parts.root, ST_UnaryUnion(ST_Collect(ST_MakeValid(ST_Force2D(d.geom)))) AS fp
        FROM citydb.geometry_data gd
        JOIN parts ON parts.fid = gd.feature_id
        CROSS JOIN LATERAL ST_Dump(gd.geometry) d
        WHERE gd.feature_id = ANY (ARRAY(SELECT fid FROM parts))  -- index lookup of just these features
          AND ST_Area(ST_Force2D(d.geom)) > 0.0001
        GROUP BY parts.root
    )
    SELECT CASE WHEN ST_Area(ST_Intersection(a.fp, b.fp)) > 0.5 THEN 'intersects' ELSE 'touches' END AS relation,
           c.classname, c.objectid
    FROM candidates c
    JOIN footprint a ON a.root = (SELECT id FROM target)
    JOIN footprint b ON b.root = c.id
    WHERE ST_DWithin(a.fp, b.fp, 0.05)
    ORDER BY relation, c.objectid
"""



#### POST (CREATE) ####
#### User creates a new geometry(feature) in Blender and post it to the database

async def post_item(collection_id: str, objectid: str, root: dict, lod: int,
    last_modification_date: datetime | None = None,
    updating_person: str | None = None,
    reason_for_update: str | None = None,
    creation_date: datetime | None = None,
    termination_date: datetime | None = None,
    properties: dict[str, Any] | None = None,
):
    pool = await get_pool()

    collection = COLLECTIONS.get(collection_id)
    if collection is None:
        raise NotFound(f"Unknown collection: {collection_id}")

    async with pool.acquire() as conn:
        async with conn.transaction():
            if await conn.fetchval("SELECT 1 FROM citydb.feature WHERE objectid = $1", objectid):
                raise HTTPException(409, f"Feature {objectid} already exists (use UPDATE or REPLACE)")

            feature_id = await conn.fetchval("""
                INSERT INTO citydb.feature (objectclass_id, objectid, last_modification_date, updating_person,
                                            reason_for_update, creation_date, termination_date)
                VALUES ($1, $2, $3, $4, $5, $6, $7) RETURNING id""",
                collection["objectclass_id"], objectid, last_modification_date, updating_person,
                reason_for_update, creation_date, termination_date)

            # same writer as UPDATE: flat v5 geometry_properties + POLYHEDRALSURFACE Z (Solid) / MULTIPOLYGON Z
            wkt, geometry_properties, _ = _build_geometry(root, f"{objectid}_lod{lod}", None)
            geometry_id = await conn.fetchval("""
                INSERT INTO citydb.geometry_data (geometry, geometry_properties, feature_id)
                VALUES (ST_GeomFromText($1, (SELECT srid FROM citydb.database_srs)), $2::jsonb, $3) RETURNING id""",
                wkt, json.dumps(geometry_properties), feature_id)
            textures = await _add_textures(conn, feature_id, objectid, geometry_id, _collect_leaves(root))

            # the LOD link, as 3DCityDB writes it: lod2Solid / lod2MultiSurface, core namespace (1), GeometryProperty (11).
            # Without it 3DCityDB tools (and our UPDATE / DELETE) can't find the geometry.
            kind = "Solid" if root.get("type") == 9 else "MultiSurface"
            await conn.execute("""
                INSERT INTO citydb.property (feature_id, name, namespace_id, datatype_id, val_lod, val_geometry_id)
                VALUES ($1, $2, 1, 11, $3, $4)""", feature_id, f"lod{lod}{kind}", str(lod), geometry_id)

            await conn.execute("""UPDATE citydb.feature SET envelope = citydb_pkg.get_envelope(
                                      (SELECT ST_Collect(geometry) FROM citydb.geometry_data WHERE feature_id = $1))
                                  WHERE id = $1""", feature_id)
            await _add_surfaces(conn, feature_id, objectid, _collect_leaves(root), lod, creation_date, lineage=root.get("lineage"))

            if properties:
                await _update_attributes(conn, feature_id, properties)
    return textures

# Faces tagged in Blender (CREATE) become child features, the way 3DCityDB's importer stores them:
#   every connected patch of same-class faces = one surface (e.g. a WallSurface), linked to the feature by "boundary";
#   a WindowSurface / DoorSurface is linked to the wall / roof surface it touches by "fillingSurface"
#   (to the feature itself if it touches none). The faces keep their polygon ids: the same polygons as in the solid.
OPENINGS = (718, 719)  # DoorSurface, WindowSurface
# parts of a building that are objects of their own, not surfaces (class -> link name): each connected piece = one object
BUILDING_PARTS = {905: "buildingInstallation", 903: "buildingConstructiveElement"}

# textured (UPDATE): also link the faces' textures to the new surfaces, see _surfaces_textured
async def _add_surfaces(conn, feature_id: int, objectid: str, leaves: list[dict], lod: int, timestamp, textured: bool = False,
                        lineage: str | None = None):
    surfaces, count = [], {}  # surfaces: (child feature id, its corner points), for finding an opening's wall
    for patch in sorted(_patches(leaves), key=lambda p: p["class"] in OPENINGS):  # walls before their windows
        oc = patch["class"]
        classname = await conn.fetchval("SELECT classname FROM citydb.objectclass WHERE id = $1", oc)
        while True:  # next free number (UPDATE adds surfaces next to existing ones)
            count[oc] = count.get(oc, 0) + 1
            child_oid = f"{objectid}_lod{lod}_{classname}_{count[oc]}"  # LOD in the name: other LODs may have surfaces too
            if not await conn.fetchval("SELECT 1 FROM citydb.feature WHERE objectid = $1", child_oid):
                break
        child_id = await conn.fetchval("""INSERT INTO citydb.feature (objectclass_id, objectid, creation_date, last_modification_date, lineage)
                                          VALUES ($1, $2, $3, $3, $4) RETURNING id""", oc, child_oid, timestamp, lineage)
        for key, value in (patch["attributes"] or {}).items():  # e.g. the IFC element: generic attributes (3), String (5)
            await conn.execute("""INSERT INTO citydb.property (feature_id, name, namespace_id, datatype_id, val_string)
                                  VALUES ($1, $2, 3, 5, $3)""", child_id, key, value)
        wkt, props, _ = _build_geometry({"type": 8, "children": patch["leaves"]}, f"{child_oid}_lod{lod}", None)
        geometry_id = await conn.fetchval("""INSERT INTO citydb.geometry_data (geometry, geometry_properties, feature_id)
            VALUES (ST_GeomFromText($1, (SELECT srid FROM citydb.database_srs)), $2::jsonb, $3) RETURNING id""",
            wkt, json.dumps(props), child_id)
        await conn.execute("""INSERT INTO citydb.property (feature_id, name, namespace_id, datatype_id, val_lod, val_geometry_id)
                              VALUES ($1, $2, 1, 11, $3, $4)""", child_id, f"lod{lod}MultiSurface", str(lod), geometry_id)
        await conn.execute("""UPDATE citydb.feature SET envelope = citydb_pkg.get_envelope(
                                  (SELECT geometry FROM citydb.geometry_data WHERE id = $2)) WHERE id = $1""", child_id, geometry_id)
        if textured:
            await _add_textures(conn, feature_id, objectid, geometry_id, patch["leaves"])

        parent, name, namespace = feature_id, "boundary", 1  # core
        if oc in OPENINGS:
            wall = next((sid for sid, points in surfaces if points & patch["points"]), None)
            if wall:
                parent, name, namespace = wall, "fillingSurface", 8  # con
        elif oc in BUILDING_PARTS:
            name, namespace = BUILDING_PARTS[oc], 10  # bldg
        else:
            surfaces.append((child_id, patch["points"]))
        # FeatureProperty (10), relation type 1 = composition: deleting the parent deletes the child
        await conn.execute("""INSERT INTO citydb.property (feature_id, name, namespace_id, datatype_id, val_feature_id, val_relation_type)
                              VALUES ($1, $2, $3, 10, $4, 1)""", parent, name, namespace, child_id)

# tagged polygons -> patches: faces of the same class, in the same plane, that share a corner point end up in one patch
# (a box's 4 walls = 4 WallSurfaces, like imported data; a wall split into several faces stays one)
def _patches(leaves: list[dict]) -> list[dict]:
    patches = []
    for leaf in leaves:
        if not leaf.get("objectclass_id"):
            continue
        patch = {"class": leaf["objectclass_id"], "leaves": [leaf], "points": {tuple(p) for p in leaf["coordinates"][0]},
                 "normal": _normal(leaf["coordinates"][0]), "attributes": leaf.get("attributes")}
        for other in [p for p in patches if p["class"] == patch["class"] and p["points"] & patch["points"]
                      and p["attributes"] == patch["attributes"]  # two IFC walls side by side stay two surfaces
                      and (p["class"] in BUILDING_PARTS  # an ornament is one object, whatever way its faces point
                           or sum(a * b for a, b in zip(p["normal"], patch["normal"])) > 0.999)]:
            patch["leaves"] = other["leaves"] + patch["leaves"]
            patch["points"] |= other["points"]
            patches.remove(other)
        patches.append(patch)
    return patches

# unit normal of a polygon ring (Newell's method: works for any polygon, not only triangles)
def _normal(ring: list) -> list[float]:
    n = [0.0, 0.0, 0.0]
    for (x1, y1, z1, *_), (x2, y2, z2, *_) in zip(ring, ring[1:] + ring[:1]):
        n[0] += (y1 - y2) * (z1 + z2)
        n[1] += (z1 - z2) * (x1 + x2)
        n[2] += (x1 - x2) * (y1 + y2)
    length = sum(c * c for c in n) ** 0.5 or 1.0
    return [c / length for c in n]

#### PUT(REPLACE) ####
#### User replaces an old feature with the new one

# REPLACE swaps ONE LOD's geometry for a new shape (whatever was drawn in Blender) and leaves the rest of the feature
# alone: other LODs, links to wall/roof surfaces and addresses, and attributes not edited in the panel.
# Unlike UPDATE it keeps no polygon ids, holes or old UVs; textures come from Blender's materials (like CREATE).
async def put_item(collection_id: str, objectid: str, root: dict, lod: int,
    last_modification_date: datetime | None = None,
    updating_person: str | None = None,
    reason_for_update: str | None = None,
    creation_date: datetime | None = None,
    termination_date: datetime | None = None,
    properties: dict[str, Any] | None = None,
):
    pool = await get_pool()

    collection = COLLECTIONS.get(collection_id)
    if collection is None:
        raise NotFound(f"Unknown collection: {collection_id}")

    async with pool.acquire() as conn:
        async with conn.transaction():
            # empty panel fields keep the stored dates / person (COALESCE)
            feature_id = await conn.fetchval("""
                UPDATE citydb.feature SET
                    last_modification_date = COALESCE($1, last_modification_date),
                    updating_person = COALESCE($2, updating_person),
                    reason_for_update = COALESCE($3, reason_for_update),
                    creation_date = COALESCE($4, creation_date),
                    termination_date = COALESCE($5, termination_date)
                WHERE objectid = $6 RETURNING id""",
                last_modification_date, updating_person, reason_for_update, creation_date, termination_date, objectid)
            if feature_id is None:
                raise NotFound(f"Feature not found: {objectid}")

            rows = await conn.fetch("""
                SELECT gd.id, gd.geometry_properties, p.name FROM citydb.property p
                JOIN citydb.geometry_data gd ON gd.id = p.val_geometry_id
                WHERE p.feature_id = $1 AND p.val_lod = $2""", feature_id, str(lod))
            if len(rows) > 1:
                names = ", ".join(r["name"] for r in rows)
                raise HTTPException(409, f"{objectid} has {len(rows)} LOD {lod} geometries ({names}); REPLACE can't tell which one to overwrite")
            kind = "Solid" if root.get("type") == 9 else "MultiSurface"

            if rows:  # overwrite this LOD's row in place: its id and its LOD link stay
                geometry_id = rows[0]["id"]
                old_props = json.loads(rows[0]["geometry_properties"])
                wkt, new_props, _ = _build_geometry(root, old_props.get("objectId") or f"{objectid}_lod{lod}", None)
                await conn.execute("""UPDATE citydb.geometry_data SET geometry = ST_GeomFromText($1, (SELECT srid FROM citydb.database_srs)),
                                      geometry_properties = $2::jsonb WHERE id = $3""", wkt, json.dumps(new_props), geometry_id)
                # the LOD link follows the new kind (a closed shape is a Solid, an open one a MultiSurface)
                await conn.execute("UPDATE citydb.property SET name = $1 WHERE val_geometry_id = $2", f"lod{lod}{kind}", geometry_id)
                # old textures belonged to the old polygons
                await conn.execute("DELETE FROM citydb.surface_data_mapping WHERE geometry_data_id = $1", geometry_id)
            else:     # the feature has no geometry for this LOD yet: add it, like CREATE
                wkt, new_props, _ = _build_geometry(root, f"{objectid}_lod{lod}", None)
                geometry_id = await conn.fetchval("""INSERT INTO citydb.geometry_data (geometry, geometry_properties, feature_id)
                    VALUES (ST_GeomFromText($1, (SELECT srid FROM citydb.database_srs)), $2::jsonb, $3) RETURNING id""",
                    wkt, json.dumps(new_props), feature_id)
                await conn.execute("""INSERT INTO citydb.property (feature_id, name, namespace_id, datatype_id, val_lod, val_geometry_id)
                                      VALUES ($1, $2, 1, 11, $3, $4)""", feature_id, f"lod{lod}{kind}", str(lod), geometry_id)

            textures = await _add_textures(conn, feature_id, objectid, geometry_id, _collect_leaves(root))
            await conn.execute("""UPDATE citydb.feature SET envelope = citydb_pkg.get_envelope(
                                      (SELECT ST_Collect(geometry) FROM citydb.geometry_data WHERE feature_id = $1))
                                  WHERE id = $1""", feature_id)
            # faces tagged in Blender: the old surfaces of this LOD (wall, roof, ... with their window / door surfaces)
            # belong to the old shape, so they are deleted and made again from the tags. Untagged: they stay as they are,
            # unless this LOD lived only on them (no own geometry before): then they'd be a stale second copy, so they go too.
            if not rows or any(leaf.get("objectclass_id") for leaf in _collect_leaves(root)):
                old = await conn.fetch("""SELECT DISTINCT l.val_feature_id FROM citydb.property l
                    JOIN citydb.property g ON g.feature_id = l.val_feature_id AND g.val_lod = $2 AND g.val_geometry_id IS NOT NULL
                    JOIN citydb.feature c ON c.id = l.val_feature_id
                    WHERE l.feature_id = $1 AND l.val_relation_type = 1
                      -- installations / columns: only the ones made from tags (named like this), not imported ones
                      AND (l.name = 'boundary' OR (l.name = ANY($3) AND starts_with(c.objectid, $4)))""",
                    feature_id, str(lod), list(BUILDING_PARTS.values()), f"{objectid}_lod{lod}_")
                for row in old:
                    await conn.execute("SELECT citydb_pkg.delete_feature($1::bigint)", row["val_feature_id"])
                await _add_surfaces(conn, feature_id, objectid, _collect_leaves(root), lod, last_modification_date,
                                    lineage=root.get("lineage"))
            if properties is not None:  # None = the panel shows another feature's attributes
                await _update_attributes(conn, feature_id, properties)
    return textures


#### UPDATE(PATCH) ####
#### User udpates a part of an existing feature

# polygons (type 5) of the incoming place tree, in order
def _collect_leaves(node: dict) -> list[dict]:
    if node.get("type") == 5:
        return [node]
    leaves = []
    for child in node.get("children") or []:
        leaves.extend(_collect_leaves(child))
    return leaves

# Blender only shows outer rings, so a stored polygon's holes (inner rings) are put back here.
# Only if the new outer ring is the old one unchanged or moved as a whole (e.g. extruded): the holes get the same shift.
# Returns None when the shape changed otherwise; the holes are then dropped.
def _keep_holes(outer: list, old: list) -> list | None:
    if len(outer) != len(old[0]):
        return None
    shift = [outer[0][k] - old[0][0][k] for k in range(3)]
    if any(abs(p[k] - q[k] - shift[k]) > 1e-3 for p, q in zip(outer, old[0]) for k in range(3)):  # 1 mm tolerance
        return None
    return [outer] + [[[q[k] + shift[k] for k in range(3)] for q in ring] for ring in old[1:]]

# nested place tree from Blender -> (WKT for the geometry column, flat v5 geometry_properties)
# a Solid (9) keeps its shell (6) at children[0]; polygons point to it with "parent": 0
# old_polygons: stored polygons by objectId, used to keep their holes
def _build_geometry(root: dict, root_objectid: str | None, shell_objectid: str | None,
                    old_polygons: dict | None = None) -> tuple[str, dict, dict]:
    leaves = _collect_leaves(root)
    if not leaves:
        raise ValueError("Geometry has no polygons")

    has_shell = root.get("type") == 9
    children = [{"type": 6, "objectId": shell_objectid}] if has_shell else []
    polygons = []
    final = {}  # objectId -> rings as written (holes included); used for textures and child surfaces

    for i, leaf in enumerate(leaves):
        objectid = leaf.get("objectid") or leaf.get("objectId")
        coordinates = leaf["coordinates"]
        old = (old_polygons or {}).get(objectid)
        if old and len(old) > 1 and len(coordinates) == 1:  # stored polygon had holes, Blender sent only the outer ring
            coordinates = _keep_holes(coordinates[0], old) or coordinates
        final[objectid] = coordinates

        rings = ", ".join(
            "(" + ", ".join(" ".join(str(c) for c in pt[:3]) for pt in ring) + ")"
            for ring in coordinates
        )
        polygons.append(f"({rings})")

        child = {"type": 5, "objectId": objectid, "geometryIndex": i}
        if has_shell:
            child["parent"] = 0
        children.append(child)

    kind = "POLYHEDRALSURFACE Z" if has_shell else "MULTIPOLYGON Z"
    wkt = f"{kind} ({', '.join(polygons)})"
    return wkt, {"type": root.get("type"), "objectId": root_objectid, "children": children}, final

# Corners at most ~1 mm apart count as one: coordinates shift slightly on their way through Blender (32-bit floats)
def _corner(point: list, corners: dict) -> tuple:
    cell = tuple(round(c * 1000) for c in point[:3])
    near = (tuple(c + s for c, s in zip(cell, step)) for step in product((0, -1, 1), repeat=3))
    return next((c for c in near if c in corners), None) or corners.setdefault(cell, cell)

# UPDATE keeps the stored geometry type, so the edited polygons must still fit it; otherwise the update is refused.
def _check_type(type_code: int, polygons: list) -> None:
    if type_code == 9:  # Solid: closed = every edge is shared, i.e. used an even number of times
        uses, corners = Counter(), {}
        for ring in (ring for polygon in polygons for ring in polygon):
            points = [_corner(p, corners) for p in ring]
            uses.update(frozenset(edge) for edge in zip(points, points[1:]) if edge[0] != edge[1])
        open_edges = sum(1 for n in uses.values() if n % 2)
        if open_edges:
            raise HTTPException(400, f"Stored as a Solid, but the edited geometry is not closed ({open_edges} open edges): "
                                     "close the gaps, or use Replace to store it as a MultiSurface.")
    elif type_code == 7:  # TriangulatedSurface: 3 corners + the closing point, no holes
        if any(len(polygon) != 1 or len(polygon[0]) != 4 for polygon in polygons):
            raise HTTPException(400, "Stored as a TIN, but the edited geometry has faces that are not triangles: triangulate them.")
    elif type_code not in (6, 8):  # Polygon, CompositeSolid, MultiSolid, ...: _build_geometry can't write them back
        raise HTTPException(400, f"UPDATE can't preserve the stored geometry type (code {type_code}).")

# Appearance after an UPDATE. surface_data_mapping keys every texture/colour by polygon objectId.
#  - colours and textures of polygons that no longer exist are removed
#  - if Blender sent textures (per face: image id + current UVs), each image's texture_mapping is rebuilt from them:
#    edited UVs are saved, new faces with that image get one, faces without it drop out.
#    Stored UVs of holes are kept when the polygon kept its holes (Blender has UVs for the outer ring only).
async def _update_appearance(conn, gd_id: int, leaves: list[dict], final: dict):
    await conn.execute("""
        UPDATE citydb.surface_data_mapping SET
            material_mapping = (SELECT jsonb_object_agg(k, v) FROM jsonb_each(material_mapping) e(k, v) WHERE k = ANY($2)),
            texture_mapping  = (SELECT jsonb_object_agg(k, v) FROM jsonb_each(texture_mapping)  e(k, v) WHERE k = ANY($2))
        WHERE geometry_data_id = $1""", gd_id, list(final))

    if not any(leaf.get("appearance") for leaf in leaves):
        return set()  # Blender sent no UVs (e.g. no UV layer): keep the stored textures as they are
    rows = await conn.fetch("""
        SELECT m.surface_data_id, sd.tex_image_id, m.texture_mapping FROM citydb.surface_data_mapping m
        JOIN citydb.surface_data sd ON sd.id = m.surface_data_id
        WHERE m.geometry_data_id = $1 AND sd.tex_image_id IS NOT NULL""", gd_id)
    for row in rows:
        stored = json.loads(row["texture_mapping"]) if row["texture_mapping"] else {}
        mapping = {}
        for leaf in leaves:
            oid = leaf.get("objectid") or leaf.get("objectId")
            for a in leaf.get("appearance") or []:
                if a.get("tex_image_id") == row["tex_image_id"] and a.get("texture_mapping"):
                    rings = a["texture_mapping"][:1]
                    if len(final[oid]) > 1 and len(stored.get(oid) or []) == len(final[oid]):
                        rings += stored[oid][1:]  # holes kept -> their stored UVs still fit
                    mapping[oid] = rings
        await conn.execute("""UPDATE citydb.surface_data_mapping SET texture_mapping = $1::jsonb
                              WHERE geometry_data_id = $2 AND surface_data_id = $3""",
                           json.dumps(mapping), gd_id, row["surface_data_id"])
    return {row["tex_image_id"] for row in rows}  # the images handled here; patch_item adds the others

# New pictures from Blender -> tex_image, each stored once. The faces using it get its id, so the same picture can be
# linked to several geometries (the solid and the wall surfaces) without storing it again.
async def _store_new_images(conn, leaves: list[dict]) -> dict:
    entries = [a for leaf in leaves for a in leaf.get("appearance") or [] if a.get("tex_image_id") is None]
    new_ids = {}
    for a in entries:
        if a.get("image_data") and a.get("image_uri") not in new_ids:  # the file comes with only one of its faces
            new_ids[a["image_uri"]] = await conn.fetchval(
                "INSERT INTO citydb.tex_image (image_uri, image_data, mime_type) VALUES ($1, $2, $3) RETURNING id",
                a["image_uri"], base64.b64decode(a["image_data"]), a.get("mime_type"))
    for a in entries:
        a["tex_image_id"] = new_ids.get(a.get("image_uri"))
    return new_ids

# Textures of a NEW feature (CREATE), written like 3DCityDB's importer does:
#   appearance (one per feature, linked by an "appearance" property) -> per image: surface_data (ParameterizedTexture)
#   -> tex_image (reused if the image came from the database, otherwise stored from the base64 sent by Blender)
#   -> surface_data_mapping with the UVs of every face using that image.
# Drawback (proof of concept): new images travel inside the JSON payload, which grows by ~1.3x the image size.
async def _add_textures(conn, feature_id: int, objectid: str, geometry_id: int, leaves: list[dict]):
    new_ids = await _store_new_images(conn, leaves)  # image_uri -> tex_image_id; Blender tags its images with them
    images = {}  # one entry per image: its id or the new file, and the UVs of the faces using it
    for leaf in leaves:
        for a in leaf.get("appearance") or []:
            key = a.get("tex_image_id") or a.get("image_uri")
            if key is None or not a.get("texture_mapping"):
                continue
            image = images.setdefault(key, {**a, "mapping": {}})
            image["mapping"][leaf.get("objectid") or leaf.get("objectId")] = a["texture_mapping"][:1]
    if not images:
        return new_ids

    # reuse the appearance we wrote earlier (a second REPLACE), otherwise create it and link it to the feature
    appearance_id = await conn.fetchval("SELECT id FROM citydb.appearance WHERE feature_id = $1 AND objectid = $2",
                                        feature_id, f"{objectid}_appearance")
    if appearance_id is None:
        appearance_id = await conn.fetchval("""INSERT INTO citydb.appearance (objectid, theme, is_global, feature_id)
                                               VALUES ($1, 'rgbTexture', 0, $2) RETURNING id""", f"{objectid}_appearance", feature_id)
        await conn.execute("""INSERT INTO citydb.property (feature_id, name, namespace_id, datatype_id, val_appearance_id)
                              VALUES ($1, 'appearance', 1, 9, $2)""", feature_id, appearance_id)
    for key, image in images.items():
        tex_image_id = image.get("tex_image_id")
        if tex_image_id is None:
            raise HTTPException(400, f"Texture '{key}' was sent without its image data")
        surface_data_id = await conn.fetchval("""
            SELECT sd.id FROM citydb.appear_to_surface_data a JOIN citydb.surface_data sd ON sd.id = a.surface_data_id
            WHERE a.appearance_id = $1 AND sd.tex_image_id = $2""", appearance_id, tex_image_id)
        if surface_data_id is None:
            surface_data_id = await conn.fetchval("""
                INSERT INTO citydb.surface_data (objectid, objectclass_id, tex_image_id)
                VALUES ($1, (SELECT id FROM citydb.objectclass WHERE classname = 'ParameterizedTexture'), $2) RETURNING id""",
                f"{objectid}_texture_{tex_image_id}", tex_image_id)
            await conn.execute("INSERT INTO citydb.appear_to_surface_data (appearance_id, surface_data_id) VALUES ($1, $2)",
                               appearance_id, surface_data_id)
        await conn.execute("""INSERT INTO citydb.surface_data_mapping (surface_data_id, geometry_data_id, texture_mapping)
                              VALUES ($1, $2, $3::jsonb)""", surface_data_id, geometry_id, json.dumps(image["mapping"]))
    return new_ids

# the same faces, without the appearance entries whose image is already taken care of
def _without_images(leaves: list[dict], handled: set) -> list[dict]:
    return [{**leaf, "appearance": [a for a in leaf.get("appearance") or [] if a.get("tex_image_id") not in handled]}
            for leaf in leaves]

# Do the child surfaces hold the textures at this LOD (Lyon)? Then a fetch shows them instead of the feature's own
# geometry, so new images must be linked to them too. If not (e.g. a feature made with Create, where maybe only some
# faces are tagged), they must stay untextured: otherwise a fetch would show only the tagged faces.
async def _surfaces_textured(conn, feature_id: int, lod: str) -> bool:
    return await conn.fetchval("""SELECT EXISTS (
        SELECT 1 FROM citydb.property l
        JOIN citydb.property g ON g.feature_id = l.val_feature_id AND g.val_lod = $2
        JOIN citydb.surface_data_mapping m ON m.geometry_data_id = g.val_geometry_id
        WHERE l.feature_id = $1)""", feature_id, lod)

# Lyon / PLATEAU store each wall twice: in the building's solid and as a Wall/Roof/GroundSurface child feature,
# sharing the polygon objectId. After an UPDATE, every child polygon with an updated objectId gets the new shape.
# Child surfaces (wall, roof, ...) of this LOD after an UPDATE; they share polygon objectIds with the feature's geometry.
#   moved polygons -> new coordinates | deleted polygons -> dropped | surface with none left -> deleted
# Returns the polygon ids that belong to a surface, or None if no surface shares any id (can't tell -> nothing touched).
#   new pieces of a stored polygon (subdivide, extrude: "split_from") -> added to that polygon's surface
#   UVs sent by Blender -> saved on the surface's textures, like the feature's own geometry
#   images a surface didn't have yet (textured = True) -> linked to it too, otherwise a fetch wouldn't show them
async def _sync_child_surfaces(conn, feature_id: int, objectid: str, final: dict, lod: str, leaves: list[dict],
                               textured: bool) -> set[str] | None:
    rows = await conn.fetch("""
        SELECT gd.id, gd.feature_id, gd.geometry_properties
        FROM citydb.geometry_data gd
        JOIN citydb.property g ON g.val_geometry_id = gd.id AND g.val_lod = $2
        WHERE gd.feature_id IN (SELECT val_feature_id FROM citydb.property WHERE feature_id = $1 AND val_feature_id IS NOT NULL)""",
        feature_id, lod)
    surfaces = []
    for row in rows:
        props = json.loads(row["geometry_properties"])
        parts = sorted((c for c in props.get("children", []) if c.get("geometryIndex") is not None), key=lambda c: c["geometryIndex"])
        ids = {c["objectId"] for c in parts}
        mine = [l for l in leaves if l["objectid"] in ids or (l.get("split_from") in ids and not l.get("objectclass_id"))]
        surfaces.append((row, props, mine))
    if not any(mine for *_, mine in surfaces):
        return None
    covered = set()
    for row, props, mine in surfaces:
        if not mine:  # all its polygons were deleted in Blender
            await conn.execute("SELECT citydb_pkg.delete_feature($1::bigint)", row["feature_id"])
            continue
        covered |= {l["objectid"] for l in mine}
        polys = [{"type": 5, "objectid": l["objectid"], "coordinates": final[l["objectid"]]} for l in mine]
        root = {"type": props.get("type"), "children": [{"type": 6, "children": polys}] if props.get("type") == 9 else polys}
        shell = next((c.get("objectId") for c in props.get("children", []) if c.get("type") == 6), None)
        wkt, new_props, _ = _build_geometry(root, props.get("objectId"), shell)
        await conn.execute("""UPDATE citydb.geometry_data SET geometry = ST_GeomFromText($1, (SELECT srid FROM citydb.database_srs)),
                              geometry_properties = $2::jsonb WHERE id = $3""", wkt, json.dumps(new_props), row["id"])
        handled = await _update_appearance(conn, row["id"], mine, {l["objectid"]: final[l["objectid"]] for l in mine})
        if textured:
            await _add_textures(conn, feature_id, objectid, row["id"], _without_images(mine, handled))
        await conn.execute("""UPDATE citydb.feature SET envelope = citydb_pkg.get_envelope(
                                  (SELECT ST_Collect(geometry) FROM citydb.geometry_data WHERE feature_id = $1)) WHERE id = $1""",
                           row["feature_id"])
    return covered

# Attribute edits from the panel (name -> value, all text). Only PLAIN attributes are touched: top-level rows that are
# not a link (geometry, child feature, address, appearance, ...) and have no nested sub-values.
#   changed value -> updated, kept in its stored data type | new name -> added as text | removed -> deleted
# Links like lod2Solid / boundary / appearance arrive with the value "None" and are always left alone.
VALUE_COLUMN = {3: ("val_int", int), 4: ("val_double", float), 6: ("val_uri", str), 7: ("val_timestamp", datetime.fromisoformat)}

async def _update_attributes(conn, feature_id: int, properties: dict[str, Any]):
    rows = await conn.fetch("""
        SELECT p.id, p.name, p.datatype_id, p.namespace_id,
               COALESCE(p.val_string, p.val_int::text, p.val_double::text, p.val_timestamp::text, p.val_uri) AS value,
               (p.val_geometry_id IS NULL AND p.val_feature_id IS NULL AND p.val_address_id IS NULL
                AND p.val_implicitgeom_id IS NULL AND p.val_appearance_id IS NULL
                AND NOT EXISTS (SELECT 1 FROM citydb.property c WHERE c.parent_id = p.id)) AS plain
        FROM citydb.property p
        WHERE p.feature_id = $1 AND p.parent_id IS NULL""", feature_id)
    plain = {r["name"]: r for r in rows if r["plain"]}
    taken = {r["name"] for r in rows}  # names of links / nested values: never written
    # same namespace as the feature's other attributes; a new feature has none yet -> generics (3), like imported data
    namespace = next((r["namespace_id"] for r in plain.values()), 3)

    for name, value in properties.items():
        new = None if value in (None, "", "None") else str(value)
        row = plain.get(name)
        if row is None:
            if name not in taken and new is not None:
                await conn.execute("""INSERT INTO citydb.property (feature_id, name, namespace_id, datatype_id, val_string)
                                      VALUES ($1, $2, $3, 5, $4)""", feature_id, name, namespace, new)
        elif new != (row["value"] or None):
            column, cast = VALUE_COLUMN.get(row["datatype_id"], ("val_string", str))
            try:
                typed = cast(new) if new is not None else None
            except ValueError:
                raise HTTPException(400, f"Attribute '{name}': '{new}' is not a valid {column[4:]}")
            await conn.execute(f"UPDATE citydb.property SET {column} = $1 WHERE id = $2", typed, row["id"])

    for name, row in plain.items():  # removed in the panel
        if name not in properties:
            await conn.execute("DELETE FROM citydb.property WHERE id = $1", row["id"])

async def patch_item(collection_id: str, objectid: str, root: dict, lod: str, envelope: list[float] | None = None,
    last_modification_date: datetime | None = None,
    updating_person: str | None = None,
    reason_for_update: str | None = None,
    creation_date: datetime | None = None,
    termination_date: datetime | None = None,
    properties: dict[str, Any] | None = None,
):
    pool = await get_pool()

    collection = COLLECTIONS.get(collection_id)
    if collection is None:
        raise NotFound(f"Unknown collection: {collection_id}")

    objectclass_id = collection["objectclass_id"]

    update_feature = f"""
    UPDATE citydb.feature SET
        objectclass_id = COALESCE ($1, objectclass_id),
        envelope = COALESCE(ST_SetSRID(ST_3DMakeBox(ST_MakePoint($2,$3,$4), ST_MakePoint($5,$6,$7))::geometry, (SELECT srid FROM citydb.database_srs)), envelope),
        last_modification_date = COALESCE ($8, last_modification_date),
        updating_person = COALESCE ($9, updating_person),
        reason_for_update = COALESCE ($10, reason_for_update),
        creation_date = COALESCE ($11, creation_date),
        termination_date = COALESCE ($12, termination_date)

    WHERE objectid = $13
    RETURNING id
        """
    
    # to overwrite the correct LOD. because a feature might have multiple LODs.
    find_geometry = """
        SELECT gd.id, gd.geometry_properties, p.name,
               (SELECT ST_AsGeoJSON(ST_Multi(ST_Collect(d.geom))) FROM ST_Dump(gd.geometry) d) AS old_geometry
        FROM citydb.feature f
        JOIN citydb.property p       ON p.feature_id = f.id
        JOIN citydb.geometry_data gd ON gd.id = p.val_geometry_id
        WHERE f.objectid = $1
            AND p.val_lod = $2
    """

    # features without geometry of their own (e.g. some Lyon buildings): the LOD lives only on the child surfaces
    find_child_geometry = """
        SELECT gd.id, gd.geometry_properties, p.name,
               (SELECT ST_AsGeoJSON(ST_Multi(ST_Collect(d.geom))) FROM ST_Dump(gd.geometry) d) AS old_geometry
        FROM citydb.property l
        JOIN citydb.property p       ON p.feature_id = l.val_feature_id AND p.val_lod = $2
        JOIN citydb.geometry_data gd ON gd.id = p.val_geometry_id
        WHERE l.feature_id = $1
    """

    # overwrite in place: same row id, so texture mappings and the lodXSolid property row stay attached
    update_geometry = """
        UPDATE citydb.geometry_data
        SET geometry = ST_GeomFromText($1, (SELECT srid FROM citydb.database_srs)),
            geometry_properties = $2
        WHERE id = $3
    """

    async with pool.acquire() as conn:
        async with conn.transaction():
                feature_row = await conn.fetchrow (
                    update_feature,
                    objectclass_id,
                    *(envelope or [None] * 6),
                    last_modification_date,
                    updating_person,
                    reason_for_update,
                    creation_date,
                    termination_date,
                    objectid,  # for WHERE objectid = $13
            )
                if feature_row is None:
                    raise NotFound(f"Feature not found: {objectid}")

                geom_rows = await conn.fetch(find_geometry, objectid, lod)
                own = bool(geom_rows)
                if not own:
                    geom_rows = await conn.fetch(find_child_geometry, feature_row["id"], lod)
                    if not geom_rows:
                        raise NotFound(f"No LOD {lod} geometry for {objectid}")
                # e.g. lod2Solid + lod2MultiSurface: we can't tell which one Blender's object is, so don't guess
                elif len(geom_rows) > 1:
                    names = ", ".join(r["name"] for r in geom_rows)
                    raise HTTPException(409, f"{objectid} has {len(geom_rows)} LOD {lod} geometries ({names}); "
                                             "UPDATE can't tell which one to overwrite")

                # stored polygons by objectId (geometryIndex = position in the geometry column), for _keep_holes
                old_polygons = {}
                for row in geom_rows:
                    props = json.loads(row["geometry_properties"])
                    polys = json.loads(row["old_geometry"])["coordinates"] if row["old_geometry"] else []
                    old_polygons |= {c["objectId"]: polys[c["geometryIndex"]] for c in props.get("children", [])
                                     if c.get("geometryIndex") is not None and c["geometryIndex"] < len(polys)}

                leaves = _collect_leaves(root)
                textures = await _store_new_images(conn, leaves)
                # without own geometry the surfaces are all there is, so they always take the textures
                textured = not own or await _surfaces_textured(conn, feature_row["id"], lod)
                if own:
                    geom_row = geom_rows[0]
                    # root (type 9) and shell (type 6) ids aren't known by Blender, so they're kept from the DB
                    old_props = json.loads(geom_row["geometry_properties"])
                    root_objectid = old_props.get("objectId")
                    shell_objectid = next((c.get("objectId") for c in old_props.get("children", []) if c.get("type") == 6), None)

                    # the type comes from the DB, not from Blender: a Solid with textured surfaces is fetched as MultiSurfaces
                    root = {**root, "type": old_props.get("type")}
                    wkt, new_props, final = _build_geometry(root, root_objectid, shell_objectid, old_polygons)
                    _check_type(root["type"], list(final.values()))
                    await conn.execute(update_geometry, wkt, json.dumps(new_props), geom_row["id"])
                    handled = await _update_appearance(conn, geom_row["id"], leaves, final)
                    # pictures this geometry didn't have yet (new from Blender, or another feature's image): added like CREATE
                    await _add_textures(conn, feature_row["id"], objectid, geom_row["id"], _without_images(leaves, handled))
                else:  # nothing of its own to write: only the child surfaces below get the new shape and UVs
                    _, _, final = _build_geometry(root, None, None, old_polygons)
                covered = await _sync_child_surfaces(conn, feature_row["id"], objectid, final, lod, leaves, textured)
                # faces added in Blender (joined from another model, extruded, ...) and tagged -> new surfaces, like CREATE
                added = [{**leaf, "coordinates": final[leaf["objectid"]]} for leaf in leaves
                         if leaf.get("objectclass_id") and leaf["objectid"] not in (covered or set())]
                if not own:  # no geometry of its own: an untagged new face has nowhere to go -> refuse instead of losing it
                    untagged = sum(1 for leaf in leaves if leaf["objectid"] not in (covered or set()) and not leaf.get("objectclass_id"))
                    if untagged:
                        raise HTTPException(status_code=400, detail=f"{untagged} new face(s) have no surface type: tag them (Tag Faces) and update again.")
                if added:
                    await _add_surfaces(conn, feature_row["id"], objectid, added, lod, last_modification_date, textured)

                # the geometry changed, so the envelope (bounding box) must follow. Computed from the feature's own
                # geometry with 3DCityDB's get_envelope (same POLYGON Z format as the importer). Child surfaces are not
                # included, unless the feature has no geometry of its own (then they are all it has).
                await conn.execute("""
                    UPDATE citydb.feature SET envelope = citydb_pkg.get_envelope(
                        (SELECT ST_Collect(geometry) FROM citydb.geometry_data WHERE feature_id = $1
                            OR (NOT $2 AND feature_id IN (SELECT val_feature_id FROM citydb.property WHERE feature_id = $1))))
                    WHERE id = $1""", feature_row["id"], own)

                if properties is not None:  # None = Blender didn't send attributes (panel shows another feature)
                    await _update_attributes(conn, feature_row["id"], properties)
    return textures

#### DELETE (DELETE) ####
#### User deletes a feature from the database
#### Only distinction in here the feature itself. If feature is a super-feature like a feature combining all other features (whether including geometry or not)
#### If user deletes a super-feature system should give a warning to the user "This function will delete all the other features related to this feature. Do you want to proceed?"
#### If the feature is a single-independent one, it'll be deleted without no warning.

async def delete_item(collection_id: str, objectid: str
):
    
    pool = await get_pool()

    collection = COLLECTIONS.get(collection_id)
    if collection is None:
        raise NotFound(f"Unknown collection: {collection_id}")

    objectclass_id = collection["objectclass_id"]

    ## first check if feature is there, also we need to make sure only the selected row will be deleted.

    check_feature = f"""
    SELECT * FROM citydb.feature 
    WHERE objectid = $1;
    """

    async with pool.acquire() as conn:
            async with conn.transaction():
                    feature_row = await conn.fetchrow (
                        check_feature,
                        objectid,
                    )

                    if feature_row is None:
                        raise NotFound(f"Feature not found: {objectid}")

                    # 3DCityDB's own delete (also used by its "citydb delete" tool): removes the feature's properties,
                    # geometry, textures and addresses, its composition children (wall/roof/ground surfaces, recursively)
                    # and links from other features to it. Associated features (relation type 0) are kept.
                    # Works whatever the database's foreign-key cascade settings are (they differ, e.g. akishimadb).
                    # 3DCityDB finds geometry only through property links. Geometry written without one (by our older
                    # CREATE/REPLACE) would be left behind as an orphan, so remove the feature's unlinked geometry first.
                    await conn.execute("""DELETE FROM citydb.geometry_data gd WHERE gd.feature_id = $1
                        AND NOT EXISTS (SELECT 1 FROM citydb.property p WHERE p.val_geometry_id = gd.id)""", feature_row["id"])
                    await conn.execute("SELECT citydb_pkg.delete_feature($1::bigint)", feature_row["id"])
                

