### Delivery point of client requests to backend layer (router layer) 

import urllib.request
import json

### WRAPPER FUNCTIONS

# Get
def get(url, timeout=10):
    with urllib.request.urlopen(url, timeout=timeout) as response:
        return json.loads(response.read())

def check_connection(server_url):
    get(server_url, timeout=5)

# Fetching all features in a collection
def fetch_items(server_url, collection_id, bbox=None):
    url = f"{server_url}/collections/{collection_id}/items"
    if bbox:
        url += f"?bbox={bbox}"
    return get(url)

# Fetching a single feature by ID
def fetch_item(server_url, collection_id, feature_id):
    url = f"{server_url}/collections/{collection_id}/items/{feature_id}"
    return get(url)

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

### POST METHODS ###
### CREATE ###
def post(url, payload, timeout=10):
    data = json.dumps(payload).encode("utf-8")
    headers = {
        "Content-Type": "application/json; charset=utf-8",
        "User-Agent": "Python-urllib/3.x",
    }
    request = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code}: {e.read().decode('utf-8')}") from e

def create_item(server_url, collection_id, feature_id, feature_data):
    url = f"{server_url}/collections/{collection_id}/items/{feature_id}"
    return post(url, feature_data)


### REPLACE ###
def put(url, payload, timeout=10):
    data = json.dumps(payload).encode("utf-8")
    headers = {
        "Content-Type": "application/json; charset=utf-8",
        "User-Agent": "Python-urllib/3.x",
    }
    request = urllib.request.Request(url, data=data, headers=headers, method="PUT")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code}: {e.read().decode('utf-8')}") from e

def replace_item(server_url, collection_id, feature_id, feature_data):
    url = f"{server_url}/collections/{collection_id}/items/{feature_id}"
    return put(url, feature_data)


### UPDATE ###
def patch(url, payload, timeout=20):
    data = json.dumps(payload).encode("utf-8")
    headers = {
        "Content-Type": "application/json; charset=utf-8",
        "User-Agent": "Python-urllib/3.x",
    }
    request = urllib.request.Request(url, data=data, headers=headers, method="PATCH")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code}: {e.read().decode('utf-8')}") from e

def update_item(server_url, collection_id, feature_id, feature_data):
    url = f"{server_url}/collections/{collection_id}/items/{feature_id}"
    return patch(url, feature_data)

### DELETE ###
def delete(url, payload, timeout=10):
    data = json.dumps(payload).encode("utf-8")
    headers = {
        "Content-Type": "application/json; charset=utf-8",
        "User-Agent": "Python-urllib/3.x",
    }
    request = urllib.request.Request(url, data=data, headers=headers, method="DELETE")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read())
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code}: {e.read().decode('utf-8')}") from e

def delete_item(server_url, collection_id, feature_id, feature_data):
    url = f"{server_url}/collections/{collection_id}/items/{feature_id}"
    return delete(url, feature_data)
