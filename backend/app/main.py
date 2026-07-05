### Starting up the server to connect DB

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import uvicorn
from fastapi import FastAPI
from app.endpoints import collections, items, conformance
from app.config import settings

app = FastAPI(title="3DCityDB OGC API")

app.include_router(collections.router)
app.include_router(items.router)
app.include_router(conformance.router)

@app.get("/")
async def root():
    return {"title": "3DCityDB OGC API - Features", "links": [
        {"rel": "conformance", "href": "/conformance"},
        {"rel": "data", "href": "/collections"},
    ]}

if __name__ == "__main__":
    uvicorn.run("app.main:app", host=settings.host, port=settings.port, reload=True)