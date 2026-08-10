### Coordinate Transformations ###
# In here I will be using pyproj and affine transformation

# from pyproj import Transformer
# from frontend.utils.api_client import fetch_items
# import numpy as np
# import bpy

### LOCAL TO REAL WORLD ###
# Describing the local coordinate system (Blender)

# class matrices:
#     def coord_trans(self, R11:float, R12:float, R13:float,
#                     R21:float, R22:float, R23:float,
#                     R31:float, R32:float, R33:float,
#                     Tx:float, Ty:float, Tz:float):

#         obj = bpy.context.active_object
#         mesh = obj.data

#         results = []
#         for vertex in mesh.vertices:
#             local_coord = obj.matrix_world @ vertex.co

#             # object coordinates coming from blender but in the homogeneous format
#             homogeneous = np.array([local_coord.x, local_coord.y, local_coord.z, 1.0])

#             a = trans_mat
#             b = homogeneous

#             world_coord = np.dot(a,b)

#         return results

#         ### FOR READ SCENARIO (RETRIEVE)
#         ### Place the BBox at origin
#         ### Get envelope values

# response = fetch_items(server_url, collection_id, bbox)
# bbox_values = response[0]["x_min"]
