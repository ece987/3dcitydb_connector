# services/crud.py
import json
from app.database.queries import fetch_buildings
from app.services.geometry import geojson_to_mesh_data
from app.models.feature import Feature, FeatureCollection

async def get_buildings(bbox=None):
    rows = await fetch_buildings(bbox)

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