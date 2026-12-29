### TAG FROM IFC: BIM elements (opened with Bonsai) -> one mesh whose faces carry CityGML surface classes
### The class comes from the IFC model, not from the user: an IfcWindow's faces become WindowSurface, and so on.
### Create / Replace then store the mesh like any other tagged mesh (see _face_classes in push.py).

import math
import os
from datetime import date
import bpy
import bmesh

# IFC class -> CityGML class; a slab's class depends on what kind of slab it is (PredefinedType)
# 905 BuildingInstallation (ornaments, fins) and 903 BuildingConstructiveElement (columns) are objects, not surfaces
IFC_SURFACES = {"IfcWall": 709, "IfcWindow": 719, "IfcDoor": 718, "IfcRoof": 712,
                "IfcBuildingElementProxy": 905, "IfcShadingDevice": 905, "IfcColumn": 903}
SLAB_SURFACES = {"ROOF": 712, "BASESLAB": 710, "FLOOR": 713}
# parts of a curtain wall (glass panes, frame bars) -> WindowSurface; other plates / members (e.g. steel) stay untagged
CURTAIN_WALL_PARTS = ("CURTAIN_PANEL", "MULLION")
# per face, which IFC element it comes from -> attributes of its LOD3 surface, so a WallSurface can be found in the IFC
IFC_ATTRIBUTES = ("ifcGlobalId", "ifcClass", "ifcName")


# the CityGML class of one IFC element, 0 = not in the tables (its geometry is kept, untagged)
def _surface_class(element):
    if element.is_a("IfcSlab"):
        return SLAB_SURFACES.get(element.PredefinedType, 0)
    if element.is_a() in ("IfcPlate", "IfcMember"):
        return 719 if element.PredefinedType in CURTAIN_WALL_PARTS else 0
    return next((cid for name, cid in IFC_SURFACES.items() if element.is_a(name)), 0)


class CITYDB_OT_tag_from_ifc(bpy.types.Operator):
    """Join the selected Bonsai elements into one new mesh, tagged with the surface classes of their IFC classes"""
    bl_idname = "citydb.tag_from_ifc"
    bl_label = "Tag from IFC"

    def execute(self, context):
        try:
            from bonsai import tool  # only there when the Bonsai extension is installed
        except ImportError:
            self.report({"ERROR"}, "Bonsai is not installed: it reads the IFC file.")
            return {"CANCELLED"}

        elements = [(o, tool.Ifc.get_entity(o)) for o in context.selected_objects if o.type == "MESH"]
        elements = [(o, e) for o, e in elements if e and e.is_a("IfcElement")]
        if not elements:
            self.report({"ERROR"}, "Select IFC elements (walls, windows, ...) of a project opened with Bonsai.")
            return {"CANCELLED"}

        # the elements are copied, the IFC project stays as it is
        joined = bmesh.new()
        layer = joined.faces.layers.int.new("citydb_class")
        for key in IFC_ATTRIBUTES:
            joined.faces.layers.string.new(key)
        for obj, element in elements:
            part = bmesh.new()
            part.from_mesh(obj.data)
            part.transform(obj.matrix_world)
            # Bonsai's meshes are triangles: merge the ones in the same plane back into whole faces
            bmesh.ops.dissolve_limit(part, angle_limit=math.radians(0.1), verts=part.verts, edges=part.edges)
            tag = part.faces.layers.int.new("citydb_class")
            for face in part.faces:
                face[tag] = _surface_class(element)
            for key, value in zip(IFC_ATTRIBUTES, (element.GlobalId, element.is_a(), element.Name or "")):
                text = part.faces.layers.string.new(key)
                for face in part.faces:
                    face[text] = value.encode()
            mesh = bpy.data.meshes.new("part")
            part.to_mesh(mesh)
            part.free()
            joined.from_mesh(mesh)
            bpy.data.meshes.remove(mesh)

        mesh = bpy.data.meshes.new("ifc_tagged")
        joined.to_mesh(mesh)
        tagged = sum(face[layer] > 0 for face in joined.faces)
        joined.free()
        new = bpy.data.objects.new("ifc_tagged", mesh)
        new["from_ifc"] = True  # many solids side by side, not one closed solid: see _is_closed
        context.scene.collection.objects.link(new)

        ifc = tool.Ifc.get()
        building = ifc.by_type("IfcBuilding")[0]
        # where the mesh comes from -> lineage of its LOD3 surfaces (not of the building: its LOD2 isn't from the IFC)
        new["ifc_source"] = (f"{ifc.schema} file {os.path.basename(tool.Ifc.get_path() or '') or 'unsaved'}, "
                             f"IfcBuilding {building.GlobalId}, {len(elements)} elements, via Bonsai, {date.today()}")

        for o in context.selected_objects:
            o.select_set(False)
        new.select_set(True)
        context.view_layer.objects.active = new
        self.report({"INFO"}, f"{len(elements)} IFC elements joined: {tagged} of {len(mesh.polygons)} faces tagged")
        return {"FINISHED"}


def register():
    bpy.utils.register_class(CITYDB_OT_tag_from_ifc)


def unregister():
    bpy.utils.unregister_class(CITYDB_OT_tag_from_ifc)
