import re
from collections import defaultdict

from shapely.geometry import shape


def get_tile_id(product):
    product_id = product.get("id", "")

    match = re.search(r"_T(\d{2}[A-Z]{3})_", product_id)

    if match:
        return match.group(1)

    return "UNKNOWN"


def get_product_info(product):
    properties = product.get("properties", {})

    return {
        "id": product.get("id", ""),
        "tile": get_tile_id(product),
        "datetime": properties.get("datetime", ""),
        "platform": properties.get("platform", ""),
        "cloud_cover": properties.get("eo:cloud_cover"),
        "orbit": properties.get("sat:relative_orbit"),
    }


def get_products_for_date(products, date, aoi_geometry):
    aoi = shape(aoi_geometry)

    selected = []

    for product in products:

        product_date = product["properties"]["datetime"][:10]

        if product_date != date:
            continue

        footprint = shape(product["geometry"])

        if not footprint.intersects(aoi):
            continue

        selected.append(product)

    return selected


def analyse_products(products, date, aoi_geometry):

    selected = get_products_for_date(
        products,
        date,
        aoi_geometry
    )

    print()
    print("==============================================")
    print(f"PRODUKTŲ ANALIZĖ: {date}")
    print("==============================================")

    print(f"Produktų iš viso: {len(selected)}")

    print()

    grouped = defaultdict(list)

    for product in selected:

        info = get_product_info(product)

        grouped[info["tile"]].append(info)

    print(f"Unikalių MGRS tile: {len(grouped)}")

    print()
    print("TILE PRODUKTAI")
    print("----------------------------------------------")

    for tile in sorted(grouped):

        tile_products = grouped[tile]

        print()
        print(
            f"TILE {tile} "
            f"({len(tile_products)} produktai)"
        )

        for info in tile_products:

            cloud = info["cloud_cover"]

            if cloud is None:
                cloud_text = "N/A"
            else:
                cloud_text = f"{cloud:.2f}%"

            print(
                f"  {info['datetime']} | "
                f"{info['platform']} | "
                f"orbit={info['orbit']} | "
                f"cloud={cloud_text}"
            )

            print(
                f"    {info['id']}"
            )

    return grouped


from shapely.ops import unary_union, transform
from pyproj import Transformer


def group_by_acquisition(products):

    groups = defaultdict(list)

    for product in products:

        properties = product["properties"]

        platform = properties.get("platform", "unknown")
        orbit = properties.get("sat:relative_orbit", "unknown")
        datetime = properties.get("datetime", "")

        key = (
            platform,
            orbit,
            datetime
        )

        groups[key].append(product)

    return groups


def calculate_group_coverage(products, aoi_geometry):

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

    footprints = []

    for product in products:

        footprint = shape(product["geometry"])

        if footprint.intersects(aoi):
            footprints.append(footprint)

    if not footprints:
        return 0

    combined = unary_union(footprints)

    covered = combined.intersection(aoi)

    covered_projected = transform(
        transformer.transform,
        covered
    )

    return (
        covered_projected.area
        / aoi_projected.area
        * 100
    )


def analyse_acquisitions(products, date, aoi_geometry):

    selected = get_products_for_date(
        products,
        date,
        aoi_geometry
    )

    groups = group_by_acquisition(selected)

    print()
    print("==============================================")
    print("PRASKRIDIMŲ ANALIZĖ")
    print("==============================================")

    for key, group_products in groups.items():

        platform, orbit, datetime = key

        coverage = calculate_group_coverage(
            group_products,
            aoi_geometry
        )

        print()
        print(f"Platforma: {platform}")
        print(f"Orbit: {orbit}")
        print(f"Laikas: {datetime}")
        print(f"Produktų: {len(group_products)}")
        print(f"LT coverage: {coverage:.2f}%")



def select_minimal_products(products, date, aoi_geometry):

    selected = get_products_for_date(
        products,
        date,
        aoi_geometry
    )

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

    total_area = aoi_projected.area

    remaining = selected.copy()

    chosen = []

    current_geometry = None
    current_coverage = 0.0

    while remaining:

        best_product = None
        best_geometry = None
        best_coverage = current_coverage
        best_gain = 0.0

        for product in remaining:

            footprint = shape(product["geometry"])

            if current_geometry is None:
                combined = footprint
            else:
                combined = unary_union([
                    current_geometry,
                    footprint
                ])

            covered = combined.intersection(aoi)

            covered_projected = transform(
                transformer.transform,
                covered
            )

            coverage = (
                covered_projected.area
                / total_area
                * 100
            )

            gain = coverage - current_coverage

            if gain > best_gain:

                best_gain = gain
                best_product = product
                best_geometry = combined
                best_coverage = coverage

        if best_product is None:
            break

        if best_gain < 0.1:
            break

        chosen.append(best_product)

        current_geometry = best_geometry
        current_coverage = best_coverage

        remaining.remove(best_product)

        print(
            f"+ {best_product['id']} | "
            f"gain {best_gain:.2f}% | "
            f"coverage {current_coverage:.2f}%"
        )

    print()
    print("==============================================")
    print("MINIMALUS PRODUKTŲ RINKINYS")
    print("==============================================")
    print(f"Produktų pasirinkta: {len(chosen)}")
    print(f"Galutinis coverage: {current_coverage:.2f}%")

    return chosen


def inspect_download_assets(selected_products):

    print()
    print("==============================================")
    print("PASIRINKTŲ PRODUKTŲ DOWNLOAD INFORMACIJA")
    print("==============================================")

    for index, product in enumerate(selected_products, start=1):

        product_id = product.get("id", "")
        assets = product.get("assets", {})

        print()
        print(f"[{index}/{len(selected_products)}]")
        print(f"Produktas: {product_id}")

        if not assets:
            print("  Asset'ų nėra.")
            continue

        print("  Asset'ai:")

        for asset_name, asset in assets.items():

            href = asset.get("href", "")
            title = asset.get("title", "")
            media_type = asset.get("type", "")

            print(f"    - {asset_name}")

            if title:
                print(f"      title: {title}")

            if media_type:
                print(f"      type: {media_type}")

            print(f"      href: {href}")