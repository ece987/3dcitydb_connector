### Initializing the User Unterface with Blender Graphics 

import bpy


class CITYDB_UL_properties(bpy.types.UIList):
    """Renders each CityDBPropertyItem as an editable key/value row."""

    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        split = layout.split(factor=0.4)
        split.prop(item, "key", text="", emboss=False)
        split.prop(item, "value", text="", emboss=False)


class CITYDB_PT_main_panel(bpy.types.Panel):
    bl_label = "3DCityDB Connector"
    bl_idname = "CITYDB_PT_main_panel"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "3DCityDB"

    def draw(self, context):
        layout = self.layout
        props = context.scene.citydb

        # Server
        layout.label(text="1 · Server")
        layout.prop(props, "server_url", text="")
        layout.operator("citydb.connect", text="Connect")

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
        layout.operator("citydb.fetch_geometry", text="Fetch Geometry") #citydb.fetch_geometry is the bl_idname. So blender triggers button action

        layout.separator()

        # Push (POST)
        layout.label(text="Post")
        layout.operator("citydb.push_geometry", text="Push Geometry")

        layout.separator()

        # Status
        row = layout.row()
        row.label(text="Session Active")
        row.label(text="●", icon="KEYTYPE_MOVING_HOLD_VEC" if props.session_active else "KEYTYPE_EXTREME_VEC")

        row = layout.row()
        row.label(text="Unsaved Changes")
        row.label(text="●", icon="KEYTYPE_MOVING_HOLD_VEC" if props.unsaved_changes else "KEYTYPE_EXTREME_VEC")

        layout.separator()

        # Actions
        layout.operator("citydb.push_changes", text="Push Changes")
        layout.operator("citydb.add_feature", text="Add New Feature")
        layout.operator("citydb.replace_feature", text="Replace Feature")
        layout.operator("citydb.delete_feature", text="Delete Feature")


class CITYDB_PT_feature_menu(bpy.types.Panel):
    bl_label = "Feature Properties"
    bl_idname = "CITYDB_PT_feature_menu"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "3DCityDB"

    def draw(self, context):
        layout = self.layout
        props = context.scene.citydb

        # Define thematic properties here so that user can assign (Feature Table)
        layout.label(text="feature ID")
        layout.prop(props, "feature_id", text="")

        layout.label(text="objectclass_id")
        layout.prop(props, "objectclass_id", text="")

        layout.label(text="envelope")
        layout.prop(props, "envelope", text="")

        layout.label(text="last_modification_date")
        layout.prop(props, "last_modification_date", text="")

        layout.label(text="updating_person")
        layout.prop(props, "updating_person", text="")

        layout.label(text="reason_for_update")
        layout.prop(props, "reason_for_update", text="")

        layout.label(text="creation_date")
        layout.prop(props, "creation_date", text="")

        layout.label(text="termination_date")
        layout.prop(props, "termination_date", text="")

        # Define geometry properties here. User doesn't have to assign here. (Geometry_data Table)
        # They only need to select context.obj.
        # vertices, faces will be seen here automatically

        # layout.label(text="geometry_type")
        # layout.prop(props, "geometry_type", text="")  # TODO: geometry_type not yet added to CityDBProperties


def register():
    bpy.utils.register_class(CITYDB_PT_main_panel)
    bpy.utils.register_class(CITYDB_UL_properties)
    bpy.utils.register_class(CITYDB_PT_feature_menu)


def unregister():
    bpy.utils.unregister_class(CITYDB_PT_feature_menu)
    bpy.utils.unregister_class(CITYDB_UL_properties)
    bpy.utils.unregister_class(CITYDB_PT_main_panel)
