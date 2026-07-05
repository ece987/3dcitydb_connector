from app.database.connection import get_pool
from app.models.collection import COLLECTIONS

### GET ####
### Calling items in the Blender scene

### fetch_items query the objectclass_id from citydb we can list what does the city model includes
async def fetch_collection(collection_id: str, bbox: list[float] | None = None) -> list[dict]:
    pool = await get_pool()

    collection = COLLECTIONS.get(collection_id)
    if collection is None:
         raise ValueError(f"Unknown collection: {collection_id}")
    
    objectclass_id = collection["objectclass_id"]

    bbox_filter = ""
    if bbox:
        bbox_filter = f"""
            AND ST_Intersects(
                gd.geometry::geometry,
                ST_Transform(ST_MakeEnvelope({bbox[0]}, {bbox[1]}, {bbox[2]}, {bbox[3]}, 4326), 25832)
            )
        """

    query = f"""
        SELECT f.objectid AS gmlid,
        ST_AsGeoJSON(ST_ForceCollection(gd.geometry::geometry))::json AS geometry,
        NULL::float AS measured_height
        FROM citydb.feature f
        JOIN citydb.geometry_data gd ON gd.feature_id = f.id
        WHERE f.objectclass_id  = {objectclass_id}
        {bbox_filter}
        LIMIT 1000
    """

    async with pool.acquire() as conn:
        rows = await conn.fetch(query)
    return [dict(r) for r in rows]

### fetch_item query one single feature with its geometry.
async def fetch_item(collection_id:str, object_id: str):
    pool = await get_pool()

    query = """
        SELECT f.objectid AS gmlid,
        ST_AsGeoJSON(ST_ForceCollection(gd.geometry::geometry))::json AS geometry,
        NULL::float AS measured_height
        FROM citydb.feature f
        JOIN citydb.geometry_data gd ON gd.feature_id = f.id
        WHERE f.objectid = $1
        """

    async with pool.acquire() as conn:
        row = await conn.fetchrow(query, object_id)
    return dict(row) if row else None



#### POST (Create) ####
#### User creates a new geometry(feature) in Blender and post it to the database

async def post_item(collection_id: str, objectid: str, geometry: dict):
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
            lineage,
            creation_date,
            termination_date,
            valid_from,
            valid_to
        )
        VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13)
        RETURNING id
    """

    insert_geometry = """
        INSERT INTO citydb.geometry_data (
            geometry,
            implicit_geometry,
            geometry_properties,
            feature_id
        )
        VALUES (ST_GeomFromGeoJSON($1), $2, $3, $4)
    """

    async with pool.acquire() as conn:
        async with conn.transaction():
            feature_row = await conn.fetchrow(
                insert_feature,
                objectclass_id, objectid,
                None, None, None, None, None, None, None, None, None, None, None
            )
            await conn.execute(
                insert_geometry,
                str(geometry), None, None, feature_row["id"]
            )

    return {"message": "Feature added successfully"}

