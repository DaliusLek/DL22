import os
import time
import hashlib
import tempfile
import getpass
import requests

from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit, quote
from xml.etree import ElementTree

import rasterio

from auth import get_download_token


PRODUCT_ID = (
    "S2C_MSIL2A_20250403T094051_N0511_R036_"
    "T34UDF_20250403T153816"
)

STAC_URL = (
    "https://stac.dataspace.copernicus.eu/v1/"
    f"collections/sentinel-2-l2a/items/{PRODUCT_ID}"
)

REQUIRED_ASSETS = [
    "product_metadata",
    "B04_10m",
    "B08_10m",
]


def file_hash(path):
    digest = hashlib.sha256()

    with open(path, "rb") as file:
        for chunk in iter(
            lambda: file.read(1024 * 1024), b""
        ):
            digest.update(chunk)

    return digest.hexdigest()


def main():

    response = requests.get(
        STAC_URL,
        timeout=30
    )

    response.raise_for_status()

    assets = response.json()["assets"]

    product_url = assets["Product"]["href"]

    product_base = product_url.removesuffix(
        "/$value"
    )

    root_name = PRODUCT_ID + ".SAFE"

    destination = Path(
        tempfile.mkdtemp(prefix="DL_selective_")
    )

    print(f"Testavimo katalogas: {destination}")

    username = input("Copernicus el. paštas: ")
    password = getpass.getpass("Slaptažodis: ")

    token = get_download_token(
        username=username,
        password=password
    )

    del password

    total_bytes = 0

    started = time.perf_counter()

    with requests.Session() as session:

        session.headers.update({
            "Authorization": f"Bearer {token}",
            "Accept-Encoding": "identity",
        })

        for asset_name in REQUIRED_ASSETS:

            href = assets[asset_name]["href"]

            parts = PurePosixPath(
                urlsplit(href).path
            ).parts

            root_index = parts.index(root_name)

            relative_parts = parts[root_index:]

            nodes = "".join(
                f"/Nodes({quote(part, safe='')})"
                for part in relative_parts
            )

            download_url = (
                product_base + nodes + "/$value"
            )

            output = destination.joinpath(
                *relative_parts
            )

            output.parent.mkdir(
                parents=True,
                exist_ok=True
            )

            temp_output = Path(
                str(output) + ".part"
            )

            print()
            print(f"[START] {asset_name}")

            file_started = time.perf_counter()

            received = 0

            with session.get(
                download_url,
                stream=True,
                timeout=(15, 120),
                allow_redirects=True,
            ) as response:

                print(
                    f"HTTP: {response.status_code}"
                )

                response.raise_for_status()

                expected = int(
                    response.headers.get(
                        "Content-Length", 0
                    )
                )

                with open(temp_output, "wb") as file:

                    for chunk in response.iter_content(
                        chunk_size=1024 * 1024
                    ):
                        if chunk:
                            file.write(chunk)
                            received += len(chunk)

                if received <= 0 or (
                    expected and received != expected
                ):
                    raise RuntimeError(
                        f"Nepilnas failas: {asset_name}"
                    )

            os.replace(temp_output, output)

            elapsed = (
                time.perf_counter() - file_started
            )

            total_bytes += received

            if output.suffix.lower() == ".xml":
                ElementTree.parse(output)

                print("[OK] XML perskaitytas")

            elif output.suffix.lower() == ".jp2":

                with rasterio.open(output) as raster:
                    print(
                        f"[OK] JP2: "
                        f"{raster.width} x {raster.height}"
                    )

                    print(f"CRS: {raster.crs}")

            if os.environ.get("DATASET"):

                original = Path(
                    os.environ["DATASET"]
                ).joinpath(*relative_parts)

                if original.is_file():
                    identical = (
                        file_hash(original)
                        == file_hash(output)
                    )

                    print(
                        f"Sutampa su originalu: "
                        f"{identical}"
                    )

            print(
                f"[OK] {asset_name}: "
                f"{received / 1024**2:.2f} MiB | "
                f"{elapsed:.2f} s"
            )

    total_elapsed = time.perf_counter() - started

    print()
    print("=== GALUTINIS REZULTATAS ===")

    print(
        f"Atsisiųsta: "
        f"{total_bytes / 1024**2:.2f} MiB"
    )

    print(f"Trukmė: {total_elapsed:.2f} s")

    print(f"Katalogas: {destination}")


if __name__ == "__main__":
    main()