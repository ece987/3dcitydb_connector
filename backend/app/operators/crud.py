import json
from app.database.queries import fetch_features
from blender_extension.backend.app.operators.converters import geojson_to_mesh_data
from app.endpoints.feature import Feature, FeatureCollection
from.encodings.feature import Feature

###====== FOR ITEMS ======###
###=======================###

## GET METHOD ##
async def get_feature(collection_id: str, bbox=None):
    rows = await fetch_features(bbox)

    features = []
    for row in rows:
        try:
            geometry = row["geometry"] if isinstance(row["geometry"], dict) else json.loads(row["geometry"])
            mesh_data = geojson_to_mesh_data(geometry)

        except ValueError as e:
            print(f"Skipping {row['gmlid']}: {e}")
            continue

        features.append(Feature(
            id=row["gmlid"],
            geometry=geometry,
            properties={
                "gmlid": row["gmlid"],
                "measured_height": row["measured_height"],
                "mesh": mesh_data,          # pre-computed mesh goes in properties
            }
        ))

    return FeatureCollection(features=features, numberReturned=len(features))

# Transforms 
## CREATE (POST) ##
async def create_feature(collection_id: str, feature: Feature):
    rows = await post_features(feature)

    class feature():
        name:str
        id:float
        coordinates:dict

    geometry = feature()

    def add_feature(self,geometry):
        if geometry is


        

    for row in rows:
        if geometry =
        mesh_data = mesh_to_json(geometry)



## REPLACE (PUT) ##
async def replace_feature(collection_id: str, feature: Feature):
    rows = await fetch_features(bbox)


## UPDATE (PATCH) ##
async def update_feature(collection_id: str, feature: Feature):


## DELETE (DELETE) ##
async def delete_feature(collection_id: str, feature:Feature):


###====== FOR COLLECTIONS ======###
###=============================###

### GET METHOD (READ)
async def get_collection(collection_id:str){

}:

### CREATE METHOD (POST)
async def create_collection(collection_id:str){

}:

### REPLACE METHOD (PUT)
async def replace_collection(collection_id:str){

}:

### UPDATE METHOD (PATCH)
async def replace_collection(collection_id:str){

}:

### DELETE METHOD (DELETE)
async def replace_collection(collection_id:str){

}: