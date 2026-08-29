import json
import re
from datetime import date, datetime
from app.database.connection import get_pool
from app.models.collection import COLLECTIONS
from typing import Any

### GET ####
### Calling items in the Blender scene

### fetch_items query the objectclass_id from citydb we can list what does the city model includes
async def fetch_collection(collection_id: str, bbox: list[float] | None = None, limit: int = 1000, offset: int = 0) -> list[dict]:
    pool = await get_pool()

    collection = COLLECTIONS.get(collection_id)
    if collection is None:
         raise ValueError(f"Unknown collection: {collection_id}")

    objectclass_id = collection["objectclass_id"]

    bbox_filter = ""
    if bbox:
        bbox_filter = f"""
            AND ST_Intersects(
                dumped.geom,
                ST_Transform(ST_MakeEnvelope({bbox[0]}, {bbox[1]}, {bbox[2]}, {bbox[3]}, 4326), 2056)
            )
        """

    query = f"""
        SELECT
            f.objectid AS gmlid,
            f.objectclass_id,
            f.last_modification_date,
            f.updating_person,
            f.reason_for_update,
            f.creation_date,
            f.termination_date,
            ARRAY[
                ST_XMin(f.envelope), ST_YMin(f.envelope), ST_ZMin(f.envelope),
                ST_XMax(f.envelope), ST_YMax(f.envelope), ST_ZMax(f.envelope)
            ] AS envelope,

            ST_AsGeoJSON(dumped.geom)::json AS geometry,
            NULL::float AS measured_height,

            (SELECT json_agg(json_build_object(
                        'geometry', (SELECT ST_AsGeoJSON(ST_Multi(ST_Collect(d2.geom)))::json
                                     FROM ST_Dump(gd2.geometry::geometry) AS d2),
                        'properties', gd2.geometry_properties
                    ))
             FROM citydb.geometry_data gd2
             WHERE gd2.feature_id = f.id) AS geometry_rows,

            COALESCE((
                SELECT json_agg(json_build_object(
                            'name', p.name,
                            'value', COALESCE(p.val_string, p.val_int::text, p.val_double::text,
                                               p.val_timestamp::text, p.val_uri)
                        ))
                FROM citydb.property p
                WHERE p.feature_id = f.id AND p.parent_id IS NULL
            ), '[]') AS properties

        FROM citydb.feature f
        JOIN citydb.geometry_data gd ON gd.feature_id = f.id
        CROSS JOIN LATERAL (
            SELECT ST_Multi(ST_Collect(d.geom)) AS geom
            FROM ST_Dump(gd.geometry::geometry) AS d
        ) dumped
        WHERE f.objectclass_id  = {objectclass_id}
        {bbox_filter}
        GROUP BY f.id, dumped.geom
        LIMIT {limit} OFFSET {offset}
    """

    async with pool.acquire() as conn:
        rows = await conn.fetch(query)
    return [dict(r) for r in rows]



### fetching number of collections avaliable in the DB
async def fetch_avaliable_objectclasses(collection_id: str | None = None) -> int:
    pool = await get_pool()

    query = f""" 
    SELECT DISTINCT objectclass_id 
    FROM citydb.feature"""

    async with pool.acquire() as conn:
        rows = await conn.fetch(query)
    return [r["objectclass_id"] for r in rows]
        
### fetch_collection_count returns the total number of matching features, ignoring limit/offset
async def fetch_collection_count(collection_id: str, bbox: list[float] | None = None) -> int:
    pool = await get_pool()

    collection = COLLECTIONS.get(collection_id)
    if collection is None:
        raise ValueError(f"Unknown collection: {collection_id}")

    objectclass_id = collection["objectclass_id"]

    bbox_filter = ""
    if bbox:
        bbox_filter = f"""
            AND ST_Intersects(
                dumped.geom,
                ST_Transform(ST_MakeEnvelope({bbox[0]}, {bbox[1]}, {bbox[2]}, {bbox[3]}, 4326), 2056)
            )
        """

    query = f"""
        SELECT COUNT(*) AS total
        FROM citydb.feature f
        JOIN citydb.geometry_data gd ON gd.feature_id = f.id
        CROSS JOIN LATERAL (
            SELECT ST_Multi(ST_Collect(d.geom)) AS geom
            FROM ST_Dump(gd.geometry::geometry) AS d
        ) dumped
        WHERE f.objectclass_id = {objectclass_id}
        {bbox_filter}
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
            SELECT ST_Extent(ST_Transform(gd.geometry::geometry, 4326)) AS bbox
            FROM citydb.feature f
            JOIN citydb.geometry_data gd ON gd.feature_id = f.id
            WHERE f.objectclass_id = {objectclass_id}
        ) sub
    """

    async with pool.acquire() as conn:
        row = await conn.fetchrow(query)

    if row is None or row["minx"] is None:
        return None
    return [row["minx"], row["miny"], row["maxx"], row["maxy"]]

