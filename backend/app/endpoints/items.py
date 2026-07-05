from fastapi import APIRouter, Query, Response
from app.operators.crud import create_feature
from app.operators.read import get_feature, get_collection
from app.models.feature import Feature


router = APIRouter()

#### DECLARING CRUD OPERATIONS FOR ITEMS ONLY ######
# Note: response body declaration is based on JSON-FG altough, it shown as GeoJSON in the documentation.

#### GET (READ) ####
@router.get("/collections/{collection_id}/items")
async def get_items(
    collection_id: str,
    bbox: str | None = Query(None, description="minx,miny,maxx,maxy")
):
    parsed_bbox = [float(x) for x in bbox.split(",")] if bbox else None
    return await get_collection(collection_id, parsed_bbox)

@router.get("/collections/{collection_id}/items/{feature_id}")
async def get_item(
    collection_id: str,
    feature_id: str
):
    return await get_feature(collection_id, feature_id)

#### CREATE (POST) ####
@router.post("/collections/{collection_id}/items/{feature_id}")
async def post_item(
    collection_id: str, #not sure about this part
    feature: Feature,
    feature_id : str,
    response : Response,
    ):
    return await create_feature(collection_id, feature)