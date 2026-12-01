import bpy
from .object_classes import OBJECT_CLASSES, surface_classes
from .utils import api_client

CLASS_NAME = {cid: name for cid, name, _ in OBJECT_CLASSES}
_face_class_items = []  # Blender needs the dropdown's strings kept alive while it shows them


# Surface dropdown next to "Tag Faces": the surfaces the chosen collection's class can have (the class Create stores
# the feature as), plus "(none)" to untag. Collection class unknown (server not reached): the panel's Object Class.
def face_class_items(self, context):
    objectclass_id = self.collection_class or self.objectclass_id
    _face_class_items[:] = [("0", "(none)", "Untag: the faces stay only in the feature's own geometry")] + \
        [(str(cid), CLASS_NAME[cid], "") for cid in surface_classes(objectclass_id)]
    return _face_class_items


# Collection field changed (picked, typed, or set by Connect): ask the server which class its features are
# (GET /collections/{id}, works also for a collection without data yet). 0 = unknown.
def collection_changed(self, context):
    try:
        info = api_client.get(f"{self.server_url}/collections/{self.collection_id}", timeout=5)
        self.collection_class = info.get("objectclassId") or 0
    except Exception:
        self.collection_class = 0


class CityDBPropertyItem(bpy.types.PropertyGroup):
    key: bpy.props.StringProperty(
        name="Key",
        description="Name of this thematic property, e.g. 'height' or 'roof_type'",
    )
    value: bpy.props.StringProperty(
        name="Value",
        description="Value assigned to this property, e.g. '10.5' or 'flat'",
    )


# one collection of the connected database, for the Collection dropdown (only its built-in "name" is used)
class CityDBCollectionItem(bpy.types.PropertyGroup):
    pass


class CityDBTopologicalItem(bpy.types.PropertyGroup):
    objectid: bpy.props.StringProperty(name="Name")
    type: bpy.props.StringProperty(name="Collection")
    link: bpy.props.StringProperty(name="Link")


