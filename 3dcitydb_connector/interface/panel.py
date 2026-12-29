### Initializing the User Unterface with Blender Graphics 

import bpy


class CITYDB_UL_properties(bpy.types.UIList):
    """Renders each CityDBPropertyItem as an editable key/value row."""

    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        split = layout.split(factor=0.4)
        split.prop(item, "key", text="", emboss=False)
        split.prop(item, "value", text="", emboss=False)


class CITYDB_UL_topological(bpy.types.UIList):
    """Renders each CityDBTopologicalItem as a read-only name / collection / link row."""

    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        split = layout.split(factor=0.5)
        split.prop(item, "objectid", text="", emboss=False)
        split.label(text=item.type)


class CITYDB_PT_main_panel(bpy.types.Panel):
    bl_label = "3DCityDB Connector"
    bl_idname = "CITYDB_PT_main_panel"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "3DCityDB"
    bl_icon = "WORLD"

    def draw_header(self, context):
        self.layout.label(text="", icon="WORLD")

    def draw(self, context):
        layout = self.layout
        props = context.scene.citydb

        # Server
        layout.label(text="1 · Server")
        layout.prop(props, "server_url", text="")
        layout.operator("citydb.connect", text="Connect", icon="NETWORK_DRIVE")

        layout.separator()

        # Collection
        layout.label(text="2 · Collection")
        # searchable dropdown of the collections Connect found; still a text field, so typing a name works too
        layout.prop_search(props, "collection_id", props, "collections", text="")

        layout.separator()

        # Feature
        layout.label(text="3 · Feature")
        layout.prop(props, "feature_id", text="")

        layout.separator()

        # Fetch (GET)
        layout.label(text="4 · Fetch") #renders the button

        # collection fetch (Feature field empty): everything inside this area
        row = layout.row(align=True)
        row.prop(props, "bbox", text="BBox")
        row.operator("citydb.pick_bbox", text="", icon="SELECT_SET").mode = "AREA"  # drag a rectangle
        layout.prop(props, "all_types")
        layout.operator("citydb.fetch_geometry", text="Fetch Feature", icon="IMPORT") #citydb.fetch_geometry is the bl_idname. So blender triggers button action

        # LOD switch for the feature in the Feature field, always drawn;
        # LODs that weren't fetched are greyed out, the visible one is pressed
        fid = props.feature_id.strip()
        lod_objects = {o["lod"]: o for o in context.scene.objects
                       if o.get("feature_id") == fid and "lod" in o}
        row = layout.row(align=True)
        for lod in range(4):
            obj = lod_objects.get(lod)
            cell = row.row(align=True)
            cell.enabled = obj is not None
            op = cell.operator("citydb.show_lod", text=f"LOD {lod}",
                               depress=obj is not None and not obj.hide_get())
            op.lod = lod

        layout.separator()

        # Confirm
        col = layout.column(align=True)
        col.operator("citydb.confirm_geometry", text="Confirm Geometry", icon="MESH_DATA")
        col.operator("citydb.confirm_properties", text="Confirm Properties", icon="PROPERTIES")

        layout.separator()

        # Actions
        # CRUD order (Read = Fetch above): Create, Update, Replace (a full update), Delete
        # options for Create on their own row, so the Create button has the same width as the other actions
        # tag selected faces (Edit Mode) with a surface class: Create stores them as WallSurface, RoofSurface, ...
        row = layout.row(align=True)
        row.prop(props, "face_class", text="Surface")
        row.operator("citydb.tag_faces", text="Tag Faces", icon="FACESEL")
        bim = getattr(context.scene, "BIMProperties", None)  # Bonsai's scene settings; None without Bonsai
        if bim and bim.ifc_file:  # only while an IFC project is open
            layout.operator("citydb.tag_from_ifc", text="Tag from IFC", icon="HOME")  # classes from its elements
        row = layout.row(align=True)
        row.prop(props, "create_lod", text="New LOD")  # LOD the new geometry is stored as
        row.operator("citydb.pick_bbox", text="", icon="WORLD").mode = "POINT"  # click where it goes
        layout.operator("citydb.add_feature", text="Create Feature", icon="ADD")
        layout.operator("citydb.update_feature", text="Update Feature", icon="FILE_TICK")
        layout.operator("citydb.replace_feature", text="Replace Feature", icon="FILE_REFRESH")
        layout.operator("citydb.delete_feature", text="Delete Feature", icon="TRASH")


