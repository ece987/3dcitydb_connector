### Starting up the server to connect DB

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import uvicorn
from fastapi import FastAPI, Request
from app.endpoints import collections, items, conformance
from app.config import settings

app = FastAPI(title="3DCityDB OGC API")

app.include_router(collections.router)
app.include_router(items.router)
app.include_router(conformance.router)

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