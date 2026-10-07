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

        api_client.replace_item(properties.server_url, properties.collection_id, properties.feature_id, data_file)
        self.report({"INFO"}, "Feature replaced successfully.")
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

# Deleting a Feature (DELETE)

class CITYDB_OT_delete_feature(bpy.types.Operator):
    bl_idname = "citydb.delete_feature"
    bl_label = "Delete Feature"

    def execute(self, context):

        props = bpy.context.active_object # get what's on the scene

        api_client.delete_item(props.server_url, props.collection_id, props.feature_id, props)
        self.report({"INFO"}, "Feature deleted successfully.")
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



### I WILL LOOK AT HERE LATER   
"""
# Updating a Feature (UPDATE)
class CITYDB_OT_push_changes(bpy.types.Operator):
    bl_idname = "citydb.push_changes"
    bl_label = "Push Changes"

    def execute(self, context):
        self.report({"INFO"}, "Push not yet implemented on the backend")
        return {"FINISHED"}

def register():
    bpy.utils.register_class(CITYDB_OT_push_changes)
    bpy.utils.register_class(CITYDB_OT_add_feature)
    bpy.utils.register_class(CITYDB_OT_delete_feature)

def unregister():
    bpy.utils.unregister_class(CITYDB_OT_delete_feature)
    bpy.utils.unregister_class(CITYDB_OT_add_feature)
    bpy.utils.unregister_class(CITYDB_OT_push_changes)

"""
