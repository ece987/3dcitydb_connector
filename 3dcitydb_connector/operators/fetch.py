import bpy
from ..utils import api_client
from ..processors.converters import fgjson_to_mesh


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
        feature_id = props.feature_id.strip()

        try:
            if feature_id:
                raw = api_client.fetch_item(props.server_url, props.collection_id, feature_id)
                features = [raw] if raw else []
            else:
                data = api_client.fetch_items(props.server_url, props.collection_id)
                features = data.get("features", [])
        except Exception as e:
            self.report({"ERROR"}, f"Fetch failed: {e}")
            return {"CANCELLED"}

        if not features:
            self.report({"WARNING"}, "No features returned")
            return {"FINISHED"}

        for feature in features:
            geometry = feature.get("place") or feature.get("geometry")
            if not geometry:
                continue

            meta = feature.get("feature", {})
            props.objectclass_id = str(meta.get("objectclass_id", ""))
            props.envelope = meta.get("envelope") or (0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
            props.last_modification_date = meta.get("last_modification_date") or ""
            props.updating_person = meta.get("updating_person") or ""
            props.reason_for_update = meta.get("reason_for_update") or ""
            props.creation_date = meta.get("creation_date") or ""
            props.termination_date = meta.get("termination_date") or ""

            props.properties.clear()
            for item in feature.get("properties", []):
                entry = props.properties.add()
                entry.key = item["name"]
                entry.value = str(item["value"])

            mesh_data = fgjson_to_mesh(geometry)
            fid = feature.get("id", "building")
            vertices = [tuple(v) for v in mesh_data["vertices"]]
            faces = [tuple(f) for f in mesh_data["faces"]]

            mesh = bpy.data.meshes.new(fid)
            mesh.from_pydata(vertices, [], faces)
            mesh.update()

            obj = bpy.data.objects.new(fid, mesh)
            obj.location = (0, 0, 0)
            context.collection.objects.link(obj)

        label = feature_id if feature_id else f"{len(features)} buildings"
        self.report({"INFO"}, f"Imported {label}")
        return {"FINISHED"}


def register():
    bpy.utils.register_class(CITYDB_OT_connect)
    bpy.utils.register_class(CITYDB_OT_fetch_geometry)


def unregister():
    bpy.utils.unregister_class(CITYDB_OT_fetch_geometry)
    bpy.utils.unregister_class(CITYDB_OT_connect)