class CityDBProperties(bpy.types.PropertyGroup):
    server_url: bpy.props.StringProperty(
        name="Server",
        description="Base URL of the 3DCityDB backend API, e.g. http://localhost:8000",
        default="http://localhost:8000",
    )
    collection_id: bpy.props.StringProperty(
        name="Collection",
        description="Name of the feature collection to fetch from or push to, e.g. 'buildings'",
        default="buildings",
        update=collection_changed,
    )
    collection_class: bpy.props.IntProperty(default=0)  # class of the collection's features, from the server
    collections: bpy.props.CollectionProperty(type=CityDBCollectionItem)  # filled by Connect from GET /collections
    feature_id: bpy.props.StringProperty(
        name="Feature ID",
        description="ID (gmlid) of a specific feature; leave empty to fetch all features in the collection",
        default="",
    )
    bbox: bpy.props.StringProperty(
        name="BBox",
        description="Area for a collection fetch as minLon,minLat,maxLon,maxLat; pick it with the map button",
        default="",
    )
    create_lod: bpy.props.EnumProperty(
        name="LOD",
        description="Level of detail the new feature's geometry is stored as (CityGML 3.0: LOD 0 = surfaces, "
                    "LOD 1 = closed solid, LOD 2 / 3 = solid or surfaces)",
        items=[("0", "LOD 0", "Footprint / roof-edge surfaces (open mesh)"),
               ("1", "LOD 1", "Block model (closed mesh)"),
               ("2", "LOD 2", "Roof shapes (closed or open mesh)"),
               ("3", "LOD 3", "Detailed outer shell (closed or open mesh)")],
        default="2",
    )
    face_class: bpy.props.EnumProperty(
        name="Surface",
        description="Surface class the selected faces get with Tag Faces; Create stores each tagged patch as a "
                    "child feature (e.g. WallSurface) of the new feature",
        items=face_class_items,
    )
    all_types: bpy.props.BoolProperty(
        name="All feature types",
        description="Area fetch: every standalone feature type (buildings, bridges, terrain, ...), not only the collection above",
        default=False,
    )
    crs: bpy.props.StringProperty(
        name="CRS",
        description="Coordinate reference system of the database, taken from the last fetch",
        default="",
    )
    session_active: bpy.props.BoolProperty(
        name="Session Active",
        description="Whether the last connection attempt to the server succeeded",
        default=False,
    )
    unsaved_changes: bpy.props.BoolProperty(
        name="Unsaved Changes",
        description="Whether there are local edits that haven't been pushed to the server yet",
        default=False,
    )
    properties: bpy.props.CollectionProperty(type=CityDBPropertyItem)
    properties_feature: bpy.props.StringProperty(
        name="Attributes of",
        description="Feature whose attributes the panel shows (set on fetch); UPDATE sends them only for this feature",
        default="",
    )
    properties_index: bpy.props.IntProperty(
        name="Properties Index",
        description="Currently selected row in the thematic properties list",
        default=0,
    )

    topological: bpy.props.CollectionProperty(type=CityDBTopologicalItem)
    topological_index: bpy.props.IntProperty(
        name="Related Features",
        description="Currently selected row in the related-features list",
        default=0,
    )

    objectclass_id: bpy.props.EnumProperty(
        name="Object Class",
        description="CityGML object class from the 3DCityDB schema, e.g. Building",
        items=[
            (str(cid), f"{name} ({cid})", "")
            for cid, name, is_abstract in OBJECT_CLASSES
            if not is_abstract
        ],
    )
    envelope: bpy.props.FloatVectorProperty(
        name="Envelope",
        description="Bounding box of the feature as [minx, miny, minz, maxx, maxy, maxz]",
        size=6,
        default=(0.0, 0.0, 0.0, 0.0, 0.0, 0.0),
    )
    last_modification_date: bpy.props.StringProperty(
        name="Last Modification Date",
        description="Date this feature was last modified, ISO format e.g. 2026-08-03",
        default="",
    )
    updating_person: bpy.props.StringProperty(
        name="Updating Person",
        description="Name or ID of the person who last updated this feature",
        default="",
    )
    reason_for_update: bpy.props.StringProperty(
        name="Reason for Update",
        description="Free-text explanation of why this feature was created or changed",
        default="",
    )
    creation_date: bpy.props.StringProperty(
        name="Creation Date",
        description="Date this feature was first created, ISO format e.g. 2026-08-03",
        default="",
    )
    termination_date: bpy.props.StringProperty(
        name="Termination Date",
        description="Date this feature was terminated/retired, if applicable",
        default="",
    )
    # read-only citydb.feature columns from the fetched JSON-FG (Blender never writes these back)
    identifier: bpy.props.StringProperty(name="Identifier", default="")
    identifier_codespace: bpy.props.StringProperty(name="Codespace", default="")
    lineage: bpy.props.StringProperty(name="Lineage", default="")
    valid_from: bpy.props.StringProperty(name="Valid From", description="JSON-FG time: start of real-world validity", default="")
    valid_to: bpy.props.StringProperty(name="Valid To", description="JSON-FG time: end of real-world validity", default="")

    # JSON-FG "metadata" = 3DCityDB's metadata schema (database_srs, objectclass, namespace, ade), read-only
    srid: bpy.props.StringProperty(name="SRID", default="")
    srs_name: bpy.props.StringProperty(name="SRS Name", default="")
    objectclass_name: bpy.props.StringProperty(name="Class", default="")
    is_toplevel: bpy.props.StringProperty(name="Top-Level", default="")
    namespace: bpy.props.StringProperty(name="Namespace", default="")
    ade: bpy.props.StringProperty(name="ADE", default="")

    # geometry_type: bpy.props.EnumProperty(...)  # TODO: for CRUD operations, not wired up yet


def register():
    bpy.utils.register_class(CityDBPropertyItem)
    bpy.utils.register_class(CityDBCollectionItem)
    bpy.utils.register_class(CityDBTopologicalItem)
    bpy.utils.register_class(CityDBProperties)
    bpy.types.Scene.citydb = bpy.props.PointerProperty(type=CityDBProperties)


def unregister():
    del bpy.types.Scene.citydb
    bpy.utils.unregister_class(CityDBProperties)
    bpy.utils.unregister_class(CityDBTopologicalItem)
    bpy.utils.unregister_class(CityDBCollectionItem)
    bpy.utils.unregister_class(CityDBPropertyItem)
