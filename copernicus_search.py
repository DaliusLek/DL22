import requests

from config import START_DATE, END_DATE, MAX_CLOUD


def search_products(bbox):

    url = "https://stac.dataspace.copernicus.eu/v1/collections/sentinel-2-l2a/items"

    params = {
        "bbox": ",".join(map(str, bbox)),
        "datetime": f"{START_DATE}T00:00:00Z/{END_DATE}T23:59:59Z",
        "limit": 100,
        "filter-lang": "cql2-text",
        "filter": f"eo:cloud_cover <= {MAX_CLOUD}"
    }

    products = []

    while url:

        response = requests.get(
            url,
            params=params,
            headers={
                "Accept": "application/geo+json",
                "User-Agent": "Mozilla/5.0"
            }
        )

        response.raise_for_status()

        data = response.json()

        products.extend(data["features"])

        next_url = None

        for link in data.get("links", []):
            if link.get("rel") == "next":
                next_url = link.get("href")
                break

        url = next_url
        params = None

    return products