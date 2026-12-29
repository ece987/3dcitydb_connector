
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

# "feature" block = the columns of the citydb.feature table
class FeatureMetadata(BaseModel):
    objectid: str
    envelope: list[float] | None = None  # [minx, miny, minz, maxx, maxy, maxz]
    objectclass_id: int
    identifier: str | None = None
    identifier_codespace: str | None = None
    lineage: str | None = None
    last_modification_date: str | None = None
    updating_person: str | None = None
    reason_for_update: str | None = None
    creation_date: str | None = None
    termination_date: str | None = None


class GeometryNode(BaseModel):
    # citydb.geometry_properties spells this "objectId"; the addon sends "objectid"
    model_config = ConfigDict(populate_by_name=True)

    # citydb code on children and in push payloads; a fetched root carries the JSON-FG name, e.g. "Polyhedron"
    type: int | str
    objectid: str | None = Field(default=None, alias="objectId")
    geometryIndex: int | None = None
    split_from: str | None = None  # UPDATE: new face made from this stored polygon (extrude, subdivide): joins its surface
    coordinates: list | None = None  # a polygon on leaves; on a fetched root, nested by its JSON-FG type
    appearance: list["AppearanceProperties"] | None = None
    children: list["GeometryNode"] | None = None
    lod: int | None = None
    lod_name: str | None = None
    geometry_type: int | None = None  # citydb code of a fetched root (9 Solid, 8 MultiSurface, ...); null on children
    stored_type: int | None = None  # fetched root: citydb code of the feature's own geometry at this LOD (UPDATE keeps it)
    objectclass_id: int | None = None  # CREATE: surface class tagged on this polygon in Blender (e.g. 709 WallSurface)
    attributes: dict[str, str] | None = None  # CREATE / REPLACE: attributes for that surface (e.g. ifcGlobalId)
    lineage: str | None = None  # CREATE / REPLACE, root only: where this LOD comes from, stored on its surfaces

class AppearanceProperties(BaseModel):
    objectid: str | None = None
    geometryIndex: int | None = None
    objectclass_id: int | None = None
    image_uri: str | None = None
    mime_type: str | None = None
    image_data: str | None = None  # CREATE only: a new picture from Blender, base64 (sent once per image)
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

# Spatial relation of the feature with a neighbouring feature, computed by PostGIS on fetch (not stored)
class ObjectRelation(BaseModel):
    relation: str                       # "touches" or "intersects"
    type: str                           # the neighbour's class, e.g. "Building"
    objectid: str                       # the neighbour

# citydb.address, reached via property.val_address_id (0..* per feature)
class Address(BaseModel):
    objectid: str | None = None
    street: str | None = None
    house_number: str | None = None
    zip_code: str | None = None
    city: str | None = None
    country: str | None = None

# One row of citydb.blender_log: a change pushed from Blender. On a push Blender sends one entry with its edit steps;
# the server fills in time, operation and message itself.
class LogEntry(BaseModel):
    time: str | None = None
    operation: str | None = None     # CREATE / UPDATE / REPLACE / DELETE
    message: str | None = None
    person: str | None = None
    steps: list[str] = []            # Blender edit operators since the previous push, e.g. "Extrude and Move (0, 0, 20.5)"

# "metadata" block = 3DCityDB's metadata schema (database_srs, objectclass, namespace, ade) + the feature's change log
class Metadata(BaseModel):
    srid: int | None = None
    srs_name: str | None = None
    objectclass: str | None = None
    is_toplevel: bool | None = None
    namespace: str | None = None
    ade: str | None = None           # name + version, only for ADE classes
    log: list[LogEntry] = []
    versions: list[History] = []

# Field order = JSON output order, grouped by block: conformance, identity, geometry, properties, relations, metadata
class Feature(BaseModel):
    conformsTo: list[str] = []
    coordRefSys: str | list[str]        # list = compound CRS [horizontal, vertical]
    type: str = "Feature"
    featureType: str
    id: str
    time: Time | None = None
    feature: FeatureMetadata
    geometry: dict[str, Any] | None = None
    place: Place | None = None
    properties: dict[str, Any] | None = {}  # JSON-FG allows null; on UPDATE null = attributes not sent
    address: list[Address] = []
    topological: list[Topological] = []
    object_to_object: list[ObjectRelation] | None = None  # null = touches / intersects nothing (or not computed)
    metadata: Metadata | None = None

class FeatureCollection(BaseModel):
    type: str = "FeatureCollection"
    conformsTo: list[str] = []          # JSON-FG: only on the root object, not on each feature
    coordRefSys: str | list[str] | None = None  # one CRS for all features (place coordinates)
    features: list[Feature]
    numberReturned: int
    numberMatched: int
    links: list[dict[str, Any]] = []
