
from aoi import load_aoi, get_bbox
from copernicus_search import search_products
from coverage import calculate_coverage
from clouds import (
    prepare_geometry,
    calculate_cloud_percentage,
    CloudAuthenticationError,
)
from auth import get_access_token

import config


class SearchServiceError(Exception):
    pass


def run_search(progress=None, territory_file=None):
    """
    Vykdo Sentinel-2 paieska ir debesuotumo skaiciavima.

    progress(event, **details) - pasirenkamas progreso callback.
    Grazina dict su produktais, geometrija, rezultatais
    ir datomis, kuriu nepavyko patikrinti.
    """

    def notify(event, **details):
        if progress is not None:
            progress(event, **details)

    notify("loading_aoi")
    geometry = load_aoi(territory_file)
    bbox = get_bbox(geometry)

    notify("searching_products")

    products = search_products(
        bbox,
        progress_callback=notify
    )

    notify("products_found", count=len(products))

    if not products:
        return {
            "geometry": geometry,
            "products": [],
            "results": [],
            "failed_dates": [],
        }

    notify("calculating_coverage")
    coverage_results = calculate_coverage(
        products, geometry
    )

    candidates = [
        result
        for result in coverage_results
        if result["coverage"] >= config.MIN_COVERAGE
    ]

    notify(
        "coverage_calculated",
        count=len(candidates),
    )

    if not candidates:
        return {
            "geometry": geometry,
            "products": products,
            "results": [],
            "failed_dates": [],
        }

    notify("authenticating")
    token = get_access_token()

    notify("preparing_geometry")
    geometry_3035 = prepare_geometry(geometry)

    results = []
    failed_dates = []

    def check_date(result, index, total, retry=False):
        date = result["date"]

        notify(
            "checking_clouds",
            date=date,
            index=index,
            total=total,
            retry=retry,
        )

        cloud = calculate_cloud_percentage(
            date,
            geometry_3035,
            token,
        )

        result["cloud"] = cloud

        notify(
            "clouds_calculated",
            date=date,
            cloud=cloud,
        )

        if cloud <= config.MAX_CLOUD_OVER_LT:
            results.append(result)

    for index, result in enumerate(candidates, start=1):
        try:
            check_date(result, index, len(candidates))

        except CloudAuthenticationError:
            raise

        except Exception as error:
            failed_dates.append(result)
            notify(
                "clouds_failed",
                date=result["date"],
                error=str(error),
            )

    if failed_dates:
        retry_dates = failed_dates
        failed_dates = []

        for index, result in enumerate(retry_dates, start=1):
            try:
                check_date(
                    result,
                    index,
                    len(retry_dates),
                    retry=True,
                )

            except CloudAuthenticationError:
                raise

            except Exception as error:
                failed_dates.append(result)
                notify(
                    "clouds_failed",
                    date=result["date"],
                    error=str(error),
                )

    notify(
        "search_complete",
        count=len(results),
        failed_count=len(failed_dates),
    )

    return {
        "geometry": geometry,
        "products": products,
        "results": results,
        "failed_dates": failed_dates,
    }
