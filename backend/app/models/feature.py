
from pydantic import BaseModel, ConfigDict, Field
from typing import Any

# In here we declare JSON-FG attribute
# Also in here I describe the composing method, which I tried to map EAV inside FGJSON.

# JSON-FG "time" allows exactly one of date / timestamp / interval.
# Validity (feature.valid_from/valid_to) maps to interval, with ".." for open-ended.
class Time(BaseModel):
    date: str | None = None
    timestamp: str | None = None
    interval: list[str] | None = None

class FeatureMetadata(BaseModel):
    objectid: str
    envelope: list[float] | None = None  # [minx, miny, minz, maxx, maxy, maxz]
    objectclass_id: int


class GeometryNode(BaseModel):
    # citydb.geometry_properties spells this "objectId"; the addon sends "objectid"
    model_config = ConfigDict(populate_by_name=True)

    # citydb code on children and in push payloads; a fetched root carries the JSON-FG name, e.g. "Polyhedron"
    type: int | str
    objectid: str | None = Field(default=None, alias="objectId")
    geometryIndex: int | None = None
    coordinates: list | None = None  # a polygon on leaves; on a fetched root, nested by its JSON-FG type
    appearance: list["AppearanceProperties"] | None = None
    children: list["GeometryNode"] | None = None
    lod: int | None = None
    lod_name: str | None = None
    geometry_type: int | None = None  # citydb code of a fetched root (9 Solid, 8 MultiSurface, ...); null on children

class AppearanceProperties(BaseModel):
    objectid: str | None = None
    geometryIndex: int | None = None
    objectclass_id: int | None = None
    image_uri: str | None = None
    mime_type: str | None = None
    tex_image_id: int | None = None
    tex_wrap_mode: str | None = None
    tex_texture_type: str | None = None
    texture_mapping: list[list[list[float]]] | None = None
    world_to_texture_mapping: list[list[list[float]]] | None = None
    georeferenced_texture_mapping: list[list[list[float]]] | None = None
    shininess: float | None = None
    transparency: float | None = None
    ambient_intensity: float | None = None
    specular_color: str | None = None
    diffuse_color: str | None = None
    emissive_color: str | None = None
    is_smooth: bool | None = None
    gt_orientation: list[list[list[float]]] | None = None
    gt_reference_point: list[float] | None = None
    is_front: bool | None = None
    theme: str | None = None

class History(BaseModel):
    role: str  # e.g. "predecessorVersion" / "successorVersion"
    validFrom: str | None = None
    validTo: str | None = None
    reasonForUpdate: str | None = None
    href: str | None = None

class Place(BaseModel):
    type: str | None = None
    geometries: list[GeometryNode]
    coordinates: list | None = None  # nested by type; absent for a GeometryCollection
    appearance: list[AppearanceProperties] = []

class PropertyItem(BaseModel):
    name: str
    value: Any

class Topological(BaseModel):
    type: str                           # objectclass classname, e.g. "WallSurface"
    objectid: str
    role: str | None = None             # property.name: boundary / buildingPart / from / to
    relation_type: int | None = None    # property.val_relation_type: composition vs association
    parent_objectid: str | None = None  # keeps the hierarchy reconstructable
    link: str | None = None

# citydb.address, reached via property.val_address_id (0..* per feature)
class Address(BaseModel):
    objectid: str | None = None
    street: str | None = None
    house_number: str | None = None
    zip_code: str | None = None
    city: str | None = None
    country: str | None = None

class Metadata(BaseModel):
    identifier: str | None = None
    identifier_codespace: str | None = None
    last_modification_date: str | None = None
    updating_person: str | None = None
    reason_for_update: str | None = None
    creation_date: str | None = None
    termination_date: str | None = None
    lineage: str | None = None
    versions: list[History] = []

class Feature(BaseModel):
    type: str = "Feature"
    featureType: str
    id: str
    conformsTo: list[str] = []
    coordRefSys: str
    geometry: dict[str, Any] | None = None
    time: Time | None = None
    feature: FeatureMetadata
    place: Place | None = None
    topological: list[Topological] = []
    properties: dict[str, Any] = {}
    address: list[Address] = []
    metadata: Metadata | None = None

class FeatureCollection(BaseModel):
    type: str = "FeatureCollection"
    features: list[Feature]
    numberReturned: int
    numberMatched: int
    links: list[dict[str, Any]] = []
