### POST the changes on the called feature.
### This file is reponsible for CREATE(PATCH), REPLACE(PATCH), UPDATE(PUT), DELETE(DELETE)

import bpy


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
        self.report({"INFO"}, "Add feature not yet implemented on the backend")
        return {"FINISHED"}


# Replace a Feature (REPLACE)
class CITYDB_OT_replace_feature(bpy.types.Operator):
    bl_idname = "citydb.replace_feature"
    bl_label = "Replace Feature"

    def execute(self,context):
        #I will implement 


# Update a Feature (UPDATE)
class CITYDB_OT_update_feature(bpy.types.Operator):
    bl_idname = "citydb.update_feature"
    bl_label = "Update Feature"

    def execute(self, context):
        self.report({"INFO"}, "Delete feature not yet implemented on the backend")
        return {"FINISHED"}

# Delete a Feature (UPDATE)
class CITYDB_OT_delete_feature(bpy.types.Operator):
    bl_idname = "citydb.delete_feature"
    bl_label = "Delete Feature"

    def execute(self, context):
        self.report({"INFO"}, "Delete feature not yet implemented on the backend")
        return {"FINISHED"}

def register():
    bpy.utils.register_class(CITYDB_OT_push_changes)
    bpy.utils.register_class(CITYDB_OT_add_feature)
    bpy.utils.register_class(CITYDB_OT_delete_feature)


def unregister():
    bpy.utils.unregister_class(CITYDB_OT_delete_feature)
    bpy.utils.unregister_class(CITYDB_OT_add_feature)
    bpy.utils.unregister_class(CITYDB_OT_push_changes)
