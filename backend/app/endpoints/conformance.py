from fastapi import APIRouter

router = APIRouter()

@router.get("/conformance")
async def get_conformance():
    return {
        "conformsTo": [
            "http://www.opengis.net/spec/ogcapi-features-1/1.0/conf/core",
            "http://www.opengis.net/spec/ogcapi-features-1/1.0/conf/oas30",
            "http://www.opengis.net/spec/ogcapi-features-1/1.0/conf/geojson",
            # Part 4 (draft): POST/PUT/DELETE + PATCH. Not "features": that class expects JSON Merge Patch bodies,
            # while PATCH here takes JSON-FG with polygon ids (face-level UPDATE)
            "http://www.opengis.net/spec/ogcapi-features-4/1.0/conf/create-replace-delete",
            "http://www.opengis.net/spec/ogcapi-features-4/1.0/conf/update",
        ]
    }