class CITYDB_PT_feature_menu(bpy.types.Panel):
    bl_label = "Feature Identity"
    bl_idname = "CITYDB_PT_feature_menu"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "3DCityDB"
    bl_parent_id = "CITYDB_PT_main_panel"
    bl_icon = "INFO"
    bl_options = {"DEFAULT_CLOSED"}

    def draw_header(self, context):
        self.layout.label(text="", icon="INFO")

    def draw(self, context):
        layout = self.layout
        props = context.scene.citydb

        box = layout.box()
        box.prop(props, "feature_id")
        box.prop(props, "objectclass_id")
        col = box.column()
        col.enabled = False  # read-only: computed from the mesh on every push (and by the server)
        col.prop(props, "envelope")

        # citydb.feature columns - editable: sent with the next push
        box = layout.box()
        box.prop(props, "updating_person")
        box.prop(props, "reason_for_update")
        box.prop(props, "termination_date")

        # citydb.feature columns - read-only: set by the database / server (last modification = time of the push)
        box = layout.box()
        box.enabled = False
        for name in ("last_modification_date", "creation_date", "identifier", "identifier_codespace",
                     "lineage", "valid_from", "valid_to"):
            box.prop(props, name)


class CITYDB_PT_properties_menu(bpy.types.Panel):
    bl_label = "Feature Properties"
    bl_idname = "CITYDB_PT_properties_menu"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "3DCityDB"
    bl_parent_id = "CITYDB_PT_main_panel"
    bl_icon = "PRESET"
    bl_options = {"DEFAULT_CLOSED"}

    def draw_header(self, context):
        self.layout.label(text="", icon="PRESET")

    def draw(self, context):
        layout = self.layout
        props = context.scene.citydb

        box = layout.box()
        header = box.split(factor=0.4)
        header.label(text="Key")
        header.label(text="Value")

        row = box.row()
        row.template_list(
            "CITYDB_UL_properties", "",
            props, "properties",
            props, "properties_index",
        )
        col = row.column(align=True)
        col.operator("citydb.add_property", text="", icon="ADD")
        col.operator("citydb.remove_property", text="", icon="REMOVE")


class CITYDB_PT_topology_menu(bpy.types.Panel):
    bl_label = "Related Features"
    bl_idname = "CITYDB_PT_topology_menu"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "3DCityDB"
    bl_parent_id = "CITYDB_PT_main_panel"
    bl_icon = "OUTLINER"
    bl_options = {"DEFAULT_CLOSED"}

    def draw_header(self, context):
        self.layout.label(text="", icon="OUTLINER")

    def draw(self, context):
        layout = self.layout
        props = context.scene.citydb

        box = layout.box()
        header = box.split(factor=0.5)
        header.label(text="Name")
        header.label(text="Collection")

        box.template_list(
            "CITYDB_UL_topological", "",
            props, "topological",
            props, "topological_index",
        )


# JSON-FG "metadata" = 3DCityDB's metadata schema (database_srs, objectclass, namespace, ade) + the change log
class CITYDB_PT_metadata_menu(bpy.types.Panel):
    bl_label = "Metadata"
    bl_idname = "CITYDB_PT_metadata_menu"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "3DCityDB"
    bl_parent_id = "CITYDB_PT_main_panel"
    bl_options = {"DEFAULT_CLOSED"}

    def draw_header(self, context):
        self.layout.label(text="", icon="TIME")

    def draw(self, context):
        layout = self.layout
        props = context.scene.citydb

        box = layout.box()
        box.enabled = False  # read-only: comes from the database
        for name in ("srid", "srs_name", "objectclass_name", "is_toplevel", "namespace", "ade"):
            box.prop(props, name)

        # change log of the feature (citydb.blender_log): the last lines here, all of them in the downloaded file
        log = list(context.scene.get("citydb_log", []))
        box = layout.box()
        box.label(text=f"Change log ({sum(not l.startswith(' ') for l in log)} entries)", icon="TEXT")
        for line in log[-12:]:
            box.label(text=line)
        box.operator("citydb.download_log", icon="EXPORT")


def register():
    bpy.utils.register_class(CITYDB_PT_main_panel)
    bpy.utils.register_class(CITYDB_UL_properties)
    bpy.utils.register_class(CITYDB_UL_topological)
    bpy.utils.register_class(CITYDB_PT_feature_menu)
    bpy.utils.register_class(CITYDB_PT_properties_menu)
    bpy.utils.register_class(CITYDB_PT_topology_menu)
    bpy.utils.register_class(CITYDB_PT_metadata_menu)  # registered last = drawn at the bottom


def unregister():
    bpy.utils.unregister_class(CITYDB_PT_metadata_menu)
    bpy.utils.unregister_class(CITYDB_PT_topology_menu)
    bpy.utils.unregister_class(CITYDB_PT_properties_menu)
    bpy.utils.unregister_class(CITYDB_PT_feature_menu)
    bpy.utils.unregister_class(CITYDB_UL_topological)
    bpy.utils.unregister_class(CITYDB_UL_properties)
    bpy.utils.unregister_class(CITYDB_PT_main_panel)
