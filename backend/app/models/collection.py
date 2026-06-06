from pydantic import BaseModel
from typing import Any

COLLECTIONS = {
    Buildings = {
        "Name" = "Buildings" 
        "objectclass_id" = 901
        "Description" = "Watertight solid geometries" },

    BuildingParts = {
        "Name" = "Building Parts"
        "objectclass_id" = 901        
        "Description" =  "Parts of the Buildings" }
    
    Road = {
        "Name" = "Road"
        "objectclass_id" = 901
        "Description" = "Roads"
    }

    Tunnel = {
        "Name" = "Tunnel"
        "objectclass_id" = 901
        "Description" = "Roads"
    }

    WaterBody = {
        "Name" = "WaterBody"
        "objectclass_id" = 901
        "Description" = "Roads"
    }

    Bridge = {
        "Name" = "Bridge"
        "objectclass_id" = 901
        "Description" = "Roads"
        }

    BridgePart = {
        "Name" = "BridgePart"
        "objectclass_id" = 901
        "Description" = "Roads"
        }

    CityFurniture = {
        "Name" = "CityFurniture"
        "objectclass_id" = 1600
        "Description" = "Roads"
        }

    SolitaryVegetationObject = {
        "Name" = "SolitaryVegetationObject"
        "objectclass_id" = 901
        "Description" = "Roads"
        }   

    PlantCover = {
        "Name" = "PlantCover"
        "objectclass_id" = 1302
        "Description" = "Roads"
        }   
    }
