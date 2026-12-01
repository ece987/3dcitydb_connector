import os
import tempfile
import bpy
from ..utils import api_client

def load_texture_image(tex_image_id, data):
    # 1. write the bytes to a temp file
    path = os.path.join(tempfile.gettempdir(), f"citydb_tex_{tex_image_id}")
    with open(path, "wb") as f:
        f.write(data)

    # 2. let Blender read the file, then copy it into the .blend
    image = bpy.data.images.load(path)
    image.pack()
    os.remove(path)

    # 3. remember where it came from (for write-back later)
    image.name = f"tex_{tex_image_id}"
    image["tex_image_id"] = tex_image_id
    return image

def get_texture_image(server_url, tex_image_id):
    # reuse an image already in the .blend, so a second fetch doesn't download again
    name = f"tex_{tex_image_id}"
    if name in bpy.data.images:
        return bpy.data.images[name]
    data = api_client.fetch_texture(server_url, tex_image_id)
    return load_texture_image(tex_image_id, data)

def get_texture_material(image):
    name = f"mat_{image['tex_image_id']}"
    if name in bpy.data.materials:
        return bpy.data.materials[name]

    mat = bpy.data.materials.new(name)
    mat["tex_image_id"] = image["tex_image_id"]  # UPDATE reads it to write the face's UVs back to this image
    if mat.node_tree is None:                     # Blender 4.x: new materials have no nodes until use_nodes is on
        mat.use_nodes = True
    nodes = mat.node_tree.nodes

    bsdf = nodes["Principled BSDF"]            # every new material already has this node
    tex = nodes.new("ShaderNodeTexImage")      # the "Image Texture" node
    tex.image = image

    mat.node_tree.links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    return mat

### One material slot per image; each face points at its slot through material_index.
# Returns the tex_image_ids that could not be downloaded (those faces stay untextured).
def apply_textures(mesh, face_appearance, server_url):
    tex_ids = {a["tex_image_id"] for a in face_appearance if a and a["tex_image_id"] is not None}
    if not tex_ids:
        return []

    # slot 0 stays empty: material_index defaults to 0, so untextured faces land here
    mesh.materials.append(None)
    slot_of = {}
    failed = []
    for tex_id in sorted(tex_ids):
        try:
            image = get_texture_image(server_url, tex_id)
        except Exception:
            failed.append(tex_id)
            continue
        mesh.materials.append(get_texture_material(image))
        slot_of[tex_id] = len(mesh.materials) - 1

    for poly in mesh.polygons:
        appearance = face_appearance[poly.index]
        if appearance and appearance["tex_image_id"] in slot_of:
            poly.material_index = slot_of[appearance["tex_image_id"]]

    return failed
