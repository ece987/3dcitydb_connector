### Coordinate Transformations ###
# In here I will be using pyproj and affine transformation


from pyproj import Transformer
import numpy as np


### LOCAL TO REAL WORLD ###
# Describing the local coordinate system (Blender)

class matrices:
    def coord_trans(self, R11:float, R12:float, R13:float, 
                    R21:float, R22:float, R23:float, 
                    R31:float, R32:float, R33:float, 
                    Tx:float, Ty:float, Tz:float):
        
    ### TRANSLATION MATRIX (Based on Affine Transformation)
    # R's storing Rotational changes (yaw,pitch,row) T stores Linear changes (X.Y.Z axis)
    
    trans_mat = [[R11,R12,R13,Tx], 
                [R21,R22,R23,Ty],
                [R31,R32,R33,Tz],
                [0,0,0,1]]

    # 2. Get the actual active object first
    obj = bpy.context.active_object

        # Storing lists to hold the coordinate outputs
    coordinates_local = []
    coordinates_real = []


    # Getting the mesh object from selected object (rom the scene)
    if obj and obj.type == 'MESH':
        mesh = obj.data


    # applying local to real transformation
    mesh.trans_mat = coordinates_real

    # Storing the previous coordinates as an attribute
    coordinates_local = []

    # Storing the previous coordinates as an attribute
    coordinates_real = []

    ### LOCAL TO REAL WORLD ###
    # Describing the local coordinate system (Blender)