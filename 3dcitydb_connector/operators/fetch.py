import json
import math
import os
import pathlib
import tempfile
import webbrowser
import bpy
from bpy.app.handlers import persistent
from ..utils import api_client
from ..processors.converters import fgjson_to_mesh, crs_to_text
from ..processors.appearance import apply_textures
from .validate import open_edges, TYPE_RULE


class CITYDB_OT_connect(bpy.types.Operator):
    bl_idname = "citydb.connect" #blender is linking 
    bl_label = "Connect"

    def execute(self, context):
        props = context.scene.citydb
        try:
            api_client.check_connection(props.server_url)
            props.session_active = True
            # the database's collections for the Collection dropdown: standalone features first, then their parts
            collections = api_client.get(f"{props.server_url}/collections")["collections"]
            props.collections.clear()
            for c in sorted(collections, key=lambda c: not c.get("isTopLevel")):
                props.collections.add().name = c["id"]
            props.collection_id = props.collection_id  # re-set: asks the server for the collection's class
            self.report({"INFO"}, "Connected to server")
        except Exception as e:
            props.session_active = False
            self.report({"ERROR"}, f"Cannot connect: {e}")
        return {"FINISHED"}


# citydb.feature columns shown in "Feature Identity" (JSON-FG "feature" block, besides objectid/envelope/class)
FEATURE_COLUMNS = ("identifier", "identifier_codespace", "lineage", "last_modification_date", "updating_person",
                   "reason_for_update", "creation_date", "termination_date")


# One change-log entry as text lines (the panel shows them, "Download Log" saves them)
def log_lines(entry):
    who = f" by {entry['person']}" if entry.get("person") else ""
    head = f"{entry.get('time') or ''}  {entry.get('operation') or ''}{who}: {entry.get('message') or ''}"
    return [head] + [f"    - {step}" for step in entry.get("steps") or []]


# BBox field: "minLon,minLat,maxLon,maxLat" (an area), or "lon,lat" (a spot picked for Create Feature)
def picked_point(text):
    values = [float(v) for v in text.split(",")] if text.strip() else []
    return values if len(values) == 2 else None


# The area to fetch: a picked spot becomes the 100 m square around it (50 m -> degrees; longitude degrees shrink with cos(lat))
def area_bbox(text):
    point = picked_point(text)
    if point is None:
        return text.strip()
    lon, lat = point
    d_lat = 50 / 111320
    d_lon = d_lat / math.cos(math.radians(lat))
    return f"{lon - d_lon},{lat - d_lat},{lon + d_lon},{lat + d_lat}"


# lon/lat -> database CRS, per axis (x = a*lon + b, y = c*lat + d), fitted on the fetched features: the corners of their
# envelope (database CRS) against the corners of their "geometry" (WGS84). Lets Create Feature put a mesh on the spot
# clicked on the map; ~1 m accurate near the fetched buildings (the CRS grid is slightly rotated against north).
def _lonlat_fit(features):
    pairs = []
    for feature in features:
        envelope = (feature.get("feature") or {}).get("envelope")
        positions = list(_positions(feature.get("geometry")))
        if envelope and positions:
            lons, lats = [p[0] for p in positions], [p[1] for p in positions]
            pairs += [(min(lons), min(lats), envelope[0], envelope[1]), (max(lons), max(lats), envelope[3], envelope[4])]
    x_fit = _line([(p[0], p[2]) for p in pairs])
    y_fit = _line([(p[1], p[3]) for p in pairs])
    return x_fit + y_fit if x_fit and y_fit else None


# least squares y = a*x + b; None when x doesn't vary
def _line(pairs):
    if len(pairs) < 2:
        return None
    mx, my = sum(p[0] for p in pairs) / len(pairs), sum(p[1] for p in pairs) / len(pairs)
    sxx = sum((p[0] - mx) ** 2 for p in pairs)
    if sxx == 0:
        return None
    a = sum((p[0] - mx) * (p[1] - my) for p in pairs) / sxx
    return [a, my - a * mx]


# every [x, y, (z)] position inside a GeoJSON geometry (any type, also GeometryCollection)
def _positions(geometry):
    if isinstance(geometry, dict):
        yield from _positions(geometry.get("coordinates") or geometry.get("geometries") or [])
    elif isinstance(geometry, list):
        if geometry and isinstance(geometry[0], (int, float)):
            yield geometry
        else:
            for item in geometry:
                yield from _positions(item)


