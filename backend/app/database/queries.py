from app.database.connection import get_pool

async def fetch_buildings(bbox: list[float] | None = None) -> list[dict]:
    pool = await get_pool()

    bbox_filter = ""
    if bbox:
        bbox_filter = f"""
            AND ST_Intersects(
                gd.geometry::geometry,
                ST_Transform(ST_MakeEnvelope({bbox[0]}, {bbox[1]}, {bbox[2]}, {bbox[3]}, 4326), 25832)
            )
        """

    query = f"""
        SELECT
            f.objectid AS gmlid,
            ST_AsGeoJSON(ST_ForceCollection(gd.geometry::geometry))::json AS geometry,
            NULL::float AS measured_height
        FROM citydb.feature f
        JOIN citydb.geometry_data gd ON gd.feature_id = f.id
        WHERE f.objectclass_id IN (901, 902)
        {bbox_filter}
        LIMIT 1000
    """

    async with pool.acquire() as conn:
        rows = await conn.fetch(query)
    return [dict(r) for r in rows]
