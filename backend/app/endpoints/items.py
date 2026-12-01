import uuid
from fastapi import APIRouter, Query, Request, Response, HTTPException
from fastapi.responses import JSONResponse
from app.operators.crud import create_feature, replace_feature, update_feature, delete_feature
from app.operators.read import get_feature, get_texture, get_collection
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
    body = result.model_dump()
    for feature in body["features"]:
        # JSON-FG schema: inside a collection these two only exist on the root (the collection)
        del feature["conformsTo"], feature["coordRefSys"]
    return body

@router.get("/textures/{tex_image_id}")
async def get_texture_image(
    tex_image_id: int,
):
    result = await get_texture(tex_image_id)
    if result is None:
        raise HTTPException(status_code=404, detail=f"Texture {tex_image_id} not found")
    return Response(content=result["image_data"], media_type=result["mime_type"])

@router.get("/collections/{collection_id}/items/{feature_id}", response_class=GeoJSONResponse)
async def get_item(
    collection_id: str,
    feature_id: str
):
    result = await get_feature(collection_id, feature_id)  # unknown id -> NotFound -> 404
    return result.model_dump()

#### CREATE (POST) ####
# OGC API Features Part 4: success = 201 Created + a Location header pointing at the new feature (Req 6A/6B)
async def _created(collection_id: str, feature: Feature, feature_id: str, request: Request, response: Response):
    result = await create_feature(collection_id, feature, feature_id)
    response.status_code = 201
    response.headers["Location"] = f"{str(request.base_url).rstrip('/')}/collections/{collection_id}/items/{feature_id}"
    return result

# the standard's path: POST to the items endpoint (Req 2); the id comes from the body, or the server assigns one
# when it is empty (Req 5 / Permission 3)
@router.post("/collections/{collection_id}/items")
async def post_items(collection_id: str, feature: Feature, request: Request, response: Response):
    if not feature.id.strip():
        feature.id = feature.feature.objectid = f"feature_{uuid.uuid4()}"
    return await _created(collection_id, feature, feature.id, request, response)

# the Blender client's path: the id is chosen by the client and given in the URL
@router.post("/collections/{collection_id}/items/{feature_id}")
async def post_item(
    collection_id: str,
    feature_id : str,
    feature: Feature,
    request: Request,
    response : Response,
    ):
    return await _created(collection_id, feature, feature_id, request, response)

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


### UPDATE (PATCH) ####
@router.patch("/collections/{collection_id}/items/{feature_id}")
async def update_item(
    collection_id:str,
    feature_id:str,
    feature: Feature,
    request: Request,
    response: Response,
    ):
    return await update_feature(collection_id, feature, feature_id)

### DELETE (DELETE) ####
@router.delete("/collections/{collection_id}/items/{feature_id}")
async def delete_item(
    collection_id:str,
    feature_id:str,
    request: Request,
    response: Response,
    ):
    return await delete_feature(collection_id, feature_id)

### OPTIONS: which methods each endpoint supports (Part 4 Req 17A: PATCH must be declared here) ####
@router.options("/collections/{collection_id}/items")
async def options_items(collection_id: str):
    return Response(status_code=204, headers={"Allow": "GET, POST, OPTIONS"})

@router.options("/collections/{collection_id}/items/{feature_id}")
async def options_item(collection_id: str, feature_id: str):
    return Response(status_code=204, headers={"Allow": "GET, POST, PUT, PATCH, DELETE, OPTIONS"})