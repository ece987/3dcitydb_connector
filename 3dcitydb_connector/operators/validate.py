### Local sanity checks the user can run before pushing to the server.
### These don't call the backend - they just report on what's currently
### set on the active object / scene.citydb properties.

from collections import Counter
import bpy

# stored type code -> what an Update has to respect (shown after a fetch)
TYPE_RULE = {7: "TIN (triangles only)", 8: "MultiSurface (may be open)", 9: "Solid (must stay closed)"}

# edges where a closed shape has a gap: used by an odd number of faces
def open_edges(mesh):
    uses = Counter(loop.edge_index for loop in mesh.loops)
    return [edge for edge, n in uses.items() if n % 2]

# show these edges to the user: Edit Mode, edge selection
def _select_edges(context, obj, edges):
    if obj.mode == "EDIT":
        bpy.ops.object.mode_set(mode="OBJECT")
    mesh = obj.data
    for items in (mesh.vertices, mesh.edges, mesh.polygons):
        items.foreach_set("select", [False] * len(items))
    for i in edges:
        mesh.edges[i].select = True
        for v in mesh.edges[i].vertices:
            mesh.vertices[v].select = True
    context.tool_settings.mesh_select_mode = (False, True, False)
    bpy.ops.object.mode_set(mode="EDIT")


class CITYDB_OT_confirm_geometry(bpy.types.Operator):
    bl_idname = "citydb.confirm_geometry"
    bl_label = "Confirm Geometry"

    def execute(self, context):
        obj = context.active_object
        context.scene["citydb_geometry_ok"] = False  # push.py warns before pushing while this is False
        if obj is None or obj.type != "MESH":
            self.report({"ERROR"}, "No active mesh object selected")
            return {"CANCELLED"}

        obj.update_from_editmode()  # in Edit Mode obj.data is the state before the edits
        mesh = obj.data
        if len(mesh.vertices) == 0 or len(mesh.polygons) == 0:
            self.report({"ERROR"}, f"'{obj.name}' has no geometry ({len(mesh.vertices)} vertices, {len(mesh.polygons)} faces)")
            return {"CANCELLED"}

        # Edges open since the fetch are no mistake of the user: Blender doesn't show holes, so a building with
        # holes always looks open here. The server makes the final check, with the holes.
        before, now = obj.get("open_edges", 0), open_edges(mesh)
        if obj.get("geometry_type") == 9 and len(now) > before:
            _select_edges(context, obj, now)
            self.report({"ERROR"}, f"Stored as a Solid, but {len(now) - before} edges are open: "
                                   "close the gaps, or use Replace to store it as a MultiSurface.")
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