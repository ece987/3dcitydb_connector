import bpy
from .object_classes import OBJECT_CLASSES


class CityDBPropertyItem(bpy.types.PropertyGroup):
    key: bpy.props.StringProperty(
        name="Key",
        description="Name of this thematic property, e.g. 'height' or 'roof_type'",
    )
    value: bpy.props.StringProperty(
        name="Value",
        description="Value assigned to this property, e.g. '10.5' or 'flat'",
    )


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
    )
    feature_id: bpy.props.StringProperty(
        name="Feature ID",
        description="ID (gmlid) of a specific feature; leave empty to fetch all features in the collection",
        default="",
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

    # geometry_type: bpy.props.EnumProperty(...)  # TODO: for CRUD operations, not wired up yet


def register():
    bpy.utils.register_class(CityDBPropertyItem)
    bpy.utils.register_class(CityDBTopologicalItem)
    bpy.utils.register_class(CityDBProperties)
    bpy.types.Scene.citydb = bpy.props.PointerProperty(type=CityDBProperties)


def unregister():
    del bpy.types.Scene.citydb
    bpy.utils.unregister_class(CityDBProperties)
    bpy.utils.unregister_class(CityDBTopologicalItem)
    bpy.utils.unregister_class(CityDBPropertyItem)
