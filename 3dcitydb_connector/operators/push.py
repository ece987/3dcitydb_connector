### POST the changes on the called feature.
### This file is reponsible for CREATE(PATCH), REPLACE(PATCH), UPDATE(PUT), DELETE(DELETE)

import bpy
from ..processors.converters import mesh_to_fgjson
from ..utils import api_client
from ..processors.converters import mesh_to_place
from ..object_classes import OBJECT_CLASSES

### Blender -> real coordinates ###
# matrix_world @ v.co = vertex in scene space (includes moving/rotating/scaling the object),
# a small number measured from the scene reference. mesh_to_place / mesh_to_fgjson add
# "origin" back, so origin = scene reference gives real CRS coordinates (64-bit Python floats).
def world_mesh(obj, scene):
    ref = scene.get("citydb_ref")
    if ref is None:
        return None
    matrix = obj.matrix_world
    return {
        "vertices": [list(matrix @ v.co) for v in obj.data.vertices],
        "faces": [list(p.vertices) for p in obj.data.polygons],
        "origin": [float(c) for c in ref],
    }

### ADDING FEATURE ###
class CITYDB_OT_add_feature(bpy.types.Operator):
    bl_idname = "citydb.add_feature"
    bl_label = "Add New Feature"

    def execute(self, context):

        obj = bpy.context.active_object # get what's on the scene

        mesh = world_mesh(obj, context.scene)
        if mesh is None:
            self.report({"ERROR"}, "No reference point in this scene: fetch a feature from this database first.")
            return {"CANCELLED"}
        properties = bpy.context.scene.citydb ### store user assigned properties

        # coordinates must go back in the CRS they came from; the server rejects any other
        crs = obj.get("crs") or properties.crs
        if not crs:
            self.report({"ERROR"}, "Unknown database CRS: fetch a feature from this database first.")
            return {"CANCELLED"}

        geometry = mesh_to_fgjson(mesh, crs) #convert mesh to fg-json (key-value pairs) as a geometry variable

        place = mesh_to_place(mesh, properties.feature_id, crs, obj.get("geometry_type", 9))

        data_file = combined_fgjson(geometry, place, properties, crs)

        api_client.create_item(properties.server_url, properties.collection_id, properties.feature_id, data_file)
        self.report({"INFO"}, "Feature created successfully.")
        return {"FINISHED"}
    
### ASSIGNING PROPERTIES ###
class CityDB_OT_add_propety(bpy.types.Operator):
    bl_idname = "citydb.add_property"
    bl_label = "Add Property"

    def execute(self,context):
        context.scene.citydb.properties.add()
        return {"FINISHED"}
    
class CityDB_OT_remove_propety(bpy.types.Operator):
    bl_idname = "citydb.remove_property"
    bl_label = "Remove Property"

    def execute(self, context):
        context.scene.citydb.properties.remove(context.scene.citydb.properties_index)
        return {"FINISHED"}

def register():
    bpy.utils.register_class(CITYDB_OT_add_feature)
    bpy.utils.register_class(CityDB_OT_add_propety)
    bpy.utils.register_class(CityDB_OT_remove_propety)
    bpy.utils.register_class(CITYDB_OT_replace_feature)
    bpy.utils.register_class(CITYDB_OT_delete_feature)

def unregister():
    bpy.utils.unregister_class(CITYDB_OT_add_feature)
    bpy.utils.unregister_class(CityDB_OT_add_propety)
    bpy.utils.unregister_class(CityDB_OT_remove_propety)
    bpy.utils.unregister_class(CITYDB_OT_replace_feature)
    bpy.utils.unregister_class(CITYDB_OT_delete_feature)
    
     
# Replacing a Feature (REPLACE)

