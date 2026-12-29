### POST the changes on the called feature.
### This file is responsible for CREATE (POST), REPLACE (PUT), UPDATE (PATCH), DELETE (DELETE)

import base64
from datetime import datetime, timezone
from bpy_extras.io_utils import ExportHelper
import bpy
import bmesh
from ..processors.converters import mesh_to_place, crs_from_text
from ..utils import api_client
from mathutils import Vector
from .fetch import remove_feature_objects, log_lines, picked_point
from ..object_classes import OBJECT_CLASSES
from ..properties import CLASS_NAME, face_class_items
from .ifc import IFC_ATTRIBUTES

### Blender -> real coordinates ###
# matrix_world @ v.co = vertex in scene space (includes moving/rotating/scaling the object),
# a small number measured from the scene reference. mesh_to_place adds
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


# Envelope (bounding box) of the feature in the database CRS: [minx, miny, minz, maxx, maxy, maxz] over all its LOD
# objects in the scene (the database's envelope covers every LOD too) plus obj itself (a new mesh isn't tagged yet).
# Blender position + scene reference = real coordinate, like world_mesh. Call it outside Edit Mode.
def feature_envelope(obj, scene):
    fid, ref = obj.get("feature_id"), scene["citydb_ref"]
    objs = [obj] + [o for o in scene.objects if fid and o != obj and o.type == "MESH" and o.get("feature_id") == fid]
    points = [o.matrix_world @ v.co for o in objs for v in o.data.vertices]
    if not points:
        return None
    return [min(p[i] for p in points) + ref[i] for i in range(3)] + [max(p[i] for p in points) + ref[i] for i in range(3)]


# The panel's attributes and editable feature columns belong to the last fetched feature (properties_feature).
# Pushing another object must not copy them onto it: then they're sent as null (the server keeps its own).
def _drop_panel_values(data_file, properties, fid):
    if properties.properties_feature != fid:
        data_file["properties"] = None
        for name in EDITABLE_COLUMNS:
            data_file["feature"][name] = None


# Change log: the Blender edit operators (Extrude, Move, ...) done since the last push, as short text.
# window_manager.operators is Blender's own operator history (what the Info editor lists); the scene remembers
# the last one already logged (by its memory address, as text: ID properties can't hold 64-bit ints).
def _edit_steps(context):
    ops = list(context.window_manager.operators)
    pointers = [str(op.as_pointer()) for op in ops]
    mark = context.scene.get("citydb_log_mark")
    if mark in pointers:
        ops = ops[pointers.index(mark) + 1:]
    context.scene["citydb_log_mark_next"] = pointers[-1] if pointers else ""
    return [_step_text(op) for op in ops if not any(word in op.bl_idname.lower() for word in NOT_EDITS)]


# operators that don't change geometry: selecting, switching modes, moving the view, the addon's own buttons
NOT_EDITS = ("select", "editmode_toggle", "mode_set", "view3d_ot", "screen_ot", "wm_ot", "citydb")


# "Extrude and Move on Normals (0.0, 0.0, 20.477)": the operator's name + its main value, not the full parameter dump
def _step_text(op):
    for sub in [op, *getattr(op, "macros", [])]:
        value = getattr(sub.properties, "value", None)
        if value is not None:
            value = tuple(round(v, 3) for v in value) if hasattr(value, "__len__") else round(value, 3)
            return f"{op.name} {value}"
    return op.name


# After a successful push: the envelope that was sent (= what the server stores) and the new log entry in the panel;
# the logged edit steps are not logged again next time
def _after_push(context, fid, envelope, operation, message, steps):
    properties = context.scene.citydb
    context.scene["citydb_log_mark"] = context.scene.get("citydb_log_mark_next", "")
    for key, _ in CONFIRM_CHECKS:  # the next push needs its own Confirm clicks
        context.scene[key] = False
    if properties.properties_feature != fid:
        return
    if envelope:
        properties.envelope = envelope
    entry = {"time": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "operation": operation,
             "message": message, "person": properties.updating_person, "steps": steps}
    context.scene["citydb_log"] = list(context.scene.get("citydb_log", [])) + log_lines(entry)


# Confirm Geometry / Confirm Properties (validate.py) set these scene flags when their check passes
CONFIRM_CHECKS = (("citydb_geometry_ok", "Confirm Geometry"), ("citydb_properties_ok", "Confirm Properties"))


