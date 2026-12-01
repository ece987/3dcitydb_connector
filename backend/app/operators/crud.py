import json
from datetime import datetime, timezone
from app.database.queries import post_item, put_item, patch_item, delete_item, write_log
from fastapi import HTTPException
from app.models.feature import Feature
from app.database.connection import get_srid, crs_uri


###====== FOR ITEMS ======###
###=======================###

def _parse_datetime(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None

# Coordinates are written as-is in the database CRS, so data in any other CRS would land in the wrong place.
# A compound CRS [horizontal, vertical] is checked by its horizontal part, the database's own SRID.
async def _check_crs(feature: Feature):
    srid = await get_srid()
    crs = feature.coordRefSys
    horizontal = crs[0] if isinstance(crs, list) and crs else crs
    if not isinstance(horizontal, str) or horizontal.rstrip("/").rsplit("/", 1)[-1] != str(srid):
        raise HTTPException(status_code=400, detail=f"coordRefSys {crs!r} does not match the database CRS {crs_uri(srid)}")

# After a successful change: one row in the change log (citydb.blender_log), with the edit steps Blender sent
# in metadata.log. Only successful changes are logged; a failed push changed nothing.
# textures: image_uri -> tex_image_id of the new pictures just stored, so Blender can tag its images with their ids
async def _logged(feature: Feature | None, feature_id: str, operation: str, message: str, textures: dict | None = None):
    sent = feature.metadata.log[-1] if feature and feature.metadata and feature.metadata.log else None
    person = feature.feature.updating_person if feature else None
    await write_log(feature_id, operation, message, person, sent.steps if sent else [])
    return {"Message": message, "textures": textures or {}}

## CREATE (POST) ##
async def create_feature(collection_id: str, feature: Feature, feature_id: str):
    if not feature_id.strip():
        raise HTTPException(status_code=400, detail="Feature id is empty")
    if feature_id != feature.id or feature_id != feature.feature.objectid:
        raise HTTPException(status_code=400, detail="Feature id does not match the URL")
    await _check_crs(feature)
    # like UPDATE: the place tree carries the polygons and the LOD
    if not feature.place:
        raise HTTPException(status_code=400, detail="CREATE needs place geometry (polygons + lod)")
    root = feature.place.model_dump()["geometries"][0]
    if root.get("lod") is None:
        raise HTTPException(status_code=400, detail="Root geometry has no lod")

    md = feature.feature  # the citydb.feature columns
    now = datetime.now(timezone.utc)  # a new feature is created and last modified now
    textures = await post_item(collection_id, feature_id, root, int(root["lod"]),
        last_modification_date=now,
        updating_person=md.updating_person,
        reason_for_update=md.reason_for_update,
        creation_date=_parse_datetime(md.creation_date) or now,
        termination_date=_parse_datetime(md.termination_date),
        properties=feature.properties,
    )
    return await _logged(feature, feature_id, "CREATE", "Feature created successfully.", textures)

## REPLACE (PUT) ##
async def replace_feature(collection_id: str, feature: Feature, feature_id: str):
    if feature_id != feature.id or feature_id != feature.feature.objectid:
        raise HTTPException(status_code=400, detail="Feature id does not match the URL")
    await _check_crs(feature)
    if not feature.place:
        raise HTTPException(status_code=400, detail="REPLACE needs place geometry (polygons + lod)")
    root = feature.place.model_dump()["geometries"][0]
    if root.get("lod") is None:
        raise HTTPException(status_code=400, detail="Root geometry has no lod")

    md = feature.feature  # the citydb.feature columns
    textures = await put_item(collection_id, feature_id, root, int(root["lod"]),
        last_modification_date=datetime.now(timezone.utc),  # a REPLACE is a modification
        updating_person=md.updating_person,
        reason_for_update=md.reason_for_update,
        creation_date=_parse_datetime(md.creation_date),
        termination_date=_parse_datetime(md.termination_date),
        properties=feature.properties,
    )
    return await _logged(feature, feature_id, "REPLACE", "Feature replaced successfully.", textures)

## UPDATE (PATCH) ##
async def update_feature(collection_id: str, feature: Feature, feature_id: str):
    meta = feature.feature
    md = feature.feature  # the citydb.feature columns
    if feature_id != feature.id:
        raise HTTPException(status_code=400, detail="Feature id does not match the URL")
    await _check_crs(feature)

    # UPDATE keeps polygon ids, so it needs the place tree; plain geometry has no ids or lod
    if not feature.place:
        raise HTTPException(status_code=400, detail="UPDATE needs place geometry (objectIds + lod)")
    root = feature.place.model_dump()["geometries"][0]
    if root.get("lod") is None:
        raise HTTPException(status_code=400, detail="Root geometry has no lod")

    textures = await patch_item(collection_id,
        meta.objectid,
        root,
        str(root["lod"]),  # val_lod is a text column
        last_modification_date=datetime.now(timezone.utc),  # an UPDATE is a modification: the server sets the time
        updating_person=md.updating_person,
        reason_for_update=md.reason_for_update,
        creation_date=_parse_datetime(md.creation_date),
        termination_date=_parse_datetime(md.termination_date),
        properties=feature.properties,  # None = not sent (Blender's panel shows another feature's attributes)
        envelope=meta.envelope,
    )

    return await _logged(feature, feature_id, "UPDATE", "Feature updated successfully.", textures)

## DELETE (DELETE) ##
async def delete_feature(collection_id: str, feature_id: str):

    await delete_item(collection_id,
        feature_id,
    )

    return await _logged(None, feature_id, "DELETE", "Feature deleted successfully.")