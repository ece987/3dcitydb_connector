### Delivery point of client requests to backend layer (router layer) 

import urllib.request
import json
import os
import tempfile

# copy of the last payload sent (CREATE / REPLACE / UPDATE), for checking it with backend/tools/check_jsonfg_spec.py
LAST_PAYLOAD = os.path.join(tempfile.gettempdir(), "citydb_last_payload.json")

### WRAPPER FUNCTIONS

# Get
def get(url, timeout=10):
    with urllib.request.urlopen(url, timeout=timeout) as response:
        return json.loads(response.read())

def check_connection(server_url):
    get(server_url, timeout=5)

# One page of features of a collection inside a bbox (minLon,minLat,maxLon,maxLat); the caller pages with offset
PAGE_SIZE = 1000

def fetch_items(server_url, collection_id, bbox, offset=0):
    url = f"{server_url}/collections/{collection_id}/items?bbox={bbox}&limit={PAGE_SIZE}&offset={offset}"
    return get(url, timeout=300)  # many textured features can take a while

# Fetching a single feature by ID
def fetch_item(server_url, collection_id, feature_id):
    url = f"{server_url}/collections/{collection_id}/items/{feature_id}"
    return get(url, timeout=300)  # a very detailed feature (e.g. a triangulated IFC model) can take a while

# Downloading texture/images
def download_bytes(url, timeout=20):
    with urllib.request.urlopen(url, timeout=timeout) as response:
        return response.read()

# Then fetch texture/images
def fetch_texture(server_url, tex_image_id):
    url = f"{server_url}/textures/{tex_image_id}"
    return download_bytes(url)

# We use the same get fucntion here but define a new URL path
def fetch_envelope(server_url, collection_id, bbox=None):
    url = f"{server_url}/collections/{collection_id}/envelope"
    if bbox:
        url += f"?bbox={bbox}"
    return get(url)

### WRITE METHODS ###
# One sender for CREATE (POST), REPLACE (PUT), UPDATE (PATCH) and DELETE: they only differ in the HTTP method.
# Server errors come back as RuntimeError("HTTP <code>: <message>"), which the operators show in Blender.
def _send(url, method, payload=None, timeout=120):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    if data:
        with open(LAST_PAYLOAD, "wb") as f:
            f.write(data)
    headers = {"Content-Type": "application/json; charset=utf-8", "User-Agent": "Python-urllib/3.x"}
    request = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code}: {e.read().decode('utf-8')}") from e

def _item_url(server_url, collection_id, feature_id):
    return f"{server_url}/collections/{collection_id}/items/{feature_id}"

def create_item(server_url, collection_id, feature_id, feature_data):
    return _send(_item_url(server_url, collection_id, feature_id), "POST", feature_data)

def replace_item(server_url, collection_id, feature_id, feature_data):
    return _send(_item_url(server_url, collection_id, feature_id), "PUT", feature_data)

def update_item(server_url, collection_id, feature_id, feature_data):
    return _send(_item_url(server_url, collection_id, feature_id), "PATCH", feature_data)

def delete_item(server_url, collection_id, feature_id):
    return _send(_item_url(server_url, collection_id, feature_id), "DELETE")