# The Confirm buttons not clicked since the last push, as text for the warning popup ("" = both clicked)
def _skipped_checks(scene):
    skipped = [name for key, name in CONFIRM_CHECKS if not scene.get(key)]
    return f"You skipped {' and '.join(skipped)}. " if skipped else ""


# Faces that will belong to no boundary surface, as text for the same popup ("" = none). Allowed, a feature doesn't
# need surfaces, but the user should know. New faces made from a stored face (extrude, subdivide) carry its id: they
# join that face's surface, so on Update only faces without an id count.
def _untagged_note(context, update):
    obj, props = context.active_object, context.scene.citydb
    if obj is None or obj.type != "MESH" or len(face_class_items(props, context)) < 2:  # e.g. LandUse has no surfaces
        return ""
    was_editing = obj.mode == "EDIT"
    if was_editing:
        bpy.ops.object.mode_set(mode="OBJECT")  # face attributes can only be read outside Edit Mode
    classes = _face_classes(obj) or [0] * len(obj.data.polygons)
    ids = obj.data.attributes.get("polygon_objectid") if update else None
    n = sum(1 for i, c in enumerate(classes) if not c and not (ids and ids.data[i].value))
    if was_editing:
        bpy.ops.object.mode_set(mode="EDIT")
    if not n:
        return ""
    if update:
        return (f"{n} new face(s) have no surface type: they are saved in the feature's geometry only, "
                "and may not appear when you fetch it again. To avoid this, use Tag Faces first. ")
    return (f"{n} of {len(classes)} faces have no surface type (wall, roof, ...): they are saved as geometry only, "
            "so no Related Features are made for them. To add surfaces, use Tag Faces first. ")


# Button click on Create / Update: inform first when a Confirm button was skipped or faces are untagged,
# otherwise push right away
def _invoke_with_check(operator, context, event, title):
    notes = _skipped_checks(context.scene) + _untagged_note(context, title.startswith("Update"))
    if not notes:
        return operator.execute(context)
    return context.window_manager.invoke_confirm(
        operator, event, title=title, confirm_text=title.split()[0], icon="WARNING", message=f"{notes}Push anyway?")


# New pictures are in the database now (the server answers image name -> tex_image_id): tag the images with
# their id, so the next push sends only the id and the database doesn't store the picture a second time
def _tag_new_images(obj, textures):
    for mat in obj.data.materials:
        for node in (mat.node_tree.nodes if mat and mat.use_nodes else []):
            if node.type == "TEX_IMAGE" and node.image and node.image.name in (textures or {}):
                node.image["tex_image_id"] = textures[node.image.name]


class CITYDB_OT_download_log(bpy.types.Operator, ExportHelper):
    """Save the change log of the feature shown in the panel as a text file"""
    bl_idname = "citydb.download_log"
    bl_label = "Download Log"
    filename_ext = ".log"

    def invoke(self, context, event):
        self.filepath = f"{context.scene.citydb.properties_feature or 'citydb'}.log"
        return ExportHelper.invoke(self, context, event)

    def execute(self, context):
        with open(self.filepath, "w", encoding="utf-8") as f:
            f.write("\n".join(context.scene.get("citydb_log", [])) + "\n")
        self.report({"INFO"}, f"Log saved to {self.filepath}")
        return {"FINISHED"}

