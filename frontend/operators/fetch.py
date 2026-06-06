import bpy
from ..utils import api_client


class CITYDB_OT_connect(bpy.types.Operator):
    bl_idname = "citydb.connect" #blender is linking 
    bl_label = "Connect"

    def execute(self, context):
        props = context.scene.citydb
        try:
            api_client.check_connection(props.server_url)
            props.session_active = True
            self.report({"INFO"}, "Connected to server")
        except Exception as e:
            props.session_active = False
            self.report({"ERROR"}, f"Cannot connect: {e}")
        return {"FINISHED"}


class CITYDB_OT_fetch_geometry(bpy.types.Operator):
    bl_idname = "citydb.fetch_geometry"
    bl_label = "Fetch Geometry"

    def execute(self, context):
        props = context.scene.citydb
        try:
            data = api_client.fetch_items(props.server_url, props.collection_id)
        except Exception as e:
            self.report({"ERROR"}, f"Fetch failed: {e}")
            return {"CANCELLED"}

        features = data.get("features", [])
        if not features:
            self.report({"WARNING"}, "No features returned")
            return {"FINISHED"}

        for feature in features:
            mesh_data = feature.get("properties", {}).get("mesh")
            if not mesh_data:
                continue

            fid = feature.get("id", "building")
            vertices = [tuple(v) for v in mesh_data["vertices"]]
            faces = [tuple(f) for f in mesh_data["faces"]]

            mesh = bpy.data.meshes.new(fid)
            mesh.from_pydata(vertices, [], faces)
            mesh.update()

            obj = bpy.data.objects.new(fid, mesh)
            context.collection.objects.link(obj)

        self.report({"INFO"}, f"Imported {len(features)} buildings")
        return {"FINISHED"}


def register():
    bpy.utils.register_class(CITYDB_OT_connect)
    bpy.utils.register_class(CITYDB_OT_fetch_geometry)


def unregister():
    bpy.utils.unregister_class(CITYDB_OT_fetch_geometry)
    bpy.utils.unregister_class(CITYDB_OT_connect)