class CITYDB_OT_replace_feature(bpy.types.Operator):
    bl_idname = "citydb.replace_feature"
    bl_label = "Replace Feature"

    def execute(self, context):

        obj = bpy.context.active_object # get what's on the scene

        # REPLACE overwrites the feature this object was fetched from, not the one typed in the panel
        if obj is None or obj.get("feature_id") is None:
            self.report({"ERROR"}, "Select a fetched feature object (needs feature_id).")
            return {"CANCELLED"}
        feature_id = obj["feature_id"]

        mesh = world_mesh(obj, context.scene)
        if mesh is None:
            self.report({"ERROR"}, "No reference point in this scene: fetch a feature from this database first.")
            return {"CANCELLED"}
        properties = bpy.context.scene.citydb ### store user assigned properties

        # coordinates must go back in the CRS they came from; the server rejects any other
        crs = obj.get("crs") or properties.crs
        if not crs:
            self.report({"ERROR"}, "Unknown database CRS: fetch a feature from this database first.")
            return {"CANCELLED"}

        geometry = mesh_to_fgjson(mesh, crs) #convert mesh to fg-json (key-value pairs) as a geometry variable

        place = mesh_to_place(mesh, feature_id, crs, obj.get("geometry_type", 9))

        data_file = combined_fgjson(geometry, place, properties, crs)
        # the object knows which feature it is; the panel may show another one
        data_file["id"] = feature_id
        data_file["feature"]["objectid"] = feature_id

        try:
            api_client.replace_item(properties.server_url, properties.collection_id, feature_id, data_file)
        except RuntimeError as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        self.report({"INFO"}, f"Feature {feature_id} replaced successfully.")
        return {"FINISHED"}
    
### ASSIGNING PROPERTIES ###
class CityDB_OT_add_propety(bpy.types.Operator):
    bl_idname = "citydb.add_property"
    bl_label = "Add Property"

    def execute(self,context):
        context.scene.citydb.properties.add()
        return {"FINISHED"}
    
class CityDB_OT_remove_propety(bpy.types.Operator):
    bl_idname = "citydb.remove_property"
    bl_label = "Remove Property"

    def execute(self, context):
        context.scene.citydb.properties.remove(context.scene.citydb.properties_index)
        return {"FINISHED"}
    
# Updating a Feature with its nested geometries (UPDATE)

class CITYDB_OT_update_feature(bpy.types.Operator):
    bl_idname = "citydb.update_feature"
    bl_label = "Update Feature"

    def execute(self, context):

        obj = bpy.context.active_object

        # UPDATE overwrites an existing feature's LOD, so the object must come from a fetch
        if obj is None or obj.get("feature_id") is None or obj.get("lod") is None:
            self.report({"ERROR"}, "Select a fetched feature object (needs feature_id and lod).")
            return {"CANCELLED"}

        # in Edit Mode attributes still point to the edit-mesh (BMesh); leaving it writes everything into obj.data
        was_editing = obj.mode == "EDIT"
        if was_editing:
            bpy.ops.object.mode_set(mode="OBJECT")

        attr = obj.data.attributes.get("polygon_objectid")          # bpy: mesh attribute, or None
        face_ids = [d.value.decode() for d in attr.data] if attr else None

        mesh = world_mesh(obj, context.scene)

        if was_editing:
            bpy.ops.object.mode_set(mode="EDIT")

        if mesh is None:
            self.report({"ERROR"}, "No reference point in this scene: fetch a feature from this database first.")
            return {"CANCELLED"}
        if face_ids is not None and len(face_ids) != len(mesh["faces"]):
            self.report({"ERROR"}, f"Face ids ({len(face_ids)}) don't match faces ({len(mesh['faces'])}).")
            return {"CANCELLED"}
        properties = bpy.context.scene.citydb 

        # coordinates must go back in the CRS they came from; the server rejects any other
        crs = obj.get("crs") or properties.crs
        if not crs:
            self.report({"ERROR"}, "Unknown database CRS: fetch a feature from this database first.")
            return {"CANCELLED"}

        geometry = mesh_to_fgjson(mesh, crs) #convert mesh to fg-json (key-value pairs) as a geometry variable

        place = mesh_to_place(mesh, obj["feature_id"], crs, obj.get("geometry_type", 9), face_objectids=face_ids, lod=obj["lod"])

        data_file = combined_fgjson(geometry, place, properties, crs)
        # the object knows which feature it is; the panel may show another one
        data_file["id"] = obj["feature_id"]
        data_file["feature"]["objectid"] = obj["feature_id"]
        # None keeps the stored envelope (panel value may belong to another feature) until it's recomputed on the server
        data_file["feature"]["envelope"] = None

        try:
            api_client.update_item(properties.server_url, properties.collection_id, obj["feature_id"], data_file)
        except RuntimeError as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        self.report({"INFO"}, "Feature updated successfully.")
        return {"FINISHED"}
    