### ADDING FEATURE ###
class CITYDB_OT_add_feature(bpy.types.Operator):
    bl_idname = "citydb.add_feature"
    bl_label = "Create Feature"

    def invoke(self, context, event):
        return _invoke_with_check(self, context, event, "Create Feature")

    def execute(self, context):
        obj = context.active_object
        properties = context.scene.citydb
        fid = properties.feature_id.strip()  # a new feature has no id yet: the user types it in the panel

        if obj is None or obj.type != "MESH":
            self.report({"ERROR"}, "Select the mesh object you want to add.")
            return {"CANCELLED"}
        if not fid:
            self.report({"ERROR"}, "Type an id for the new feature in the Feature field.")
            return {"CANCELLED"}
        if obj.mode == "EDIT":
            bpy.ops.object.mode_set(mode="OBJECT")  # Edit Mode changes reach obj.data only outside Edit Mode

        lod = int(properties.create_lod)              # chosen next to the Create Feature button
        geometry_type = 9 if _is_closed(obj) else 8   # closed -> Solid, otherwise MultiSurface
        # CityGML 3.0 has no lod0Solid and no lod1MultiSurface, so 3DCityDB couldn't name that geometry
        if lod == 0 and geometry_type == 9:
            self.report({"ERROR"}, "LOD 0 is surfaces only (footprint / roof edge): use an open mesh, or pick LOD 1-3.")
            return {"CANCELLED"}
        if lod == 1 and geometry_type == 8:
            self.report({"ERROR"}, "LOD 1 must be a closed solid: close the mesh, or pick LOD 0, 2 or 3.")
            return {"CANCELLED"}

        point = picked_point(properties.bbox)  # a spot clicked on the map (globe next to Create Feature)
        if point:
            if not _move_to_point(context, obj, fid, point):
                self.report({"ERROR"}, "No buildings near this spot: pick a spot closer to existing buildings.")
                return {"CANCELLED"}
            properties.bbox = ""  # used up: the next Create keeps the mesh where it is

        mesh = world_mesh(obj, context.scene)
        if mesh is None:  # no spot picked and nothing fetched: Blender doesn't know where on Earth the mesh is
            self.report({"ERROR"}, "Where should it go? Click the spot on the map (globe next to Create Feature), "
                                   "paste it into BBox, then click Create Feature.")
            return {"CANCELLED"}
        crs = obj.get("crs") or properties.crs  # the server rejects any CRS but the database's
        if not crs:
            self.report({"ERROR"}, "Unknown database CRS: fetch a feature from this database first.")
            return {"CANCELLED"}

        place = mesh_to_place(mesh, fid, geometry_type, lod=lod, face_textures=_face_textures(obj),
                              face_classes=_face_classes(obj),  # tagged faces -> child surfaces
                              face_attributes=_face_attributes(obj), lineage=obj.get("ifc_source"))
        data_file = combined_fgjson(place, properties, crs)
        data_file["id"] = data_file["feature"]["objectid"] = fid
        data_file["feature"]["envelope"] = envelope = feature_envelope(obj, context.scene)
        # Create sends exactly what the panel shows (attributes + feature columns)
        data_file["metadata"] = {"log": [{"steps": (steps := _edit_steps(context))}]}

        try:
            response = api_client.create_item(properties.server_url, properties.collection_id, fid, data_file)
        except RuntimeError as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        _tag_new_images(obj, response.get("textures"))

        # the object now IS this feature in the database: tag it, so UPDATE / REPLACE / DELETE work right away
        obj["feature_id"], obj["lod"], obj["crs"], obj["geometry_type"] = fid, lod, crs, geometry_type
        obj.name = f"{fid}_lod{lod}"
        _save_face_ids(obj, place)
        # the panel now shows this feature's own (just saved) attributes: edit rows there + Update
        context.scene["citydb_log"] = []
        properties.properties_feature = fid
        kind = "Solid" if geometry_type == 9 else "MultiSurface (mesh is not closed)"
        _after_push(context, fid, envelope, "CREATE", "Feature created successfully.", steps)
        self.report({"INFO"}, f"Feature {fid} created: LOD {lod} {kind}.")
        return {"FINISHED"}


