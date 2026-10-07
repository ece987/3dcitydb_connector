bl_info = {
    "name": "3DCityDB Connector",
    "author": "Ece Atesoglu",
    "version": (1, 0),
    "blender": (4, 2, 0),
    "category": "3D View",
}

from . import properties
from .operators import fetch, push, validate
from .interface import panel


def register():
    properties.register()
    fetch.register()
    push.register()
    validate.register()
    panel.register()


def unregister():
    panel.unregister()
    validate.unregister()
    push.unregister()
    fetch.unregister()
    properties.unregister()
