from pydantic import BaseModel
from typing import Any

class FeatureCollection(BaseModel):
    type: str = FeatureCollection


