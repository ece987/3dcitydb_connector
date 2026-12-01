### Local sanity checks the user can run before pushing to the server.
### These don't call the backend - they just report on what's currently
### set on the active object / scene.citydb properties.

import bpy


class CITYDB_OT_confirm_geometry(bpy.types.Operator):
    bl_idname = "citydb.confirm_geometry"
    bl_label = "Confirm Geometry"

    def execute(self, context):
        obj = context.active_object
        context.scene["citydb_geometry_ok"] = False  # push.py warns before pushing while this is False
        if obj is None or obj.type != "MESH":
            self.report({"ERROR"}, "No active mesh object selected")
            return {"CANCELLED"}

        mesh = obj.data
        if len(mesh.vertices) == 0 or len(mesh.polygons) == 0:
            self.report({"ERROR"}, f"'{obj.name}' has no geometry ({len(mesh.vertices)} vertices, {len(mesh.polygons)} faces)")
            return {"CANCELLED"}

        self.report({"INFO"}, f"Geometry OK: '{obj.name}' has {len(mesh.vertices)} vertices, {len(mesh.polygons)} faces")
        context.scene["citydb_geometry_ok"] = True
        return {"FINISHED"}


class CITYDB_OT_confirm_properties(bpy.types.Operator):
    bl_idname = "citydb.confirm_properties"
    bl_label = "Confirm Properties"

    def execute(self, context):
        props = context.scene.citydb
        context.scene["citydb_properties_ok"] = False  # push.py warns before pushing while this is False
        missing = []
        if not props.server_url.strip():
            missing.append("Server URL")
        if not props.collection_id.strip():
            missing.append("Collection")
        if not props.feature_id.strip():
            missing.append("Feature ID")

        if missing:
            self.report({"ERROR"}, f"Missing: {', '.join(missing)}")
            return {"CANCELLED"}

        self.report({"INFO"}, f"Properties OK: Feature ID '{props.feature_id}', {len(props.properties)} thematic properties set")
        context.scene["citydb_properties_ok"] = True
        return {"FINISHED"}


def register():
    bpy.utils.register_class(CITYDB_OT_confirm_geometry)
    bpy.utils.register_class(CITYDB_OT_confirm_properties)


def unregister():
    bpy.utils.unregister_class(CITYDB_OT_confirm_properties)
    bpy.utils.unregister_class(CITYDB_OT_confirm_geometry)