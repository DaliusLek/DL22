
from pathlib import Path

import geopandas as gpd
from shapely.geometry import mapping
from shapely.ops import unary_union

import config


def load_aoi(file_path=None):
    """
    Ikelia naudotojo teritorija arba numatytaja Lietuvos AOI.

    Palaikomi: GeoJSON, GPKG ir SHP.
    Rezultatas: GeoJSON geometrija EPSG:4326 sistemoje.
    """

    path = Path(file_path or config.AOI_FILE).expanduser()

    if not path.is_absolute():
        path = Path(__file__).resolve().parent / path

    if not path.is_file():
        raise ValueError(
            f"Teritorijos failas nerastas: {path}"
        )

    if path.suffix.lower() not in {
        ".geojson", ".json", ".gpkg", ".shp"
    }:
        raise ValueError(
            "Nepalaikomas teritorijos failo formatas."
        )

    data = gpd.read_file(path)

    if data.empty:
        raise ValueError("Teritorijos failas tuscias.")

    if data.crs is None:
        raise ValueError(
            "Faile nenurodyta koordinačių sistema (CRS)."
        )

    # Viska suvienodiname i WGS84
    data = data.to_crs("EPSG:4326")

    
    geometries = []

    for geom in data.geometry:
        if geom is None or geom.is_empty:
            continue

        if geom.geom_type not in {"Polygon", "MultiPolygon"}:
            raise ValueError(
                "Teritorijos faile yra ne poligonine geometrija: "
                f"{geom.geom_type}"
            )

        if not geom.is_valid:
            geom = geom.buffer(0)

        if geom.is_empty or not geom.is_valid:
            raise ValueError(
                "Teritorijos faile yra netaisyklinga geometrija."
            )

        if geom.geom_type not in {"Polygon", "MultiPolygon"}:
            raise ValueError(
                "Nepavyko atkurti poligonines geometrijos."
            )

        geometries.append(geom)

    if not geometries:
        raise ValueError(
            "Faile nerasta tinkamu teritorijos poligonu."
        )

    # Sujungiame visus sklypus i bendra paieskos teritorija
    geometry = unary_union(geometries)

    if geometry.is_empty or not geometry.is_valid:
        raise ValueError(
            "Nepavyko sujungti teritorijos geometriju."
        )

    return mapping(geometry)



def get_bbox(geometry):
    from shapely.geometry import shape

    min_x, min_y, max_x, max_y = shape(geometry).bounds

    return [min_x, min_y, max_x, max_y]



def get_aoi_info(file_path):
    data = gpd.read_file(file_path)

    if data.empty:
        raise ValueError("Teritorijos failas tuscias.")

    if data.crs is None:
        raise ValueError("Faile nenurodytas CRS.")

    polygon_count = sum(
        geom is not None
        and not geom.is_empty
        and geom.geom_type in {"Polygon", "MultiPolygon"}
        for geom in data.geometry
    )

    if polygon_count == 0:
        raise ValueError("Faile nera poligonu.")

    return {
        "crs": data.crs.to_string(),
        "polygon_count": polygon_count,
        "target_crs": "EPSG:4326",
    }
