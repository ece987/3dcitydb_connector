import json
from datetime import datetime
from app.database.queries import post_item, put_item, patch_item, delete_item
from fastapi import HTTPException
from app.models.feature import Feature, Metadata
from app.database.connection import get_srid, crs_uri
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

# Coordinates are written as-is in the database CRS, so data in any other CRS would land in the wrong place.
async def _check_crs(feature: Feature):
    expected = crs_uri(await get_srid())
    if feature.coordRefSys.rstrip("/").rsplit("/", 1)[-1] != expected.rsplit("/", 1)[-1]:
        raise HTTPException(status_code=400, detail=f"coordRefSys {feature.coordRefSys!r} does not match the database CRS {expected}")

## CREATE (POST) ##
async def create_feature(collection_id: str, feature: Feature):
    await _check_crs(feature)
    if feature.place:
        place_dict = feature.place.model_dump()
        geometry = place_to_geojson(place_dict)
        geometry_properties = _place_to_geometry_properties(place_dict["geometries"][0])
    else:
        geometry = fgjson_to_geojson(feature.geometry)
        geometry_properties = None
    meta = feature.feature
    md = feature.metadata or Metadata()  # provenance lives in the metadata block
    await post_item(
        collection_id,
        meta.objectid,
        geometry,
        last_modification_date=_parse_datetime(md.last_modification_date),
        updating_person=md.updating_person,
        reason_for_update=md.reason_for_update,
        creation_date=_parse_datetime(md.creation_date),
        termination_date=_parse_datetime(md.termination_date),
        properties=feature.properties,
        geometry_properties=geometry_properties,
        envelope=meta.envelope
    )
    return {"Message": "Fetaure added succesfully"}

## REPLACE (PUT) ##
async def replace_feature(collection_id: str, feature: Feature, feature_id: str):
    meta = feature.feature
    md = feature.metadata or Metadata()  # provenance lives in the metadata block
    if feature_id != feature.id:
        return {"Message": "Feature id is not matched."}
    await _check_crs(feature)
    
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
        last_modification_date=_parse_datetime(md.last_modification_date),
        updating_person=md.updating_person,
        reason_for_update=md.reason_for_update,
        creation_date=_parse_datetime(md.creation_date),
        termination_date=_parse_datetime(md.termination_date),
        properties=feature.properties,
        geometry_properties=geometry_properties,
        envelope=meta.envelope
    )

    return {"Message": "Feature replaced succesfully."}

## UPDATE (PATCH) ##
async def update_feature(collection_id: str, feature: Feature, feature_id: str):
    meta = feature.feature
    md = feature.metadata or Metadata() 
    if feature_id != feature.id:
        raise HTTPException(status_code=400, detail="Feature id does not match the URL")
    await _check_crs(feature)

    # UPDATE keeps polygon ids, so it needs the place tree; plain geometry has no ids or lod
    if not feature.place:
        raise HTTPException(status_code=400, detail="UPDATE needs place geometry (objectIds + lod)")
    root = feature.place.model_dump()["geometries"][0]
    if root.get("lod") is None:
        raise HTTPException(status_code=400, detail="Root geometry has no lod")

    await patch_item(collection_id,
        meta.objectid,
        root,
        str(root["lod"]),  # val_lod is a text column
        last_modification_date=_parse_datetime(md.last_modification_date),
        updating_person=md.updating_person,
        reason_for_update=md.reason_for_update,
        creation_date=_parse_datetime(md.creation_date),
        termination_date=_parse_datetime(md.termination_date),
        properties=None,  # parked: update_properties' ON CONFLICT has no unique constraint to hit
        envelope=meta.envelope,
    )

    return {"Message": "Feature updated succesfully."}

## DELETE (DELETE) ##
async def delete_feature(collection_id: str, feature_id: str):

    await delete_item(collection_id,
        feature_id,
    )

    return {"Message": "Feature deleted succesfully"}