import json
from app.database.queries import post_item
from app.models.feature import Feature
from app.processors.converter import fgjson_to_geojson


###====== FOR ITEMS ======###
###=======================###

## CREATE (POST) ##
async def create_feature(collection_id: str, feature: Feature):
    geometry = fgjson_to_geojson(feature.place or feature.geometry) #since place holds the 3D goemetry in FG-JSON, i put "place" property of the feature. feature.geometry is a fallback for 2D if there's no active 3D created geomtery in Blender.
    await post_item(collection_id, feature.properties["gmlid"], geometry)
    return {"Message":"Fetaure added succesfully"}