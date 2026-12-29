### Starting up the server to connect DB

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from app.endpoints import collections, items, conformance
from app.config import settings
from app.database.queries import NotFound, ensure_log_table

app = FastAPI(title="3DCityDB OGC API")

# the change-log table Blender's pushes are written to (created once, if missing)
@app.on_event("startup")
async def startup():
    await ensure_log_table()

# every "doesn't exist" error (collection, feature, LOD) answers 404 instead of crashing with 500
@app.exception_handler(NotFound)
async def not_found(request: Request, exc: NotFound):
    return JSONResponse(status_code=404, content={"detail": str(exc)})

app.include_router(collections.router)
app.include_router(items.router)
app.include_router(conformance.router)

# FastAPI writes OpenAPI 3.1, but /conformance declares oas30 (what the OGC test suite checks):
# rewrite 3.1's optional fields (anyOf [X, {"type": "null"}]) into 3.0's X + "nullable": true
def to_openapi30(node):
    if isinstance(node, list):
        return [to_openapi30(x) for x in node]
    if not isinstance(node, dict):
        return node
    node = {k: to_openapi30(v) for k, v in node.items()}
    options = node.get("anyOf")
    if isinstance(options, list) and {"type": "null"} in options:
        rest = [o for o in options if o != {"type": "null"}]
        del node["anyOf"]
        node.update(rest[0] if len(rest) == 1 else {"anyOf": rest})
        node["nullable"] = True
    return node

def openapi30():
    if not app.openapi_schema:
        schema = FastAPI.openapi(app)
        schema["openapi"] = "3.0.3"
        app.openapi_schema = to_openapi30(schema)
    return app.openapi_schema

app.openapi = openapi30

@app.get("/")
async def root(request: Request):
    base = str(request.base_url).rstrip("/")
    return {
        "title": "3DCityDB OGC API - Features",
        "links": [
            {"rel": "self", "type": "application/json", "title": "This document", "href": f"{base}/"},
            {"rel": "service-desc", "type": "application/vnd.oai.openapi+json;version=3.0", "title": "API definition", "href": f"{base}/openapi.json"},
            {"rel": "conformance", "type": "application/json", "title": "Conformance", "href": f"{base}/conformance"},
            {"rel": "data", "type": "application/json", "title": "Collections", "href": f"{base}/collections"},
        ],
    }

if __name__ == "__main__":
    uvicorn.run("app.main:app", host=settings.host, port=settings.port, reload=True)