# Removes every object of a feature (all its LODs) and its mesh data from the .blend.
# Used by a re-fetch (replace the old objects) and by DELETE (the feature no longer exists).
def remove_feature_objects(fid):
    for old in [o for o in bpy.data.objects if o.get("feature_id") == fid]:
        mesh = old.data
        bpy.data.objects.remove(old)
        bpy.data.meshes.remove(mesh)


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
                # no feature id: everything inside the picked area; without an area that would be the whole collection
                if not props.bbox.strip():
                    self.report({"ERROR"}, "Enter a Feature ID, or pick an area (BBox) with the map button.")
                    return {"CANCELLED"}
                # "All feature types": every top-level collection (Building, Bridge, Relief, ...), not parts like WallSurface
                # a spot picked for Create: the neighbours of any type give the ground and position (the new feature's
                # own collection may have nothing there)
                if props.all_types or picked_point(props.bbox):
                    collections = api_client.get(f"{props.server_url}/collections")["collections"]
                    collection_ids = [c["id"] for c in collections if c.get("isTopLevel")]
                else:
                    collection_ids = [props.collection_id]

                # everything inside the area, no cap: the payload size depends on the area the user picked.
                # The API returns at most one page per request, so keep asking until all are there.
                features = []
                for cid in collection_ids:
                    offset = 0
                    while True:
                        data = api_client.fetch_items(props.server_url, cid, area_bbox(props.bbox), offset)
                        page = data.get("features", [])
                        # JSON-FG: in a collection the CRS is given once, on the root - hand it to each feature
                        for f in page:
                            f.setdefault("coordRefSys", data.get("coordRefSys"))
                        features += page
                        offset += len(page)
                        if not page or offset >= data.get("numberMatched", 0):
                            break
        except Exception as e:
            self.report({"ERROR"}, f"Fetch failed: {e}")
            return {"CANCELLED"}

        if not features:
            self.report({"WARNING"}, "No features returned")
            return {"FINISHED"}

        # for Create Feature: how map lon/lat turns into database coordinates here, and where the ground is
        # (per feature: envelope centre x, y and its lowest z), as flat float lists (64-bit ID properties)
        fit = _lonlat_fit(features)
        if fit:
            context.scene["citydb_lonlat"] = fit
        envelopes = [(f.get("feature") or {}).get("envelope") for f in features]
        context.scene["citydb_ground"] = [v for e in envelopes if e
                                          for v in ((e[0] + e[3]) / 2, (e[1] + e[4]) / 2, e[2])]

        for feature in features:
            geometry = feature.get("place") or feature.get("geometry")
            if not geometry:
                continue

            props.crs = crs_to_text(feature.get("coordRefSys"))
            meta = feature.get("feature", {})
            props.objectclass_id = str(meta.get("objectclass_id", ""))
            props.envelope = meta.get("envelope") or (0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
            # "feature" block = the citydb.feature columns
            for name in FEATURE_COLUMNS:
                setattr(props, name, meta.get(name) or "")
            interval = (feature.get("time") or {}).get("interval") or ["..", ".."]  # JSON-FG time, ".." = open end
            props.valid_from, props.valid_to = ("" if t == ".." else t for t in interval)
            # "metadata" block = 3DCityDB's metadata schema + the feature's change log
            md = feature.get("metadata") or {}
            props.srid = str(md.get("srid") or "")
            props.srs_name = md.get("srs_name") or ""
            props.objectclass_name = md.get("objectclass") or ""
            props.is_toplevel = {True: "yes", False: "no"}.get(md.get("is_toplevel"), "")
            props.namespace = md.get("namespace") or ""
            props.ade = md.get("ade") or ""
            context.scene["citydb_log"] = [line for entry in md.get("log") or [] for line in log_lines(entry)]

            props.properties.clear()
            for name, value in (feature.get("properties") or {}).items():
                entry = props.properties.add()
                entry.key = name
                entry.value = str(value)
            props.properties_feature = feature.get("id", "")  # UPDATE sends the panel's attributes only to this feature
            
            props.topological.clear()
            for rel in feature.get("topological", []):
                entry = props.topological.add()
                entry.objectid = rel.get("objectid", "")
                entry.type = rel.get("type", "")
                entry.link = rel.get("link") or ""

            fid = feature.get("id", "building")

            # fetching a feature again replaces its objects instead of adding .001 copies
            remove_feature_objects(fid)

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
            stored_types = {}

            for lod, part in parts.items():
                mesh_data = fgjson_to_mesh(part, origin=feature_ref)
                if not mesh_data["faces"]:  # e.g. a LOD made only of lines (lod0MultiCurve): nothing to show
                    continue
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
                    # broken source polygons (e.g. an unclosed ring with a closed UV ring) can have fewer UVs than
                    # corners: that face stays untextured instead of stopping the whole fetch
                    if not appearance or not appearance["uvs"] or len(appearance["uvs"]) != poly.loop_total:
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
                # type code stored in the database (9 Solid, 8 MultiSurface, ...): UPDATE keeps it
                if part.get("geometries"):
                    root = part["geometries"][0]
                    obj["geometry_type"] = root.get("stored_type") or root.get("geometry_type")
                    obj["open_edges"] = len(open_edges(mesh))  # Confirm Geometry compares with this
                    stored_types[lod] = obj["geometry_type"]
                context.collection.objects.link(obj)
                lod_objects[lod] = obj

            # show only the most detailed LOD; the others stay in the Outliner (eye icon)
            shown = max(lod_objects, key=lambda l: -1 if l is None else l, default=None)
            for lod, obj in lod_objects.items():
                if lod != shown:
                    obj.hide_set(True)
            # select the shown object, so Update / Replace / Delete work right after the fetch
            if shown in lod_objects:
                if feature is features[0]:
                    for o in context.selected_objects:
                        o.select_set(False)
                lod_objects[shown].select_set(True)
                context.view_layer.objects.active = lod_objects[shown]

        label = feature_id if feature_id else f"{len(features)} features"
        if len(features) == 1 and features[0].get("place"):  # tell the user what an Update has to fit
            label += " | " + " | ".join(f"LOD {lod}: {TYPE_RULE.get(code, f'type {code}')}"
                                        for lod, code in sorted(stored_types.items()))
        self.report({"INFO"}, f"Imported {label}")
        return {"FINISHED"}


# Opens interface/map.html in the browser, zoomed to the collection's data area (extent from the API),
# where the user picks a bbox to paste into the BBox field.
class CITYDB_OT_pick_bbox(bpy.types.Operator):
    bl_idname = "citydb.pick_bbox"
    bl_label = "Pick on Map"
    # AREA: drag a rectangle (features to fetch for update/replace); POINT: click one spot (where a new feature goes)
    mode: bpy.props.EnumProperty(items=[("AREA", "Area", ""), ("POINT", "Point", "")], default="AREA")

    def execute(self, context):
        props = context.scene.citydb
        try:
            if self.mode == "POINT":
                # a new feature can go anywhere in the database, e.g. a garden next to a building: all collections' area
                boxes = [c["extent"]["spatial"]["bbox"][0] for c in api_client.get(f"{props.server_url}/collections")["collections"]
                         if c.get("isTopLevel") and c.get("extent")]
                extent = [min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)]
            else:
                collection = api_client.get(f"{props.server_url}/collections/{props.collection_id}")
                extent = collection["extent"]["spatial"]["bbox"][0]  # [minLon, minLat, maxLon, maxLat]
        except Exception as e:
            self.report({"ERROR"}, f"Could not get the data area of '{props.collection_id}': {e}")
            return {"CANCELLED"}

        # the extent is written into a copy of the page (a URL ?query is dropped for local files on some systems)
        template = os.path.join(os.path.dirname(os.path.dirname(__file__)), "interface", "map.html")
        page = os.path.join(tempfile.gettempdir(), "citydb_pick_area.html")
        with open(template, encoding="utf-8") as f:
            html = f.read().replace("/*EXTENT*/null", json.dumps(extent)).replace("/*MODE*/'AREA'", f"'{self.mode}'")
        with open(page, "w", encoding="utf-8") as f:
            f.write(html)
        webbrowser.open(pathlib.Path(page).as_uri())
        what = "Click the spot for the new feature" if self.mode == "POINT" else "Drag a rectangle"
        self.report({"INFO"}, f"{what} in the browser, then paste the result into the BBox field")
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


