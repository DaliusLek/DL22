from collections import defaultdict

from shapely.geometry import shape
from shapely.ops import unary_union, transform
from pyproj import Transformer


def group_by_date(products):

    grouped = defaultdict(list)

    for product in products:
        date = product["properties"]["datetime"][:10]
        grouped[date].append(product)

    return grouped


def calculate_coverage(products, aoi_geometry):

    aoi = shape(aoi_geometry)

    transformer = Transformer.from_crs(
        "EPSG:4326",
        "EPSG:3035",
        always_xy=True
    )

    aoi_projected = transform(
        transformer.transform,
        aoi
    )

    aoi_area = aoi_projected.area

    grouped = group_by_date(products)

    results = []

    for date, date_products in grouped.items():

        footprints = []

        for product in date_products:
            footprint = shape(product["geometry"])

            if footprint.intersects(aoi):
                footprints.append(footprint)

        if not footprints:
            continue

        combined = unary_union(footprints)

        covered = combined.intersection(aoi)

        covered_projected = transform(
            transformer.transform,
            covered
        )

        coverage_percent = (
            covered_projected.area / aoi_area
        ) * 100

        results.append({
            "date": date,
            "coverage": coverage_percent,
            "products": len(footprints)
        })

    results.sort(
        key=lambda x: x["coverage"],
        reverse=True
    )

    return results