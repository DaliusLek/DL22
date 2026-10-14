import os
import requests

# from config import DOWNLOAD_BASE_DIR
import config


def prepare_downloads(selected_products):

    downloads = []

    for product in selected_products:

        product_id = product["id"]
        assets = product.get("assets", {})

        product_asset = assets.get("Product")

        if product_asset is None:
            print(f"Nerastas ZIP asset: {product_id}")
            continue

        url = product_asset.get("href")

        if not url:
            print(f"Nerasta download nuoroda: {product_id}")
            continue

        downloads.append({
            "id": product_id,
            "url": url
        })

    return downloads


def print_download_plan(downloads, selected_date):

    print()
    print("==============================================")
    print("DOWNLOAD PLANAS")
    print("==============================================")
    print(f"Data: {selected_date}")
    print(f"Produktų: {len(downloads)}")
    print()

    for index, item in enumerate(downloads, start=1):

        print(
            f"[{index}/{len(downloads)}] "
            f"{item['id']}"
        )

    print()


def confirm_download():

    while True:

        answer = input(
            "Pradėti atsisiuntimą? (y/n): "
        ).strip().lower()

        if answer in [
            "y",
            "yes",
            "taip",
            "t"
        ]:
            return True

        if answer in [
            "n",
            "no",
            "ne"
        ]:
            return False

        print("Įvesk y arba n.")


def download_products(
    downloads,
    selected_date,
    token
):

    download_dir = os.path.join(
        config.DOWNLOAD_BASE_DIR,
        selected_date
    )

    os.makedirs(
        download_dir,
        exist_ok=True
    )

    session = requests.Session()

    session.headers.update({
        "Authorization": f"Bearer {token}",
        "User-Agent": "Mozilla/5.0",
        "Accept": "*/*"
    })

    print()
    print("==============================================")
    print("download starting...")
    print("==============================================")
    print(f"Aplankas: {download_dir}")

    for index, item in enumerate(
        downloads,
        start=1
    ):

        product_id = item["id"]
        url = item["url"]

        file_path = os.path.join(
            download_dir,
            f"{product_id}.zip"
        )

        part_path = file_path + ".part"

        if os.path.exists(file_path):

            print()
            print(
                f"[{index}/{len(downloads)}] "
                f"already exists:"
            )

            print(
                f"  {product_id}"
            )

            continue

        print()
        print(
            f"[{index}/{len(downloads)}] "
            f"downloading:"
        )

        print(
            f"  {product_id}"
        )

        try:

            response = session.get(
                url,
                stream=True,
                timeout=(15, 120),
                allow_redirects=True
            )

            print(
                f"  STATUS: "
                f"{response.status_code}"
            )

            print(
                f"  FINAL URL: "
                f"{response.url}"
            )

            if response.status_code != 200:

                print()
                print("  RESPONSE:")

                try:
                    print(
                        response.text[:1000]
                    )

                except Exception:
                    print(
                        "Nepavyko nuskaityti "
                        "serverio atsakymo."
                    )

                response.raise_for_status()

            total_size = int(
                response.headers.get(
                    "content-length",
                    0
                )
            )

            downloaded = 0

            if os.path.exists(part_path):
                os.remove(part_path)

            with open(
                part_path,
                "wb"
            ) as file:

                for chunk in response.iter_content(
                    chunk_size=1024 * 1024
                ):

                    if not chunk:
                        continue

                    file.write(chunk)

                    downloaded += len(chunk)

                    downloaded_mb = (
                        downloaded
                        / 1024
                        / 1024
                    )

                    if total_size > 0:

                        percent = (
                            downloaded
                            / total_size
                            * 100
                        )

                        total_mb = (
                            total_size
                            / 1024
                            / 1024
                        )

                        print(
                            f"\r  "
                            f"{percent:6.2f}% | "
                            f"{downloaded_mb:.1f} MB "
                            f"/ {total_mb:.1f} MB",
                            end="",
                            flush=True
                        )

                    else:

                        print(
                            f"\r  "
                            f"{downloaded_mb:.1f} MB",
                            end="",
                            flush=True
                        )

            print()

            os.replace(
                part_path,
                file_path
            )

            print("  finished.")

        except requests.exceptions.ConnectTimeout:

            print()
            print(
                "  KLAIDA: nepavyko "
                "prisijungti prie serverio "
                "per 15 s."
            )

            if os.path.exists(part_path):
                os.remove(part_path)

        except requests.exceptions.ReadTimeout:

            print()
            print(
                "  KLAIDA: serveris per ilgai "
                "neatsiuntė duomenų."
            )

            if os.path.exists(part_path):
                os.remove(part_path)

        except requests.exceptions.HTTPError as error:

            print()
            print(
                f"  HTTP KLAIDA: {error}"
            )

            if os.path.exists(part_path):
                os.remove(part_path)

        except requests.exceptions.ConnectionError as error:

            print()
            print(
                f"  RYŠIO KLAIDA: {error}"
            )

            if os.path.exists(part_path):
                os.remove(part_path)

        except Exception as error:

            print()
            print(
                f"  NENUMATYTA KLAIDA: "
                f"{error}"
            )

            if os.path.exists(part_path):
                os.remove(part_path)

    print()
    print("==============================================")
    print("download finished..")
    print("==============================================")
    print(f"Aplankas: {download_dir}")