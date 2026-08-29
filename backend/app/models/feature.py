
from pydantic import BaseModel
from typing import Any

# In here we declare JSON-FG attribute
# Also in here I describe the composing method, which I tried to map EAV inside FGJSON.

class TimeInstant(BaseModel):
    timestamp: str

class FeatureMetadata(BaseModel):
    objectid: str
    envelope: list[float] | None = None  # [minx, miny, minz, maxx, maxy, maxz]
    objectclass_id: int
    last_modification_date: str | None = None
    updating_person: str | None = None
    reason_for_update: str | None = None
    creation_date: str | None = None
    termination_date: str | None = None

class GeometryNode(BaseModel):
    type: int
    objectid: str | None = None
    geometryIndex: int | None = None
    coordinates: list[list[list[float]]] | None = None
    children: list["GeometryNode"] | None = None

class Place(BaseModel):
    type: str  # JSON-FG geometry type, e.g. "Polyhedron"
    geometries: list[GeometryNode]
    coordinates: list[list[list[list[list[float]]]]] | None = None  # shells > polygons > rings > points > [x,y,z]

class PropertyItem(BaseModel):
    name: str
    value: Any

class Topological(BaseModel):
    type: str
    objectid: str
    link: str | None = None

class Feature(BaseModel):
    type: str = "Feature"
    id: str
    conformsTo: list[str] = []
    coordRefSys: str
    geometry: dict[str, Any] | None = None
    time: TimeInstant | None = None
    feature: FeatureMetadata
    place: Place | None = None
    topological: list[Topological] = []
    properties: dict[str, Any] = {}
    featureType: str

class FeatureCollection(BaseModel):
    type: str = "FeatureCollection"
    features: list[Feature]
    numberReturned: int
    numberMatched: int
    links: list[dict[str, Any]] = []
