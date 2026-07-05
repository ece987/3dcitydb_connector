import bpy


class CityDBProperties(bpy.types.PropertyGroup):
    server_url: bpy.props.StringProperty(name="Server", default="http://localhost:8000")
    collection_id: bpy.props.StringProperty(name="Collection", default="buildings")
    feature_id: bpy.props.StringProperty(name="Feature ID", default="")
    session_active: bpy.props.BoolProperty(name="Session Active", default=False)
    unsaved_changes: bpy.props.BoolProperty(name="Unsaved Changes", default=False)


def register():
    bpy.utils.register_class(CityDBProperties)
    bpy.types.Scene.citydb = bpy.props.PointerProperty(type=CityDBProperties)



def unregister():
    del bpy.types.Scene.citydb
    bpy.utils.unregister_class(CityDBProperties)