# Create Feature on a map spot: load the buildings around it (area fetch, Feature field empty for a moment), turn the
# spot's lon/lat into database coordinates with the fit the fetch made, and move the mesh so its bottom centre stands
# there, on the ground of the nearest building. False when no building is near the spot.
def _move_to_point(context, obj, fid, point):
    scene, properties = context.scene, context.scene.citydb
    for key in ("citydb_lonlat", "citydb_ground"):
        scene.pop(key, None)  # left over from an earlier fetch
    # the fetch fills the panel with a neighbour's values: put back what the panel showed before
    rows = [(p.key, p.value) for p in properties.properties]
    columns = {name: getattr(properties, name) for name in EDITABLE_COLUMNS}
    properties.feature_id = ""
    bpy.ops.citydb.fetch_geometry()
    properties.feature_id = fid
    properties.properties.clear()
    for key, value in rows:
        entry = properties.properties.add()
        entry.key, entry.value = key, value
    for name, value in columns.items():
        setattr(properties, name, value)
    properties.properties_feature = ""
    for o in context.selected_objects:  # the fetch selected a building: give the selection back to the mesh
        o.select_set(False)
    obj.select_set(True)
    context.view_layer.objects.active = obj

    fit, ground, ref = scene.get("citydb_lonlat"), scene.get("citydb_ground"), scene.get("citydb_ref")
    if not fit or not ground or ref is None:
        return False
    lon, lat = point
    x, y = fit[0] * lon + fit[1], fit[2] * lat + fit[3]
    nearest = min(range(0, len(ground), 3), key=lambda i: (ground[i] - x) ** 2 + (ground[i + 1] - y) ** 2)
    target = Vector((x, y, ground[nearest + 2])) - Vector(ref)  # in Blender: real position - scene reference

    points = [obj.matrix_world @ v.co for v in obj.data.vertices]
    bottom = Vector(((min(p.x for p in points) + max(p.x for p in points)) / 2,
                     (min(p.y for p in points) + max(p.y for p in points)) / 2,
                     min(p.z for p in points)))
    obj.location += target - bottom
    context.view_layer.update()  # matrix_world follows the new location before world_mesh reads it
    return True


# A mesh is a closed solid when every edge is shared by exactly two faces (bmesh: edge.is_manifold).
def _is_closed(obj):
    if obj.get("from_ifc"):  # Tag from IFC: every wall, window, ... is closed, but together they aren't one Solid
        return False
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    closed = len(bm.edges) > 0 and all(edge.is_manifold for edge in bm.edges)
    bm.free()
    return closed
    
### TAGGING FACES ###
# The selected faces get the surface class chosen in the panel (0 = untagged), stored as an integer face attribute.
# Create turns every connected patch of same-class faces into a child feature (WallSurface, RoofSurface, ...).
class CITYDB_OT_tag_faces(bpy.types.Operator):
    """Give the selected faces the surface class chosen next to this button (Edit Mode, face selection)"""
    bl_idname = "citydb.tag_faces"
    bl_label = "Tag Faces"

    def execute(self, context):
        obj = context.active_object
        if obj is None or obj.type != "MESH" or obj.mode != "EDIT":
            self.report({"ERROR"}, "Select the faces to tag in Edit Mode first.")
            return {"CANCELLED"}
        bm = bmesh.from_edit_mesh(obj.data)  # bmesh: Edit Mode's mesh, where the selection lives
        layer = bm.faces.layers.int.get("citydb_class") or bm.faces.layers.int.new("citydb_class")
        faces = [f for f in bm.faces if f.select]
        for face in faces:
            face[layer] = int(context.scene.citydb.face_class)
        bmesh.update_edit_mesh(obj.data)
        name = CLASS_NAME.get(int(context.scene.citydb.face_class), "(none)")
        self.report({"INFO"}, f"{len(faces)} faces tagged: {name}")
        return {"FINISHED"}


# Per face its tagged surface class (0 = none), or None when no face was ever tagged. Call it outside Edit Mode.
def _face_classes(obj):
    attr = obj.data.attributes.get("citydb_class")
    return [d.value for d in attr.data] if attr else None


# Per face the IFC element it comes from, e.g. {"ifcGlobalId": ..., "ifcClass": "IfcWall", "ifcName": ...}; None = not from IFC
def _face_attributes(obj):
    layers = [(key, obj.data.attributes[key].data) for key in IFC_ATTRIBUTES if key in obj.data.attributes]
    return [{key: data[i].value.decode() for key, data in layers} for i in range(len(obj.data.polygons))] if layers else None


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


# Replacing a Feature (REPLACE)

# Which feature/LOD a REPLACE overwrites: a fetched object knows its own; any other mesh (imported from Rhino,
# modelled from scratch, ...) uses the Feature ID typed in the panel and the "New LOD" chosen next to Create.
def _replace_target(obj, properties):
    if obj.get("feature_id"):
        return obj["feature_id"], obj.get("lod", 2)
    return properties.feature_id.strip() or None, int(properties.create_lod)


