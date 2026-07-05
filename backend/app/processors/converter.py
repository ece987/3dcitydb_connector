### Coverting the endcodings ###

def geojson_to_fgjson(geometry: dict, crs: str = "http://www.opengis.net/def/crs/EPSG/0/25832") -> dict:
    result = {"type": geometry["type"], "coordRefSys": crs}
    if geometry["type"] == "GeometryCollection":
        result["geometries"] = geometry["geometries"]
    else:
        result["coordinates"] = geometry["coordinates"]
    return result

def fgjson_to_geojson(place: dict) -> dict:
    return {
        "type": place["type"],
        "coordinates": place["coordinates"]   # strip coordRefSys back out
    }

