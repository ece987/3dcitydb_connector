from fastapi import APIRouter, Query, Response
from app.operators.crud import get_feature, create_feature, replace_feature, update_feature, delete_feature

router = APIRouter()

#### DECLARING CRUD OPERATIONS FOR ITEMS ONLY ######
# Note: response body declaration is based on JSON-FG altough, it shown as GeoJSON in the documentation.

#### READ ####
@router.get("/collections/{collection_id}/items") # OGC API router -> coming from the documentation
async def get_item(
    collection_id: str,
    bbox: str | None = Query(None, description="minx,miny,maxx,maxy")
):
    parsed_bbox = [float(x) for x in bbox.split(",")] if bbox else None
    return await get_feature(parsed_bbox)

#### CREATE (POST) ####
@router.post("/collections/{collection_id}/items/{feature_id}")
async def post_item(
    collection_id: str, #not sure about this part
    feature = Feature,
    response: Response,
    ):
    return await create_feature

#### REPLACE (PUT) ####
@router.put("/collections/{collection_id}/items/{feature_id}")
async def replace_items(
    collection_id: str,
    feature = Feature,
    response
):
    return await replace_feature
    
#### UPDATE (PATCH) ####
@router.patch("/collections/{collection_id}/items/{feature_id}")
async def update_items(

):
    return await update_feature

#### DELETE (DELETE) ####
@router.patch("/collections/{collection_id}/items/{feature_id}")
async def delete_items(
):
    return await delete_feature