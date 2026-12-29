import time
from datetime import datetime, timedelta

import requests
from shapely.geometry import shape, mapping
from shapely.ops import transform
from pyproj import Transformer


STATS_URL = "https://sh.dataspace.copernicus.eu/statistics/v1"

MAX_RETRIES = 4
REQUEST_TIMEOUT = (10, 30)

RETRY_STATUS_CODES = {429, 500, 502, 503, 504}


class CloudCalculationError(Exception):
    """Klaida skaiciuojant Sentinel-2 debesuotuma."""
    pass


class CloudAuthenticationError(CloudCalculationError):
    """Copernicus autentifikacijos klaida."""

    def __init__(self, message, status_code=None):
        super().__init__(message)
        self.status_code = status_code


EVALSCRIPT = """
//VERSION=3

function setup() {
    return {
        input: [{
            bands: ["SCL", "dataMask"]
        }],
        output: [
            {
                id: "cloud",
                bands: 1,
                sampleType: "UINT8"
            },
            {
                id: "dataMask",
                bands: 1
            }
        ]
    }
}

function evaluatePixel(sample) {

    let cloudy = 0;

    if ([3, 7, 8, 9, 10].includes(sample.SCL)) {
        cloudy = 1;
    }

    return {
        cloud: [cloudy],
        dataMask: [sample.dataMask]
    };
}
"""


def prepare_geometry(geometry):
    """
    Transformuoja Lietuvos AOI is EPSG:4326 i EPSG:3035.
    """

    aoi = shape(geometry)

    transformer = Transformer.from_crs(
        "EPSG:4326",
        "EPSG:3035",
        always_xy=True
    )

    aoi_3035 = transform(
        transformer.transform,
        aoi
    )

    return mapping(aoi_3035)


def request_statistics(session, request_body, token, max_attempts):
    """
    Siuncia Statistical API uzklausa su retry mechanizmu.
    """

    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "Accept": "application/json"
    }

    for attempt in range(1, max_attempts + 1):

        try:
            response = session.post(
                STATS_URL,
                json=request_body,
                headers=headers,
                timeout=REQUEST_TIMEOUT
            )

            status = response.status_code

            if status in (401, 403):
                raise CloudAuthenticationError(
                    f"Copernicus autentifikacijos klaida "
                    f"(HTTP {status}). "
                    "Patikrink tokena ir prieigos teises.",
                    status_code=status
                )

            if status in RETRY_STATUS_CODES:

                if attempt == max_attempts:
                    raise CloudCalculationError(
                        f"Statistical API grazino HTTP {status} "
                        f"po {max_attempts} bandymu."
                    )

                wait_time = min(
                    5 * (2 ** (attempt - 1)),
                    60
                )

                print(
                    f"  HTTP {status} "
                    f"(bandymas {attempt}/{max_attempts})"
                )
                print(
                    f"  Kartojam po {wait_time} s..."
                )

                time.sleep(wait_time)
                continue

            response.raise_for_status()

            try:
                return response.json()

            except ValueError as error:
                raise CloudCalculationError(
                    "Statistical API grazino netinkama JSON."
                ) from error

        except (
            requests.exceptions.Timeout,
            requests.exceptions.ConnectionError
        ) as error:

            if attempt == max_attempts:
                raise CloudCalculationError(
                    f"Statistical API rysio klaida po "
                    f"{max_attempts} bandymu: {error}"
                ) from error

            wait_time = min(
                5 * (2 ** (attempt - 1)),
                60
            )

            print(
                f"  Rysio klaida "
                f"(bandymas {attempt}/{max_attempts})"
            )
            print(
                f"  Kartojam po {wait_time} s..."
            )

            time.sleep(wait_time)

        except requests.exceptions.HTTPError as error:
            raise CloudCalculationError(
                f"Statistical API HTTP klaida: {error}"
            ) from error

    raise CloudCalculationError(
        "Nepavyko gauti Statistical API atsakymo."
    )


def calculate_cloud_percentage(
    date,
    geometry_3035,
    token,
    max_attempts=MAX_RETRIES
):
    """
    Apskaiciuoja debesuotuma Lietuvos teritorijoje.
    """

    start = datetime.strptime(date, "%Y-%m-%d")
    end = start + timedelta(days=1)

    request_body = {
        "input": {
            "bounds": {
                "geometry": geometry_3035,
                "properties": {
                    "crs": (
                        "http://www.opengis.net/"
                        "def/crs/EPSG/0/3035"
                    )
                }
            },
            "data": [
                {
                    "type": "sentinel-2-l2a"
                }
            ]
        },

        "aggregation": {
            "timeRange": {
                "from": start.strftime(
                    "%Y-%m-%dT00:00:00Z"
                ),
                "to": end.strftime(
                    "%Y-%m-%dT00:00:00Z"
                )
            },

            "aggregationInterval": {
                "of": "P1D"
            },

            "evalscript": EVALSCRIPT,

            "resx": 500,
            "resy": 500
        }
    }

    with requests.Session() as session:
        data = request_statistics(
            session,
            request_body,
            token,
            max_attempts
        )

    try:
        stats = (
            data["data"][0]
            ["outputs"]["cloud"]
            ["bands"]["B0"]["stats"]
        )

        mean = stats["mean"]

        if mean is None:
            raise ValueError("Tuscia mean reiksme")

        cloud_percentage = float(mean) * 100

        if not 0 <= cloud_percentage <= 100:
            raise ValueError(
                "Debesuotumas nepatenka i 0-100% intervala"
            )

        return cloud_percentage

    except (
        KeyError,
        IndexError,
        TypeError,
        ValueError
    ) as error:

        raise CloudCalculationError(
            f"Nepavyko nuskaityti debesuotumo "
            f"statistikos datai {date}: {error}"
        ) from error
