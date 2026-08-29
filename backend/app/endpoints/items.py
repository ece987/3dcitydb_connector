from fastapi import APIRouter, Query, Request, Response
from fastapi.responses import JSONResponse
from app.operators.crud import create_feature, replace_feature
from app.operators.read import get_feature, get_collection
from app.models.feature import Feature


router = APIRouter()

#### DECLARING CRUD OPERATIONS FOR ITEMS ONLY ######
# Note: response body declaration is based on JSON-FG altough, it shown as GeoJSON in the documentation.

class GeoJSONResponse(JSONResponse):
    media_type = "application/geo+json"

#### GET (READ) ####
@router.get("/collections/{collection_id}/items", response_class=GeoJSONResponse)
async def get_items(
    collection_id: str,
    request: Request,
    bbox: str | None = Query(None, description="minx,miny,maxx,maxy"),
    limit: int = Query(1000, ge=1, le=3000),
    offset: int = Query(0, ge=0),
):
    parsed_bbox = [float(x) for x in bbox.split(",")] if bbox else None
    base_url = str(request.base_url).rstrip("/")
    result = await get_collection(collection_id, parsed_bbox, limit, offset, base_url)
    return result.model_dump()

@router.get("/collections/{collection_id}/items/{feature_id}", response_class=GeoJSONResponse)
async def get_item(
    collection_id: str,
    feature_id: str
):
    result = await get_feature(collection_id, feature_id)
    return result.model_dump() if result else None

#### CREATE (POST) ####
@router.post("/collections/{collection_id}/items/{feature_id}")
async def post_item(
    collection_id: str,
    feature_id : str,
    feature: Feature,
    request: Request,
    response : Response,
    ):
    return await create_feature(collection_id, feature)

### REPLACE (PUT) ####
@router.put("/collections/{collection_id}/items/{feature_id}")
async def replace_item(
    collection_id:str,
    feature_id:str,
    feature: Feature,
    request: Request,
    response: Response,
    ):
    return await replace_feature(collection_id, feature, feature_id)