class CITYDB_OT_replace_feature(bpy.types.Operator):
    bl_idname = "citydb.replace_feature"
    bl_label = "Replace Feature"

    # button click -> "are you sure?" popup first; execute only runs after confirming
    def invoke(self, context, event):
        obj = context.active_object
        fid, lod = _replace_target(obj, context.scene.citydb) if obj else ("?", 2)
        return context.window_manager.invoke_confirm(
            self, event, title="Replace Feature", confirm_text="Replace", icon="WARNING",
            message=f"{_skipped_checks(context.scene)}Replace the LOD {lod} geometry of '{fid or '?'}' with this mesh? Its old "
                    "polygons and their textures are overwritten; other LODs and addresses stay. Surfaces (walls, "
                    "roofs, ...) stay too, unless faces are tagged: then this LOD's surfaces are made from the tags.")

    def execute(self, context):
        obj = context.active_object
        properties = context.scene.citydb

        # target: the feature this object was fetched from; any other mesh (e.g. an imported OBJ) -> the panel's ID
        feature_id, lod = _replace_target(obj, properties) if obj else (None, None)
        if not feature_id:
            self.report({"ERROR"}, "Select a mesh and type the feature ID to replace in the panel (or select a fetched object).")
            return {"CANCELLED"}
        if obj.mode == "EDIT":
            bpy.ops.object.mode_set(mode="OBJECT")  # Edit Mode changes reach obj.data only outside Edit Mode

        mesh = world_mesh(obj, context.scene)
        if mesh is None:
            self.report({"ERROR"}, "No reference point in this scene: fetch a feature from this database first.")
            return {"CANCELLED"}
        crs = obj.get("crs") or properties.crs  # the server rejects any CRS but the database's
        if not crs:
            self.report({"ERROR"}, "Unknown database CRS: fetch a feature from this database first.")
            return {"CANCELLED"}

        geometry_type = 9 if _is_closed(obj) else 8   # the new shape decides: closed -> Solid, else MultiSurface
        place = mesh_to_place(mesh, feature_id, geometry_type, lod=lod, face_textures=_face_textures(obj),
                              face_classes=_face_classes(obj),  # tagged faces -> this LOD's surfaces are made again
                              face_attributes=_face_attributes(obj), lineage=obj.get("ifc_source"))
        data_file = combined_fgjson(place, properties, crs)
        data_file["id"] = data_file["feature"]["objectid"] = feature_id
        data_file["feature"]["envelope"] = envelope = feature_envelope(obj, context.scene)
        _drop_panel_values(data_file, properties, feature_id)
        data_file["metadata"] = {"log": [{"steps": (steps := _edit_steps(context))}]}

        try:
            response = api_client.replace_item(properties.server_url, properties.collection_id, feature_id, data_file)
        except RuntimeError as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        _tag_new_images(obj, response.get("textures"))
        _after_push(context, feature_id, envelope, "REPLACE", "Feature replaced successfully.", steps)
        # the object is now linked to the feature (also an imported mesh), so a following UPDATE works on it
        obj["feature_id"], obj["crs"], obj["lod"], obj["geometry_type"] = feature_id, crs, lod, geometry_type
        _save_face_ids(obj, place)  # the new polygon ids, so a following UPDATE keeps them
        kind = "Solid" if geometry_type == 9 else "MultiSurface"
        self.report({"INFO"}, f"Feature {feature_id} replaced: LOD {lod} is now this {kind}.")
        return {"FINISHED"}


# Updating a Feature with its nested geometries (UPDATE)

