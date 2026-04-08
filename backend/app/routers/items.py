from fastapi import APIRouter, Query
from app.services.crud import get_buildings

router = APIRouter()

@router.get("/collections/{collection_id}/items")
async def get_items(
    collection_id: str,
    bbox: str | None = Query(None, description="minx,miny,maxx,maxy")
):
    parsed_bbox = [float(x) for x in bbox.split(",")] if bbox else None
    return await get_buildings(parsed_bbox)