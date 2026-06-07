### Delivery point of client requests to backend layer (router layer) 

import urllib.request
import json


def get(url, timeout=10):
    with urllib.request.urlopen(url, timeout=timeout) as response:
        return json.loads(response.read())


def fetch_items(server_url, collection_id, bbox=None):
    url = f"{server_url}/collections/{collection_id}/items"
    if bbox:
        url += f"?bbox={bbox}"
    return get(url)


def check_connection(server_url):
    get(server_url, timeout=5)