### fetch_item query one single feature with its geometry.
async def fetch_item(collection_id:str, object_id: str):
    pool = await get_pool()

    query = """
        SELECT
            f.objectid AS gmlid,
            f.objectclass_id,
            f.last_modification_date,
            f.updating_person,
            f.reason_for_update,
            f.creation_date,
            f.termination_date,
            ARRAY[
                ST_XMin(f.envelope), ST_YMin(f.envelope), ST_ZMin(f.envelope),
                ST_XMax(f.envelope), ST_YMax(f.envelope), ST_ZMax(f.envelope)
            ] AS envelope,

            ST_AsGeoJSON(dumped.geom)::json AS geometry,
            NULL::float AS measured_height,

            (SELECT json_agg(json_build_object(
                        'geometry', (SELECT ST_AsGeoJSON(ST_Multi(ST_Collect(d2.geom)))::json
                                     FROM ST_Dump(gd2.geometry::geometry) AS d2),
                        'properties', gd2.geometry_properties
                    ))
             FROM citydb.geometry_data gd2
             WHERE gd2.feature_id = f.id) AS geometry_rows,

            COALESCE((
                SELECT json_agg(json_build_object(
                            'name', p.name,
                            'value', COALESCE(p.val_string, p.val_int::text, p.val_double::text,
                                               p.val_timestamp::text, p.val_uri)
                        ))
                FROM citydb.property p
                WHERE p.feature_id = f.id AND p.parent_id IS NULL
            ), '[]') AS properties

        FROM citydb.feature f
        JOIN citydb.geometry_data gd ON gd.feature_id = f.id
        CROSS JOIN LATERAL (
            SELECT ST_Multi(ST_Collect(d.geom)) AS geom
            FROM ST_Dump(gd.geometry::geometry) AS d
        ) dumped
        WHERE f.objectid = $1
        GROUP BY f.id, dumped.geom
        """
    
    hierarchy_query = """
        WITH RECURSIVE tree AS (
            SELECT f.id, f.objectid, f.objectclass_id, 0 AS depth
            FROM citydb.feature f
            WHERE f.objectid = $1

            UNION ALL

            SELECT c.id, c.objectid, c.objectclass_id, t.depth + 1
            FROM tree t
            JOIN citydb.property p ON p.feature_id = t.id AND p.val_feature_id IS NOT NULL
            JOIN citydb.feature c ON c.id = p.val_feature_id
        )
        SELECT t.depth,
               oc.classname,
               t.objectid
        FROM tree t
        JOIN citydb.objectclass oc ON oc.id = t.objectclass_id
        ORDER BY t.depth, t.id
        """

    async with pool.acquire() as conn:
        row = await conn.fetchrow(query, object_id)
        if row is None:
            return None
        hierarchy_rows = await conn.fetch(hierarchy_query, object_id)

    result = dict(row)
    result["hierarchy"] = [dict(r) for r in hierarchy_rows]
    return result



#### POST (CREATE) ####
#### User creates a new geometry(feature) in Blender and post it to the database

async def post_item(collection_id: str, objectid: str, geometry: dict, envelope: list[float] | None = None,
    last_modification_date: datetime | None = None,
    updating_person: str | None = None,
    reason_for_update: str | None = None,
    creation_date: datetime | None = None,
    termination_date: datetime | None = None,
    properties: dict[str, Any] | None = None,
    geometry_properties: list | None = None,
):
    pool = await get_pool()

    collection = COLLECTIONS.get(collection_id)
    if collection is None:
        raise ValueError(f"Unknown collection: {collection_id}")

    objectclass_id = collection["objectclass_id"]

    insert_feature = """
        INSERT INTO citydb.feature (
            objectclass_id,
            objectid,
            identifier,
            identifier_codespace,
            envelope,
            last_modification_date,
            updating_person,
            reason_for_update,
            creation_date,
            termination_date
        )
        VALUES (
            $1, $2, $3, $4,
            ST_3DMakeBox(ST_MakePoint($5, $6, $7), ST_MakePoint($8, $9, $10)),
            $11, $12, $13, $14, $15
        )
        RETURNING id
    """

    insert_geometry = """
        INSERT INTO citydb.geometry_data (
            geometry,
            implicit_geometry,
            geometry_properties,
            feature_id
        )
        VALUES (ST_SetSRID(ST_GeomFromGeoJSON($1), 2056), $2, $3, $4)
    """

    insert_property = """
    INSERT INTO citydb.property (
            
    )
    """
    async with pool.acquire() as conn:
        async with conn.transaction():
            feature_row = await conn.fetchrow(
                insert_feature,
                objectclass_id, 
                objectid,
                None,  # identifier
                None,  # identifier_codespace
                *(envelope or [None] * 6),
                last_modification_date,
                updating_person,
                reason_for_update,
                creation_date,
                termination_date,
            )
            await conn.execute(
                insert_geometry,
                str(geometry), None, json.dumps(geometry_properties) if geometry_properties else None, feature_row["id"],
)

    return {"message": "Feature added successfully"}