class CITYDB_OT_update_feature(bpy.types.Operator):
    bl_idname = "citydb.update_feature"
    bl_label = "Update Feature"

    def invoke(self, context, event):
        return _invoke_with_check(self, context, event, "Update Feature")

    def execute(self, context):

        obj = bpy.context.active_object

        # UPDATE edits a fetched geometry: its faces must still carry their polygon ids (added faces have none)
        if obj is None or obj.type != "MESH" or "polygon_objectid" not in obj.data.attributes:
            self.report({"ERROR"}, "Select the fetched feature (or a mesh joined with it). For a brand-new mesh use Replace.")
            return {"CANCELLED"}
        # joined (Cmd+J) into a non-fetched object: the polygon ids survive, feature_id/lod don't -> take the panel's
        if obj.get("feature_id") is None or obj.get("lod") is None:
            fid, lod = _replace_target(obj, context.scene.citydb)
            if not fid:
                self.report({"ERROR"}, "Type the feature ID to update in the panel.")
                return {"CANCELLED"}
            obj["feature_id"], obj["lod"] = fid, lod

        # in Edit Mode attributes still point to the edit-mesh (BMesh); leaving it writes everything into obj.data
        was_editing = obj.mode == "EDIT"
        if was_editing:
            bpy.ops.object.mode_set(mode="OBJECT")

        attr = obj.data.attributes.get("polygon_objectid")          # bpy: mesh attribute, or None
        face_ids = [d.value.decode() for d in attr.data] if attr else None
        face_textures = _face_textures(obj)
        face_classes = _face_classes(obj)  # tagged new faces -> the server makes surfaces for them

        mesh = world_mesh(obj, context.scene)
        envelope = feature_envelope(obj, context.scene) if mesh else None  # before Edit Mode: it reads obj.data

        if was_editing:
            bpy.ops.object.mode_set(mode="EDIT")

        if mesh is None:
            self.report({"ERROR"}, "No reference point in this scene: fetch a feature from this database first.")
            return {"CANCELLED"}
        if face_ids is not None and len(face_ids) != len(mesh["faces"]):
            self.report({"ERROR"}, f"Face ids ({len(face_ids)}) don't match faces ({len(mesh['faces'])}).")
            return {"CANCELLED"}
        # whether the mesh still fits the stored type (a Solid must stay closed) is checked by the server: it knows the holes
        properties = bpy.context.scene.citydb

        # coordinates must go back in the CRS they came from; the server rejects any other
        crs = obj.get("crs") or properties.crs
        if not crs:
            self.report({"ERROR"}, "Unknown database CRS: fetch a feature from this database first.")
            return {"CANCELLED"}

        place = mesh_to_place(mesh, obj["feature_id"], obj.get("geometry_type", 9), face_objectids=face_ids,
                              lod=obj["lod"], face_textures=face_textures, face_classes=face_classes)

        data_file = combined_fgjson(place, properties, crs)
        # the object knows which feature it is; the panel may show another one
        data_file["id"] = obj["feature_id"]
        data_file["feature"]["objectid"] = obj["feature_id"]
        # the envelope of THIS object's feature, computed from the mesh (not the panel value, which may be another's)
        data_file["feature"]["envelope"] = envelope
        _drop_panel_values(data_file, properties, obj["feature_id"])
        data_file["metadata"] = {"log": [{"steps": (steps := _edit_steps(context))}]}

        try:
            response = api_client.update_item(properties.server_url, properties.collection_id, obj["feature_id"], data_file)
        except RuntimeError as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        _tag_new_images(obj, response.get("textures"))
        _after_push(context, obj["feature_id"], envelope, "UPDATE", "Feature updated successfully.", steps)
        _save_face_ids(obj, place)
        self.report({"INFO"}, "Feature updated successfully.")
        return {"FINISHED"}


# Per face: its texture (from the material's Image Texture node) and the UVs of its corners, or None.
#  - an image fetched from the database carries its tex_image_id -> only the id is sent
#  - any other picture is new -> name, type and the image bytes (base64) are sent, once per image (CREATE stores it)
MIME = {"JPEG": "image/jpeg", "PNG": "image/png"}

def _face_textures(obj):
    mesh = obj.data
    uv_layer = mesh.uv_layers.active
    if uv_layer is None:
        return None
    result, sent = [], set()
    for poly in mesh.polygons:
        mat = mesh.materials[poly.material_index] if poly.material_index < len(mesh.materials) else None
        image = next((n.image for n in mat.node_tree.nodes if n.type == "TEX_IMAGE" and n.image), None) \
            if mat and mat.use_nodes else None
        if image is None or (image.get("tex_image_id") is None and image.file_format not in MIME):
            result.append(None)
            continue
        entry = {"uvs": [list(uv_layer.data[i].uv) for i in poly.loop_indices]}
        if image.get("tex_image_id") is not None:
            entry["tex_image_id"] = image["tex_image_id"]
        else:
            entry["image_uri"], entry["mime_type"] = image.name, MIME[image.file_format]
            if image.name not in sent:
                entry["image_data"] = _image_base64(image)
                sent.add(image.name)
        result.append(entry)
    return result


# The picture's file bytes as text: from the .blend if packed, otherwise from disk
def _image_base64(image):
    if image.packed_file:
        data = image.packed_file.data
    else:
        with open(bpy.path.abspath(image.filepath), "rb") as f:
            data = f.read()
    return base64.b64encode(data).decode()


