import bpy
from ..utils import api_client
from ..processors.converters import fgjson_to_mesh
from ..processors.appearance import apply_textures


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


# Scene reference: one real-world point (CRS coordinates) that Blender's (0,0,0) stands for.
# Shared by every object so buildings sit next to each other; kept across fetches,
# reset when there is none yet, the database CRS changes, or no fetched object is left in the scene.
# Stored as an ID property because those are 64-bit; obj.location is only 32-bit.
def _scene_reference(scene, candidate, crs):
    has_objects = any("feature_id" in o for o in scene.objects)
    if not has_objects or "citydb_ref" not in scene or scene.get("citydb_ref_crs") != crs:
        scene["citydb_ref"] = [float(c) for c in candidate]
        scene["citydb_ref_crs"] = crs
    return list(scene["citydb_ref"])


class CITYDB_OT_fetch_geometry(bpy.types.Operator):
    bl_idname = "citydb.fetch_geometry"
    bl_label = "Fetch Feature"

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

            props.crs = feature.get("coordRefSys") or ""
            meta = feature.get("feature", {})
            props.objectclass_id = str(meta.get("objectclass_id", ""))
            props.envelope = meta.get("envelope") or (0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
            # dates and person live in the "metadata" block, not in "feature"
            md = feature.get("metadata") or {}
            props.last_modification_date = md.get("last_modification_date") or ""
            props.updating_person = md.get("updating_person") or ""
            props.reason_for_update = md.get("reason_for_update") or ""
            props.creation_date = md.get("creation_date") or ""
            props.termination_date = md.get("termination_date") or ""

            props.properties.clear()
            for name, value in feature.get("properties", {}).items():
                entry = props.properties.add()
                entry.key = name
                entry.value = str(value)
            
            props.topological.clear()
            for rel in feature.get("topological", []):
                entry = props.topological.add()
                entry.objectid = rel.get("objectid", "")
                entry.type = rel.get("type", "")
                entry.link = rel.get("link") or ""

            fid = feature.get("id", "building")

            # feature reference: envelope min corner, shared by all LODs of this feature.
            # No envelope -> None, and the first LOD's first vertex is used instead.
            envelope = meta.get("envelope")
            feature_ref = [float(c) for c in envelope[:3]] if envelope else None

            # place carries every LOD of the feature, each root geometry tagged with "lod".
            # One Blender object per LOD, so they don't overlap in a single mesh.
            if geometry.get("geometries"):
                by_lod = {}
                for geom in geometry.get("geometries", []):
                    by_lod.setdefault(geom.get("lod"), []).append(geom)
                parts = {lod: {"type": "Polyhedron", "geometries": geoms} for lod, geoms in by_lod.items()}
            else:
                parts = {None: geometry}

            lod_objects = {}

            for lod, part in parts.items():
                mesh_data = fgjson_to_mesh(part, origin=feature_ref)
                feature_ref = mesh_data["origin"]  # fallback case: later LODs reuse the first one's
                scene_ref = _scene_reference(context.scene, feature_ref, props.crs)
                name = fid if lod is None else f"{fid}_lod{lod}"
                vertices = [tuple(v) for v in mesh_data["vertices"]]
                faces = [tuple(f) for f in mesh_data["faces"]]

                mesh = bpy.data.meshes.new(name)
                mesh.from_pydata(vertices, [], faces)
                face_appearance = mesh_data["face_appearance"]
                attr = mesh.attributes.new(name="polygon_objectid", type="STRING", domain="FACE")
                for face in mesh.polygons:
                    attr.data[face.index].value = (mesh_data["face_objectids"][face.index] or "").encode()

                uv_layer = mesh.uv_layers.new(name="UVMap")

                for poly in mesh.polygons:
                    appearance = face_appearance[poly.index]
                    if not appearance or not appearance["uvs"]:
                        continue
                    uvs = appearance["uvs"]
                    for k in range(poly.loop_total):
                        loop_index = poly.loop_start + k
                        uv_layer.data[loop_index].uv = uvs[k]

                failed = apply_textures(mesh, face_appearance, props.server_url)
                if failed:
                    self.report({"WARNING"}, f"{name}: could not download textures {failed}")

                mesh.update()

                obj = bpy.data.objects.new(name, mesh)
                # small offset from the scene reference; the real position is scene_ref + location
                obj.location = [mesh_data["origin"][i] - scene_ref[i] for i in range(3)]
                obj["feature_id"] = fid
                obj["origin"] = mesh_data["origin"]
                obj["crs"] = props.crs
                if lod is not None:
                    obj["lod"] = lod
                # root type code (9 Solid, 8 MultiSurface, ...) so push writes the same type back
                if part.get("geometries"):
                    obj["geometry_type"] = part["geometries"][0].get("geometry_type")
                context.collection.objects.link(obj)
                lod_objects[lod] = obj

            # show only the most detailed LOD; the others stay in the Outliner (eye icon)
            shown = max(lod_objects, key=lambda l: -1 if l is None else l)
            for lod, obj in lod_objects.items():
                if lod != shown:
                    obj.hide_set(True)

        label = feature_id if feature_id else f"{len(features)} buildings"
        self.report({"INFO"}, f"Imported {label}")
        return {"FINISHED"}


# Show one LOD of the feature in the Feature field, hide its other LODs (same as the Outliner eye icon)
class CITYDB_OT_show_lod(bpy.types.Operator):
    bl_idname = "citydb.show_lod"
    bl_label = "Show LOD"

    lod: bpy.props.IntProperty()

    def execute(self, context):
        fid = context.scene.citydb.feature_id.strip()
        for o in context.scene.objects:
            if o.get("feature_id") == fid and "lod" in o:
                o.hide_set(o["lod"] != self.lod)
                o.select_set(o["lod"] == self.lod)
                if o["lod"] == self.lod:
                    context.view_layer.objects.active = o  # UPDATE reads the LOD from the active object
        return {"FINISHED"}


def register():
    bpy.utils.register_class(CITYDB_OT_connect)
    bpy.utils.register_class(CITYDB_OT_fetch_geometry)
    bpy.utils.register_class(CITYDB_OT_show_lod)


def unregister():
    bpy.utils.unregister_class(CITYDB_OT_show_lod)
    bpy.utils.unregister_class(CITYDB_OT_fetch_geometry)
    bpy.utils.unregister_class(CITYDB_OT_connect)
