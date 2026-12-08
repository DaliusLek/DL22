import time
import requests
import config

STAC_URL = 'https://stac.dataspace.copernicus.eu/v1/collections/sentinel-2-l2a/items'
MAX_RETRIES = 5
REQUEST_TIMEOUT = (15, 45)
RETRY_STATUS_CODES = {429, 500, 502, 503, 504}

class CopernicusSearchError(Exception):
    pass

class SearchCancelled(Exception):
    pass

def _check(cancel_event):
    if cancel_event is not None and cancel_event.is_set():
        raise SearchCancelled('Paieška sustabdyta')

def request_with_retry(session, url, params=None, cancel_event=None):
    for attempt in range(1, MAX_RETRIES + 1):
        _check(cancel_event)
        try:
            response = session.get(url, params=params, timeout=REQUEST_TIMEOUT)
            _check(cancel_event)
            if response.status_code in RETRY_STATUS_CODES:
                if attempt == MAX_RETRIES:
                    raise CopernicusSearchError(f'Copernicus API HTTP {response.status_code} po {MAX_RETRIES} bandymų')
                wait = min(5 * (2 ** (attempt - 1)), 60)
                if cancel_event is not None:
                    if cancel_event.wait(wait):
                        raise SearchCancelled('Paieška sustabdyta')
                else:
                    time.sleep(wait)
                continue
            response.raise_for_status()
            return response
        except (requests.exceptions.Timeout, requests.exceptions.ConnectionError) as error:
            _check(cancel_event)
            if attempt == MAX_RETRIES:
                raise CopernicusSearchError(f'Nepavyko prisijungti prie Copernicus: {error}') from error
            wait = min(5 * (2 ** (attempt - 1)), 60)
            if cancel_event is not None:
                if cancel_event.wait(wait):
                    raise SearchCancelled('Paieška sustabdyta')
            else:
                time.sleep(wait)
        except requests.exceptions.HTTPError as error:
            raise CopernicusSearchError(f'Copernicus API HTTP klaida: {error}') from error

def search_products(bbox, progress_callback=None, cancel_event=None, collected_products=None):
    params = {
        'bbox': ','.join(map(str, bbox)),
        'datetime': f'{config.START_DATE}T00:00:00Z/{config.END_DATE}T23:59:59Z',
        'limit': 100,
        'filter-lang': 'cql2-text',
        'filter': f'eo:cloud_cover <= {config.MAX_CLOUD}',
    }
    products = collected_products if collected_products is not None else []
    url = STAC_URL
    page = 0
    with requests.Session() as session:
        session.headers.update({'Accept': 'application/geo+json', 'User-Agent': 'SentinelLTProcessor/1.0'})
        while url:
            _check(cancel_event)
            response = request_with_retry(session, url, params, cancel_event)
            try:
                data = response.json()
            except ValueError as error:
                raise CopernicusSearchError('Copernicus API grąžino netinkamą JSON') from error
            features = data.get('features') if isinstance(data, dict) else None
            if not isinstance(features, list):
                raise CopernicusSearchError('STAC atsakyme nėra produktų sąrašo')
            products.extend(features)
            page += 1
            if progress_callback:
                progress_callback('search_page', page=page, count=len(products))
            next_url = next((link.get('href') for link in data.get('links', []) if link.get('rel') == 'next'), None)
            if next_url and not next_url.startswith('https://stac.dataspace.copernicus.eu/'):
                raise CopernicusSearchError('Netikėta kito STAC puslapio nuoroda')
            url, params = next_url, None
    return products
