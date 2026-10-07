# In here we connect to the 3DCityDB

import asyncpg
from app.config import settings

_pool = None
_srid = None

async def get_pool():
    global _pool
    if _pool is None:
        _pool = await asyncpg.create_pool(settings.db_url)
    return _pool

# The CRS the database was set up with (3DCityDB stores one per database).
# Read once and cached; it can't change while the server runs.
async def get_srid() -> int:
    global _srid
    if _srid is None:
        pool = await get_pool()
        async with pool.acquire() as conn:
            _srid = await conn.fetchval("SELECT srid FROM citydb.database_srs")
    return _srid

def crs_uri(srid: int) -> str:
    return f"https://www.opengis.net/def/crs/EPSG/0/{srid}"
