import json
# from config import AOI_FILE
import config


def load_aoi():
    with open(config.AOI_FILE, "r", encoding="utf-8") as f:
        aoi = json.load(f)

    return aoi["features"][0]["geometry"]


def get_bbox(geometry):
    coordinates = geometry["coordinates"]

    xs = []
    ys = []

    for polygon in coordinates:
        for ring in polygon:
            for point in ring:
                xs.append(point[0])
                ys.append(point[1])

    return [
        min(xs),
        min(ys),
        max(xs),
        max(ys)
    ]