import requests

from datetime import datetime, timedelta

from shapely.geometry import shape, mapping
from shapely.ops import transform
from pyproj import Transformer

import time
import requests
from datetime import datetime, timedelta
from shapely.geometry import shape, mapping
from shapely.ops import transform
from pyproj import Transformer


STATS_URL = "https://sh.dataspace.copernicus.eu/statistics/v1"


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


def calculate_cloud_percentage(
    date,
    geometry_3035,
    token,
    max_attempts=4
):

    start = datetime.strptime(date, "%Y-%m-%d")
    end = start + timedelta(days=1)

    request_body = {
        "input": {
            "bounds": {
                "geometry": geometry_3035,
                "properties": {
                    "crs": "http://www.opengis.net/def/crs/EPSG/0/3035"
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
                "from": start.strftime("%Y-%m-%dT00:00:00Z"),
                "to": end.strftime("%Y-%m-%dT00:00:00Z")
            },

            "aggregationInterval": {
                "of": "P1D"
            },

            "evalscript": EVALSCRIPT,

            "resx": 500,
            "resy": 500
        }
    }

    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "Accept": "application/json"
    }

    for attempt in range(1, max_attempts + 1):

        try:

            response = requests.post(
                STATS_URL,
                json=request_body,
                headers={
                    "Authorization": f"Bearer {token}",
                    "Content-Type": "application/json",
                    "Accept": "application/json"
                },
                timeout=(10, 90)
            )

            response.raise_for_status()

            data = response.json()

            stats = (
                data["data"][0]
                ["outputs"]["cloud"]
                ["bands"]["B0"]["stats"]
            )

            return stats["mean"] * 100

        except (
            requests.exceptions.ConnectTimeout,
            requests.exceptions.ReadTimeout,
            requests.exceptions.ConnectionError
        ) as e:

            print(
                f"  Ryšio klaida "
                f"(bandymas {attempt}/{max_attempts})"
            )

            if attempt == max_attempts:
                raise

            wait_time = 5 * attempt

            print(
                f"  Kartojam po {wait_time} s..."
            )

            time.sleep(wait_time)

        except requests.exceptions.HTTPError as e:

            status = e.response.status_code

            print(
                f"  HTTP {status} "
                f"(bandymas {attempt}/{max_attempts})"
            )

            if status in [429, 500, 502, 503, 504]:

                if attempt == max_attempts:
                    raise

                wait_time = 5 * attempt

                print(
                    f"  Kartojam po {wait_time} s..."
                )

                time.sleep(wait_time)

            else:
                raise

    raise RuntimeError(
        f"Nepavyko apskaičiuoti debesuotumo: {date}"
    )