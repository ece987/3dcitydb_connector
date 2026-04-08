from pydantic import BaseModel
from typing import Any

class Feature(BaseModel):
    type: str = "Feature"
    id: str
    geometry: dict[str, Any]
    properties: dict[str, Any]

class FeatureCollection(BaseModel):
    type: str = "FeatureCollection"
    features: list[Feature]
    numberReturned: int