import json
from datetime import datetime
from app.database.queries import post_item, put_item
from app.models.feature import Feature
from app.processors.converter import fgjson_to_geojson, place_to_geojson


###====== FOR ITEMS ======###
###=======================###

def _parse_datetime(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None

def _place_to_geometry_properties(children: dict) -> dict:

    node = {
        "type": children.get("type")}
    
    if children.get("objectid") is not None:
        node["objectid"] = children["objectid"]

    if children.get("geometryIndex") is not None:
        node["geometryIndex"] = children["geometryIndex"]


    if children.get("children"):
        node["children"] = [_place_to_geometry_properties(leaf) for leaf in children["children"]]
    return node

## CREATE (POST) ##
async def create_feature(collection_id: str, feature: Feature):
    if feature.place:
        place_dict = feature.place.model_dump()
        geometry = place_to_geojson(place_dict)
        geometry_properties = _place_to_geometry_properties(place_dict["geometries"][0])
    else:
        geometry = fgjson_to_geojson(feature.geometry)
        geometry_properties = None
    meta = feature.feature
    await post_item(
        collection_id,
        meta.objectid,
        geometry,
        last_modification_date=_parse_datetime(meta.last_modification_date),
        updating_person=meta.updating_person,
        reason_for_update=meta.reason_for_update,
        creation_date=_parse_datetime(meta.creation_date),
        termination_date=_parse_datetime(meta.termination_date),
        properties=feature.properties,
        geometry_properties=geometry_properties,
        envelope=meta.envelope
    )
    return {"Message": "Fetaure added succesfully"}

## REPLACE (PUT) ##
async def replace_feature(collection_id: str, feature: Feature, feature_id: str):
    meta = feature.feature
    if feature_id != feature.id:
        return {"Message": "Feature id is not matched."}
    
    if feature.place:
        place_dict = feature.place.model_dump()
        geometry = place_to_geojson(place_dict)
        geometry_properties = _place_to_geometry_properties(place_dict["geometries"][0])
    else:
        geometry = fgjson_to_geojson(feature.geometry)
        geometry_properties = None

    await put_item(collection_id,
        meta.objectid,
        geometry,
        last_modification_date=_parse_datetime(meta.last_modification_date),
        updating_person=meta.updating_person,
        reason_for_update=meta.reason_for_update,
        creation_date=_parse_datetime(meta.creation_date),
        termination_date=_parse_datetime(meta.termination_date),
        properties=feature.properties,
        geometry_properties=geometry_properties,
        envelope=meta.envelope
    )

    return {"Message": "Feature replaced succesfully"}