# After a successful UPDATE, store the polygon ids the server now has on the faces (incl. fresh face_<uuid> ids
# of new faces), so the next UPDATE sends the same ids instead of inventing new ones.
def _save_face_ids(obj, place):
    root = place["geometries"][0]
    leaves = root["children"][0]["children"] if root["type"] == 9 else root["children"]  # same order as the faces
    was_editing = obj.mode == "EDIT"
    if was_editing:
        bpy.ops.object.mode_set(mode="OBJECT")  # attributes can only be written outside Edit Mode
    attr = obj.data.attributes.get("polygon_objectid") or obj.data.attributes.new("polygon_objectid", "STRING", "FACE")
    for i, leaf in enumerate(leaves):
        attr.data[i].value = leaf["objectid"].encode()
    if was_editing:
        bpy.ops.object.mode_set(mode="EDIT")


# Deleting a Feature (DELETE)

# the feature to delete: the selected fetched object's, otherwise the id typed in the Feature field (no fetch needed)
def _delete_target(context):
    obj = context.active_object
    return (obj.get("feature_id") if obj else None) or context.scene.citydb.feature_id.strip() or None


class CITYDB_OT_delete_feature(bpy.types.Operator):
    bl_idname = "citydb.delete_feature"
    bl_label = "Delete Feature"

    # button click -> "are you sure?" popup first; execute only runs after confirming
    def invoke(self, context, event):
        fid = _delete_target(context)
        if not fid:
            self.report({"ERROR"}, "Select a fetched feature, or type its id in the Feature field.")
            return {"CANCELLED"}
        return context.window_manager.invoke_confirm(
            self, event, title="Delete Feature", confirm_text="Delete", icon="WARNING",
            message=f"Delete '{fid}' from the database? This cannot be undone.")

    def execute(self, context):

        props = context.scene.citydb      # server + collection come from the panel
        fid = _delete_target(context)
        if not fid:
            self.report({"ERROR"}, "Select a fetched feature, or type its id in the Feature field.")
            return {"CANCELLED"}
        try:
            api_client.delete_item(props.server_url, props.collection_id, fid)
        except RuntimeError as e:
            self.report({"ERROR"}, str(e))
            return {"CANCELLED"}
        remove_feature_objects(fid)  # gone from the database, so all its LOD objects leave the scene too
        self.report({"INFO"}, f"Feature {fid} deleted successfully.")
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

OBJECTCLASS_TO_NAME = {oc_id: name for oc_id, name, _ in OBJECT_CLASSES}

# citydb.feature columns the user may change in the panel
EDITABLE_COLUMNS = ("updating_person", "reason_for_update", "termination_date")


def combined_fgjson (place: dict, properties: property, crs: str):

    return {
        "type": "Feature",
        "id": properties.feature_id,
        "conformsTo": CONFORMS_TO,
        "coordRefSys": crs_from_text(crs),
        # JSON-FG "geometry" must be WGS 84 lon/lat (/req/core/geometry-wgs84); Blender only has database CRS
        # coordinates, so it is null and the shape goes in "place". The server reads place only.
        "geometry": None,
        # citydb.feature columns: only the editable ones are sent (dates are set by the server);
        # empty UI fields mean "not set", not an empty string
        "feature":{
            "objectid": properties.feature_id,
            "envelope": list(properties.envelope),
            "objectclass_id": properties.objectclass_id,
            **{name: getattr(properties, name) or None for name in EDITABLE_COLUMNS},
        },
        "metadata": None,  # the operators add the change-log entry (edit steps) here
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
    bpy.utils.register_class(CITYDB_OT_download_log)
    bpy.utils.register_class(CITYDB_OT_tag_faces)

def unregister():
    bpy.utils.unregister_class(CITYDB_OT_tag_faces)
    bpy.utils.unregister_class(CITYDB_OT_download_log)
    bpy.utils.unregister_class(CityDB_OT_remove_propety)
    bpy.utils.unregister_class(CityDB_OT_add_propety)
    bpy.utils.unregister_class(CITYDB_OT_delete_feature)
    bpy.utils.unregister_class(CITYDB_OT_add_feature)
    bpy.utils.unregister_class(CITYDB_OT_replace_feature)
    bpy.utils.unregister_class(CITYDB_OT_update_feature)

