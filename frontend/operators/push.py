### POST the changes on the called feature.
### This file is reponsible for CREATE(PATCH), REPLACE(PATCH), UPDATE(PUT), DELETE(DELETE)

import bpy
from ..processors.converters import mesh_to_fgjson


class CITYDB_OT_push_changes(bpy.types.Operator):
    bl_idname = "citydb.push_changes"
    bl_label = "Push Changes"

    def execute(self, context):
        self.report({"INFO"}, "Push not yet implemented on the backend")
        return {"FINISHED"}

# Adding a Feature (CREATE)
class CITYDB_OT_add_feature(bpy.types.Operator):
    bl_idname = "citydb.add_feature"
    bl_label = "Add New Feature"

    def execute(self, context):

        obj = bpy.context.active_object 
        mesh = obj.data
        fgjson = mesh_to_fgjson(mesh)
        api_client.post(server_url, fgjson)

        return {"FINISHED"}

class CITYDB_OT_delete_feature(bpy.types.Operator):
    bl_idname = "citydb.delete_feature"
    bl_label = "Delete Feature"

    def execute(self, context):
        self.report({"INFO"}, "Delete not yet implemented")
        return {"FINISHED"}


def register():
    bpy.utils.register_class(CITYDB_OT_push_changes)
    bpy.utils.register_class(CITYDB_OT_add_feature)
    bpy.utils.register_class(CITYDB_OT_delete_feature)

def unregister():
    bpy.utils.unregister_class(CITYDB_OT_delete_feature)
    bpy.utils.unregister_class(CITYDB_OT_add_feature)
    bpy.utils.unregister_class(CITYDB_OT_push_changes)
