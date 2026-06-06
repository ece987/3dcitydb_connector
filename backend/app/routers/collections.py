from fastapi import APIRouter
from app.config import settings

router = APIRouter()
Collections
# GET METHODS ->
@router.get("/collections")
async def list_collections():
    return {
        "collections": [{
            "id": settings.collection_id,
            "title": "LoD1 Buildings",
            "links": [{"rel": "items", "href": f"/collections/{settings.collection_id}/items"}]
        }]
    }

@router.get("/collections/{collection_id}")
async def get_collection(collection_id: str):
    return {
        "id": collection_id,
        "title": "LoD1 Buildings",
        "links": []
    }

#POST METHODS ->
@router.post("/collections")
async def post_collections():
    return {
        json.status(200)
    } 