# The panel shows one feature's values (properties_feature). Once no object of that feature is left in the scene
# (deleted by the user, or by Delete Feature), they are stale: clear them. The user's inputs (server, collection,
# Feature field, BBox) stay. Blender calls this after every scene change; writing the panel triggers one more call,
# which then finds nothing to clear.
@persistent
def clear_stale_panel(scene, depsgraph):
    props = scene.citydb
    fid = props.properties_feature
    if not fid or any(o.get("feature_id") == fid for o in scene.objects):
        return
    for name in FEATURE_COLUMNS + ("valid_from", "valid_to", "srid", "srs_name", "objectclass_name",
                                   "is_toplevel", "namespace", "ade"):
        setattr(props, name, "")
    props.envelope = (0.0,) * 6
    props.properties.clear()
    props.topological.clear()
    scene["citydb_log"] = []
    props.properties_feature = ""


def register():
    bpy.utils.register_class(CITYDB_OT_connect)
    bpy.utils.register_class(CITYDB_OT_fetch_geometry)
    bpy.utils.register_class(CITYDB_OT_show_lod)
    bpy.utils.register_class(CITYDB_OT_pick_bbox)
    bpy.app.handlers.depsgraph_update_post.append(clear_stale_panel)


def unregister():
    if clear_stale_panel in bpy.app.handlers.depsgraph_update_post:
        bpy.app.handlers.depsgraph_update_post.remove(clear_stale_panel)
    bpy.utils.unregister_class(CITYDB_OT_pick_bbox)
    bpy.utils.unregister_class(CITYDB_OT_show_lod)
    bpy.utils.unregister_class(CITYDB_OT_fetch_geometry)
    bpy.utils.unregister_class(CITYDB_OT_connect)
