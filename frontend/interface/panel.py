### Initializing the User Unterface with Blender Graphics 

import bpy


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
        layout.operator("citydb.delete_feature", text="Delete Feature")


def register():
    bpy.utils.register_class(CITYDB_PT_main_panel)


def unregister():
    bpy.utils.unregister_class(CITYDB_PT_main_panel)
