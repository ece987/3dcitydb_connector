
from pydantic import BaseModel
from typing import Any

# In here we declare JSON-FG attributes

class Feature (BaseModel):
    type: str = "Feature"
    featureType: str
    coordRefSys: str
    place: dict [str,Any] | None = None #this parts holds the actual geometry
    geometry: dict[str, Any]
    properties: dict[str, Any]

class FeatureCollection(BaseModel):
    type: str = "FeatureCollection"
    features: list[Feature]
    numberReturned: int