### ASSIGNING PROPERTIES ###
class CityDB_OT_add_propety(bpy.types.Operator):
    bl_idname = "citydb.add_property"
    bl_label = "Add Property"

    def execute(self,context):
        context.scene.citydb.properties.add()
        return {"FINISHED"}
    
class CityDB_OT_remove_propety(bpy.types.Operator):
    bl_idname = "citydb.remove_property"
    bl_label = "Remove Property"

    def execute(self, context):
        context.scene.citydb.properties.remove(context.scene.citydb.properties_index)
        return {"FINISHED"}

# Deleting a Feature (DELETE)

class CITYDB_OT_delete_feature(bpy.types.Operator):
    bl_idname = "citydb.delete_feature"
    bl_label = "Delete Feature"

    def execute(self, context):

        props = context.scene.citydb      # server + collection come from the panel
        obj = context.active_object       # the feature to delete comes from the selected object

        if obj is None or obj.get("feature_id") is None:
            self.report({"ERROR"}, "Select a fetched feature object (needs feature_id).")
            return {"CANCELLED"}

        try:
            api_client.delete_item(props.server_url, props.collection_id, obj["feature_id"], {})
        except RuntimeError as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        self.report({"INFO"}, f"Feature {obj['feature_id']} deleted successfully.")
        return {"FINISHED"}


###combine geometry and user assigned properties
### first store the properties in a dict


def convert_properties(props):
    return {p.key: p.value for p in props.properties}
     

CONFORMS_TO = [
    "http://www.opengis.net/spec/json-fg-1/1.0/conf/core",
    "http://www.opengis.net/spec/json-fg-1/1.0/conf/types-schemas",
    "http://www.opengis.net/spec/json-fg-1/1.0/conf/polyhedra",
]

from ..object_classes import OBJECT_CLASSES

OBJECTCLASS_TO_NAME = {oc_id: name for oc_id, name, _ in OBJECT_CLASSES}


def combined_fgjson (geometry: dict, place: dict, properties: property, crs: str):

    return {
        "id": properties.feature_id,
        "conformsTo": CONFORMS_TO,
        "coordRefSys": crs,
        "geometry":geometry,
        "feature":{
            "objectid": properties.feature_id,
            "envelope": list(properties.envelope),
            "objectclass_id": properties.objectclass_id,
        },
        # empty UI fields mean "not set", not an empty string
        "metadata":{
            "last_modification_date": properties.last_modification_date or None,
            "updating_person": properties.updating_person or None,
            "reason_for_update": properties.reason_for_update or None,
            "creation_date": properties.creation_date or None,
            "termination_date": properties.termination_date or None,
        },
        "place": place,
        "topological": [],
        "properties": convert_properties(properties),
        "featureType": OBJECTCLASS_TO_NAME.get(int(properties.objectclass_id)),
    }


def register():
    bpy.utils.register_class(CITYDB_OT_update_feature)
    bpy.utils.register_class(CITYDB_OT_replace_feature)
    bpy.utils.register_class(CITYDB_OT_add_feature)
    bpy.utils.register_class(CITYDB_OT_delete_feature)
    bpy.utils.register_class(CityDB_OT_add_propety)
    bpy.utils.register_class(CityDB_OT_remove_propety)

def unregister():
    bpy.utils.unregister_class(CityDB_OT_remove_propety)
    bpy.utils.unregister_class(CityDB_OT_add_propety)
    bpy.utils.unregister_class(CITYDB_OT_delete_feature)
    bpy.utils.unregister_class(CITYDB_OT_add_feature)
    bpy.utils.unregister_class(CITYDB_OT_replace_feature)
    bpy.utils.unregister_class(CITYDB_OT_update_feature)

