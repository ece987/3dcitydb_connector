from fastapi import APIRouter, Request
from app.config import settings
from app.models.collection import COLLECTIONS
from app.database.queries import fetch_extent, fetch_avaliable_objectclasses

router = APIRouter()

#### GET (READ) ####

def _extent(bbox: list[float] | None) -> dict | None:
    if bbox is None:
        return None
    return {"spatial": {"bbox": [bbox], "crs": "http://www.opengis.net/def/crs/OGC/1.3/CRS84"}}

### First we list all the avaliable collections(objectclasses) in the DB
@router.get("/collections")
async def list_collections(request: Request):
    base = str(request.base_url).rstrip("/")
    present = set(await fetch_avaliable_objectclasses())

    collections = []
    for cid, info in COLLECTIONS.items():
        if info["objectclass_id"] not in present:
            continue 
        bbox = await fetch_extent(cid)
        entry = {
            "id": cid,
            "title": info["name"],
            "links": [{"rel": "items", "type": "application/geo+json", "href": f"{base}/collections/{cid}/items"}]
        }

        extent = _extent(bbox)
        if extent:
            entry["extent"] = extent
        collections.append(entry)

    return {"collections":collections}


### Then we select one of them so we can proceede to select item that belongs to the collection.
@router.get("/collections/{collection_id}")
async def get_collection(collection_id: str, request: Request):
    base = str(request.base_url).rstrip("/")
    bbox = await fetch_extent(collection_id)
    result = {
        "id": collection_id,
        "title": "LoD1 Buildings",
        "links": [
            {"rel": "self", "type": "application/json", "title": "This collection", "href": f"{base}/collections/{collection_id}"},
            {"rel": "items", "type": "application/geo+json", "title": "Items", "href": f"{base}/collections/{collection_id}/items"},
        ]
    }
    extent = _extent(bbox)
    if extent:
        result["extent"] = extent
    return result
