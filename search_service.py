from aoi import load_aoi, get_bbox
from copernicus_search import search_products, SearchCancelled
from coverage import calculate_coverage
from clouds import prepare_geometry, calculate_cloud_percentage, CloudAuthenticationError
from auth import get_access_token, ApiAuthenticationError
import config

class SearchServiceError(Exception):
    pass

def run_search(progress=None, territory_file=None, cancel_event=None):
    def notify(event, **details):
        if progress is not None:
            progress(event, **details)

    def stopped():
        return cancel_event is not None and cancel_event.is_set()
    min_coverage = config.MIN_COVERAGE
    max_cloud = config.MAX_CLOUD_OVER_LT

    notify('loading_aoi')
    geometry = load_aoi(territory_file)
    bbox = get_bbox(geometry)
    products = []
    results = []
    all_results = []
    failed_dates = []

    def outcome(cancelled=False):
        return {
        'geometry': geometry,
        'products': products,
        'results': results,
        'all_results': all_results,
        'failed_dates': failed_dates,
        'cancelled': cancelled,
        }

    if stopped():
        return outcome(True)

    notify('searching_products')
    try:
        search_products(bbox, progress_callback=notify,
                        cancel_event=cancel_event, collected_products=products)
    except SearchCancelled:
        return outcome(True)

    notify('products_found', count=len(products))
    if stopped() or not products:
        return outcome(stopped())

    notify('calculating_coverage')
    coverage_results = calculate_coverage(products, geometry)
    # candidates = [r for r in coverage_results if r['coverage'] >= config.MIN_COVERAGE]
    candidates = coverage_results
    notify('coverage_calculated', count=len(candidates))
    if stopped() or not candidates:
        return outcome(stopped())

    notify('authenticating')
    get_access_token()
    if stopped():
        return outcome(True)
    notify('preparing_geometry')
    geometry_3035 = prepare_geometry(geometry)

    def check_date(item, index, total, retry=False):
        notify('checking_clouds', date=item['date'], index=index, total=total, retry=retry)
        token = get_access_token()

        try:
            cloud = calculate_cloud_percentage(
                item['date'],
                geometry_3035,
                token
            )

        except CloudAuthenticationError as error:
            if error.status_code != 401:
                raise

            token = get_access_token(force_refresh=True)

            cloud = calculate_cloud_percentage(
                item['date'],
                geometry_3035,
                token
            )
        # item['cloud'] = cloud
        # notify('clouds_calculated', date=item['date'], cloud=cloud)
        # if cloud <= config.MAX_CLOUD_OVER_LT:
        #     results.append(item)
        #     notify('result_found', result=dict(item), count=len(results))
        item['cloud'] = cloud

        all_results.append(dict(item))

        notify(
            'clouds_calculated',
            date=item['date'],
            cloud=cloud,
            result=dict(item)
        )
        if (
            item['coverage'] >= min_coverage
            and cloud <= max_cloud
        ):
            results.append(dict(item))

            notify(
                'result_found',
                result=dict(item),
                count=len(results)
            )

    for index, item in enumerate(candidates, 1):
        if stopped():
            return outcome(True)
        try:
            check_date(item, index, len(candidates))
        except (CloudAuthenticationError, ApiAuthenticationError):
            raise
        except Exception as error:
            failed_dates.append(item)
            notify('clouds_failed', date=item['date'], error=str(error))

    retry_dates = failed_dates
    failed_dates = []
    for index, item in enumerate(retry_dates, 1):
        if stopped():
            failed_dates.extend(retry_dates[index - 1:])
            return outcome(True)
        try:
            check_date(item, index, len(retry_dates), retry=True)
        except (CloudAuthenticationError, ApiAuthenticationError):
            raise
        except Exception as error:
            failed_dates.append(item)
            notify('clouds_failed', date=item['date'], error=str(error))

    notify('search_complete', count=len(results), failed_count=len(failed_dates))
    return outcome(False)
