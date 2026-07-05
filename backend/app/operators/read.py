import json
from app.database.queries import fetch_item, fetch_collection
from app.models.feature import Feature, FeatureCollection
from app.processors.converter import geojson_to_fgjson
from app.models.collection import COLLECTIONS

###====== FOR ITEMS ======###
###=======================###

### In here geojson format coming from DB response is being turned into FG-JSON object
## GET METHOD ##

## For a Single Feature ##
async def get_feature(collection_id: str, object_id : str):
    row = await fetch_item(collection_id, object_id) #db response directly lands here as geojson

    if row is None:
        return None
    
    geometry = row["geometry"] if isinstance(row["geometry"], dict) else json.loads(row["geometry"])

    return Feature(
        featureType="Building",
        coordRefSys="https://www.opengis.net/def/crs/EPSG/0/25832",
        place=geojson_to_fgjson(geometry),
        geometry=geometry,
        properties={
            "gmlid": row["gmlid"],
            "measured_height": row["measured_height"],
        }
    )

## For Collections ##
async def get_collection(collection_id: str, bbox=None):

    collection = COLLECTIONS.get(collection_id)
    if collection is None:
        raise ValueError(f"Unknown Collection: {collection_id}")
    
    rows = await fetch_collection(collection_id, bbox)

    features = []
    for row in rows:
        try:
            geometry = row["geometry"] if isinstance(row["geometry"], dict) else json.loads(row["geometry"])
            fgjson_geometry = geojson_to_fgjson(geometry)
        except ValueError as e:
            print(f"Skipping {row['gmlid']}: {e}")
            continue

        features.append(Feature(
            featureType= collection["name"],
            coordRefSys= "https://www.opengis.net/def/crs/EPSG/0/25832",
            place = fgjson_geometry,
            geometry=geometry,
            properties={
                "gmlid": row["gmlid"],
                "measured_height": row["measured_height"],
            }
        ))
    return FeatureCollection(features=features, numberReturned=len(features))