#### PUT(REPLACE) ####
#### User replaces an old feature with the new one

async def put_item(collection_id: str, objectid: str, geometry: dict, envelope: list[float] | None = None,
    last_modification_date: datetime | None = None,
    updating_person: str | None = None,
    reason_for_update: str | None = None,
    creation_date: datetime | None = None,
    termination_date: datetime | None = None,
    properties: dict[str, Any] | None = None,
    geometry_properties: list | None = None,
):
    pool = await get_pool()

    collection = COLLECTIONS.get(collection_id)
    if collection is None:
        raise ValueError(f"Unknown collection: {collection_id}")

    objectclass_id = collection["objectclass_id"]

    ## helper function for property table
    _URI_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9+.-]*://")

    # citydb.datatype ids: 1=Undefined 2=Boolean 3=Integer 4=Double 5=String 6=URI 7=Timestamp
    def _property_columns(value):
        # returns: val_string, val_int, val_double, val_timestamp, val_uri, val_array, datatype_id
        if value is None:
            return None, None, None, None, None, None, 1
        if isinstance(value, bool):
            return None, int(value), None, None, None, None, 2
        if isinstance(value, int):
            return None, value, None, None, None, None, 3
        if isinstance(value, float):
            return None, None, value, None, None, None, 4
        if isinstance(value, (date, datetime)):
            return None, None, None, value, None, None, 7
        if isinstance(value, list):
            return None, None, None, None, None, json.dumps(value), 1
        if isinstance(value, str):
            if _URI_RE.match(value):
                return None, None, None, None, value, None, 6
            try:
                return None, None, None, datetime.fromisoformat(value), None, None, 7
            except ValueError:
                pass
            return value, None, None, None, None, None, 5
        return None, None, None, None, None, None, 1

    replace_feature = f"""
    UPDATE citydb.feature SET
        objectclass_id = $1,
        identifier = $2,
        identifier_codespace = $3,
        envelope = ST_3DMakeBox(ST_MakePoint($4, $5, $6), ST_MakePoint($7, $8, $9)),
        last_modification_date = $10,
        updating_person = $11,
        reason_for_update = $12,
        creation_date = $13,
        termination_date = $14

    WHERE objectid = $15
    RETURNING id
        """
    replace_geometry = f"""
        WITH deleted AS (
        DELETE FROM citydb.geometry_data WHERE feature_id = $4
        )
        INSERT INTO citydb.geometry_data (geometry, implicit_geometry, geometry_properties, feature_id)
        VALUES (ST_SetSRID(ST_GeomFromGeoJSON($1), 2056), $2, $3, $4)
    """
    delete_properties = f"""
        DELETE FROM citydb.property
        WHERE feature_id = $1
    """

    replace_properties = f"""
        INSERT INTO citydb.property (name, val_string, val_int, val_double, val_timestamp, val_uri, val_array, datatype_id, feature_id)
        VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)
    """

    async with pool.acquire() as conn:
        async with conn.transaction():
                feature_row = await conn.fetchrow (
                    replace_feature,
                    objectclass_id,
                    None,  # identifier
                    None,  # identifier_codespace
                    *(envelope or [None] * 6),
                    last_modification_date,
                    updating_person,
                    reason_for_update,
                    creation_date,
                    termination_date,
                    objectid,  # for WHERE objectid = $15
            )
                if feature_row is None:
                    raise ValueError(f"Feature not found: {objectid}")

                await conn.execute(
                    replace_geometry,
                    str(geometry), 
                    None, 
                    json.dumps(geometry_properties) if geometry_properties else None, 
                    feature_row["id"],)

                await conn.execute(
                    delete_properties, 
                    feature_row["id"])
                
                rows = [(name, *_property_columns(value), feature_row["id"]) for name, value in (properties or {}).items()]
                if rows:
                    await conn.executemany(replace_properties, rows)         


