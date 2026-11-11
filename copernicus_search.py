
import time
import requests

# from config import START_DATE, END_DATE, MAX_CLOUD
import config


STAC_URL = (
    "https://stac.dataspace.copernicus.eu/v1/"
    "collections/sentinel-2-l2a/items"
)

MAX_RETRIES = 5
REQUEST_TIMEOUT = (15, 90)
RETRY_STATUS_CODES = {429, 500, 502, 503, 504}


class CopernicusSearchError(Exception):
    """Klaida vykdant Sentinel-2 produktu paieska."""
    pass


def request_with_retry(session, url, params=None):
    """
    Atlieka HTTP uzklausa su pakartotiniais bandymais.
    """

    for attempt in range(1, MAX_RETRIES + 1):

        try:
            response = session.get(
                url,
                params=params,
                timeout=REQUEST_TIMEOUT
            )

            if response.status_code in RETRY_STATUS_CODES:

                if attempt == MAX_RETRIES:
                    raise CopernicusSearchError(
                        f"Copernicus API grazino HTTP "
                        f"{response.status_code} po "
                        f"{MAX_RETRIES} bandymu."
                    )

                wait_time = min(5 * (2 ** (attempt - 1)), 60)

                print(
                    f"\nCopernicus API klaida: "
                    f"HTTP {response.status_code}"
                )
                print(
                    f"Pakartotinis bandymas "
                    f"{attempt + 1}/{MAX_RETRIES} "
                    f"po {wait_time} sek..."
                )

                time.sleep(wait_time)
                continue

            response.raise_for_status()

            return response

        except (requests.exceptions.Timeout,
                requests.exceptions.ConnectionError) as error:

            if attempt == MAX_RETRIES:
                raise CopernicusSearchError(
                    f"Nepavyko prisijungti prie Copernicus "
                    f"API po {MAX_RETRIES} bandymu: {error}"
                ) from error

            wait_time = min(5 * (2 ** (attempt - 1)), 60)

            print(f"\nRysio klaida: {error}")
            print(
                f"Pakartotinis bandymas "
                f"{attempt + 1}/{MAX_RETRIES} "
                f"po {wait_time} sek..."
            )

            time.sleep(wait_time)

        except requests.exceptions.HTTPError as error:
            raise CopernicusSearchError(
                f"Copernicus API HTTP klaida: {error}"
            ) from error


def search_products(bbox, progress_callback=None):

    params = {
        "bbox": ",".join(map(str, bbox)),
        "datetime": (
            f"{config.START_DATE}T00:00:00Z/"
            f"{config.END_DATE}T23:59:59Z"
        ),
        "limit": 100,
        "filter-lang": "cql2-text",
        "filter": f"eo:cloud_cover <= {config.MAX_CLOUD}"
    }

    

    products = []
    url = STAC_URL
    page_number = 0

    with requests.Session() as session:

        session.headers.update({
            "Accept": "application/geo+json",
            "User-Agent": "SentinelLTProcessor/1.0"
        })

        while url:

            response = request_with_retry(
                session,
                url,
                params=params
            )

            try:
                data = response.json()
            except ValueError as error:
                raise CopernicusSearchError(
                    "Copernicus API grazino netinkama JSON atsakyma."
                ) from error

            if not isinstance(data, dict):
                raise CopernicusSearchError(
                    "Netinkamas STAC atsakymo formatas."
                )

            features = data.get("features")

            if not isinstance(features, list):
                raise CopernicusSearchError(
                    "STAC atsakyme nerastas produktu sarasas."
                )

            products.extend(features)
            page_number += 1

            print(
                f"\rPuslapis: {page_number} | "
                f"Rasta produktu: {len(products)}",
                end="",
                flush=True
            )

            if progress_callback is not None:
                progress_callback(
                    "search_page",
                    page=page_number,
                    count=len(products)
                )

            next_url = None

            for link in data.get("links", []):
                if link.get("rel") == "next":
                    next_url = link.get("href")
                    break

            if next_url and not next_url.startswith(
                "https://stac.dataspace.copernicus.eu/"
            ):
                raise CopernicusSearchError(
                    "STAC API grazino netiketa kito puslapio nuoroda."
                )

            url = next_url
            params = None

    print("\nPaieska baigta.")

    return products
