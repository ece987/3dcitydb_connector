import bpy


class CITYDB_OT_push_changes(bpy.types.Operator):
    bl_idname = "citydb.push_changes"
    bl_label = "Push Changes"

    def execute(self, context):
        self.report({"INFO"}, "Push not yet implemented on the backend")
        return {"FINISHED"}


class CITYDB_OT_add_feature(bpy.types.Operator):
    bl_idname = "citydb.add_feature"
    bl_label = "Add New Feature"

    def execute(self, context):
        self.report({"INFO"}, "Add feature not yet implemented on the backend")
        return {"FINISHED"}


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
