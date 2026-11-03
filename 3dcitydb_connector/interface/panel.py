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
        layout.prop(props, "collection_id", text="")

        layout.separator()

        # Feature
        layout.label(text="3 · Feature")
        layout.prop(props, "feature_id", text="")

        layout.separator()

        # Fetch (GET)
        layout.label(text="4 · Fetch") #renders the button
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
        layout.operator("citydb.update_feature", text="Update Feature", icon="FILE_TICK")
        layout.operator("citydb.add_feature", text="Add New Feature", icon="ADD")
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
        box.prop(props, "envelope")
        box.prop(props, "last_modification_date")
        box.prop(props, "updating_person")
        box.prop(props, "reason_for_update")
        box.prop(props, "creation_date")
        box.prop(props, "termination_date")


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


def register():
    bpy.utils.register_class(CITYDB_PT_main_panel)
    bpy.utils.register_class(CITYDB_UL_properties)
    bpy.utils.register_class(CITYDB_UL_topological)
    bpy.utils.register_class(CITYDB_PT_feature_menu)
    bpy.utils.register_class(CITYDB_PT_properties_menu)
    bpy.utils.register_class(CITYDB_PT_topology_menu)


def unregister():
    bpy.utils.unregister_class(CITYDB_PT_topology_menu)
    bpy.utils.unregister_class(CITYDB_PT_properties_menu)
    bpy.utils.unregister_class(CITYDB_PT_feature_menu)
    bpy.utils.unregister_class(CITYDB_UL_topological)
    bpy.utils.unregister_class(CITYDB_UL_properties)
    bpy.utils.unregister_class(CITYDB_PT_main_panel)
