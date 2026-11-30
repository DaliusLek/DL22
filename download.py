import os
import requests

# from config import DOWNLOAD_BASE_DIR
import config
from auth import get_download_token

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


# def download_products(
#     downloads,
#     selected_date,
#     token
# ):

#     download_dir = os.path.join(
#         config.DOWNLOAD_BASE_DIR,
#         selected_date
#     )

#     os.makedirs(
#         download_dir,
#         exist_ok=True
#     )

#     session = requests.Session()

#     session.headers.update({
#         "Authorization": f"Bearer {token}",
#         "User-Agent": "Mozilla/5.0",
#         "Accept": "*/*"
#     })

#     print()
#     print("==============================================")
#     print("download starting...")
#     print("==============================================")
#     print(f"Aplankas: {download_dir}")

#     for index, item in enumerate(
#         downloads,
#         start=1
#     ):

#         product_id = item["id"]
#         url = item["url"]

#         file_path = os.path.join(
#             download_dir,
#             f"{product_id}.zip"
#         )

#         part_path = file_path + ".part"

#         if os.path.exists(file_path):

#             print()
#             print(
#                 f"[{index}/{len(downloads)}] "
#                 f"already exists:"
#             )

#             print(
#                 f"  {product_id}"
#             )

#             continue

#         print()
#         print(
#             f"[{index}/{len(downloads)}] "
#             f"downloading:"
#         )

#         print(
#             f"  {product_id}"
#         )

#         try:

#             response = session.get(
#                 url,
#                 stream=True,
#                 timeout=(15, 120),
#                 allow_redirects=True
#             )

#             print(
#                 f"  STATUS: "
#                 f"{response.status_code}"
#             )

#             print(
#                 f"  FINAL URL: "
#                 f"{response.url}"
#             )

#             if response.status_code != 200:

#                 print()
#                 print("  RESPONSE:")

#                 try:
#                     print(
#                         response.text[:1000]
#                     )

#                 except Exception:
#                     print(
#                         "Nepavyko nuskaityti "
#                         "serverio atsakymo."
#                     )

#                 response.raise_for_status()

#             total_size = int(
#                 response.headers.get(
#                     "content-length",
#                     0
#                 )
#             )

#             downloaded = 0

#             if os.path.exists(part_path):
#                 os.remove(part_path)

#             with open(
#                 part_path,
#                 "wb"
#             ) as file:

#                 for chunk in response.iter_content(
#                     chunk_size=1024 * 1024
#                 ):

#                     if not chunk:
#                         continue

#                     file.write(chunk)

#                     downloaded += len(chunk)

#                     downloaded_mb = (
#                         downloaded
#                         / 1024
#                         / 1024
#                     )

#                     if total_size > 0:

#                         percent = (
#                             downloaded
#                             / total_size
#                             * 100
#                         )

#                         total_mb = (
#                             total_size
#                             / 1024
#                             / 1024
#                         )

#                         print(
#                             f"\r  "
#                             f"{percent:6.2f}% | "
#                             f"{downloaded_mb:.1f} MB "
#                             f"/ {total_mb:.1f} MB",
#                             end="",
#                             flush=True
#                         )

#                     else:

#                         print(
#                             f"\r  "
#                             f"{downloaded_mb:.1f} MB",
#                             end="",
#                             flush=True
#                         )

#             print()

#             os.replace(
#                 part_path,
#                 file_path
#             )

#             print("  finished.")

#         except requests.exceptions.ConnectTimeout:

#             print()
#             print(
#                 "  KLAIDA: nepavyko "
#                 "prisijungti prie serverio "
#                 "per 15 s."
#             )

#             if os.path.exists(part_path):
#                 os.remove(part_path)

#         except requests.exceptions.ReadTimeout:

#             print()
#             print(
#                 "  KLAIDA: serveris per ilgai "
#                 "neatsiuntė duomenų."
#             )

#             if os.path.exists(part_path):
#                 os.remove(part_path)

#         except requests.exceptions.HTTPError as error:

#             print()
#             print(
#                 f"  HTTP KLAIDA: {error}"
#             )

#             if os.path.exists(part_path):
#                 os.remove(part_path)

#         except requests.exceptions.ConnectionError as error:

#             print()
#             print(
#                 f"  RYŠIO KLAIDA: {error}"
#             )

#             if os.path.exists(part_path):
#                 os.remove(part_path)

#         except Exception as error:

#             print()
#             print(
#                 f"  NENUMATYTA KLAIDA: "
#                 f"{error}"
#             )

#             if os.path.exists(part_path):
#                 os.remove(part_path)

#     print()
#     print("==============================================")
#     print("download finished..")
#     print("==============================================")
#     print(f"Aplankas: {download_dir}")





# def download_products(
#     downloads,
#     selected_date,
#     token,
#     progress_callback=None,
# ):
#     import os
#     import requests
#     import config

#     def report(message, **details):
#         if details.get("event") != "progress":
#             print(message)

#         if progress_callback:
#             progress_callback(message, details)

#     download_dir = os.path.join(
#         config.DOWNLOAD_BASE_DIR, selected_date
#     )
#     os.makedirs(download_dir, exist_ok=True)

#     session = requests.Session()
#     session.headers.update({
#         "Authorization": f"Bearer {token}",
#         "User-Agent": "Mozilla/5.0",
#         "Accept": "*/*",
#     })

#     successful = []
#     skipped = []
#     failed = []

#     total_products = len(downloads)
#     report(
#         f"Pradedamas atsisiuntimas. Produktų: {total_products}.",
#         event="start",
#         total=total_products,
#         directory=download_dir,
#     )

#     for index, item in enumerate(downloads, start=1):
#         product_id = item["id"]
#         url = item["url"]
#         file_path = os.path.join(download_dir, f"{product_id}.zip")
#         part_path = file_path + ".part"

#         if os.path.isfile(file_path) and os.path.getsize(file_path) > 0:
#             skipped.append(product_id)
#             report(
#                 f"[{index}/{total_products}] Failas jau yra: {product_id}",
#                 event="skipped",
#                 index=index,
#                 total=total_products,
#                 product=product_id,
#             )
#             continue

#         report(
#             f"[{index}/{total_products}] Pradedamas: {product_id}",
#             event="product_start",
#             index=index,
#             total=total_products,
#             product=product_id,
#             percent=0,
#         )

#         try:
#             with session.get(
#                 url,
#                 stream=True,
#                 timeout=(15, 120),
#                 allow_redirects=True,
#             ) as response:
#                 response.raise_for_status()

#                 total_size = int(response.headers.get("content-length", 0))
#                 downloaded = 0

#                 try:
#                     with open(part_path, "wb") as file:
#                         for chunk in response.iter_content(
#                             chunk_size=1024 * 1024
#                         ):
#                             if not chunk:
#                                 continue

#                             file.write(chunk)
#                             downloaded += len(chunk)

#                             percent = (
#                                 min(100, downloaded * 100 / total_size)
#                                 if total_size > 0
#                                 else None
#                             )

#                             report(
#                                 f"{product_id}: "
#                                 f"{downloaded / 1024 / 1024:.1f} MB"
#                                 + (
#                                     f" / {total_size / 1024 / 1024:.1f} MB"
#                                     if total_size > 0 else ""
#                                 ),
#                                 event="progress",
#                                 index=index,
#                                 total=total_products,
#                                 product=product_id,
#                                 downloaded=downloaded,
#                                 total_bytes=total_size,
#                                 percent=percent,
#                             )

#                     if not os.path.isfile(part_path) or os.path.getsize(part_path) == 0:
#                         raise RuntimeError("Gautas tuščias ZIP failas.")

#                     os.replace(part_path, file_path)
#                     successful.append(product_id)

#                     report(
#                         f"[{index}/{total_products}] Baigta: {product_id}",
#                         event="product_complete",
#                         index=index,
#                         total=total_products,
#                         product=product_id,
#                         percent=100,
#                     )

#                 except Exception:
#                     if os.path.exists(part_path):
#                         os.remove(part_path)
#                     raise

#         except Exception as exc:
#             if os.path.exists(part_path):
#                 try:
#                     os.remove(part_path)
#                 except OSError:
#                     pass

#             failed.append({"product": product_id, "error": str(exc)})
#             report(
#                 f"[{index}/{total_products}] KLAIDA: {product_id}: {exc}",
#                 event="product_failed",
#                 index=index,
#                 total=total_products,
#                 product=product_id,
#                 error=str(exc),
#             )

#     session.close()

#     summary = {
#         "directory": download_dir,
#         "total": total_products,
#         "successful": successful,
#         "skipped": skipped,
#         "failed": failed,
#         "complete": len(failed) == 0,
#     }

#     report(
#         f"Atsisiuntimas baigtas. Pavyko: {len(successful)}, "
#         f"jau buvo: {len(skipped)}, nepavyko: {len(failed)}.",
#         event="complete",
#         summary=summary,
#     )

#     return summary

class DownloadControl:
    def __init__(self):
        import threading

        self._event = threading.Event()
        self._lock = threading.Lock()
        self.delete_downloaded = False

    def request_cancel(self, delete_downloaded=False):
        with self._lock:
            self.delete_downloaded = delete_downloaded
            self._event.set()

    def is_cancelled(self):
        return self._event.is_set()

    def should_delete_downloaded(self):
        with self._lock:
            return self._event.is_set() and self.delete_downloaded


def download_products(
    downloads,
    selected_date,
    token,
    progress_callback=None,
    cancel_control=None,
    dataset_dir=None,
):
    import os
    import requests
    import config

    def report(message, **details):
        if details.get("event") != "progress":
            print(message)
        if progress_callback:
            progress_callback(message, details)

    if dataset_dir is None:
        raise ValueError(
            "Nenurodytas duomenų rinkinio katalogas (dataset_dir)."
        )

    download_dir = os.path.abspath(os.fspath(dataset_dir))
    os.makedirs(download_dir, exist_ok=True)

    session = requests.Session()
    session.headers.update({
        "Authorization": f"Bearer {token}",
        "User-Agent": "Mozilla/5.0",
        "Accept": "*/*",
    })

    successful = []
    skipped = []
    failed = []
    deleted = []
    cancelled = False
    total_products = len(downloads)

    def is_cancelled():
        return cancel_control is not None and cancel_control.is_cancelled()

    report(
        f"Pradedamas atsisiuntimas. Produktų: {total_products}.",
        event="start", total=total_products, directory=download_dir,
    )

    try:
        for index, item in enumerate(downloads, start=1):
            if is_cancelled():
                cancelled = True
                break

            product_id = item["id"]
            url = item["url"]
            file_path = os.path.join(download_dir, f"{product_id}.zip")
            part_path = file_path + ".part"

            if os.path.isfile(file_path) and os.path.getsize(file_path) > 0:
                skipped.append(product_id)
                report(
                    f"[{index}/{total_products}] Failas jau yra: {product_id}",
                    event="skipped", index=index, total=total_products,
                    product=product_id,
                )
                continue

            report(
                f"[{index}/{total_products}] Pradedamas: {product_id}",
                event="product_start", index=index, total=total_products,
                product=product_id, percent=0,
            )

            if is_cancelled():
                cancelled = True
                break

            try:
                token = get_download_token()

                session.headers["Authorization"] = f"Bearer {token}"

                response = session.get(
                    url,
                    stream=True,
                    timeout=(15, 120),
                    allow_redirects=True,
                )

                if response.status_code == 401:
                    response.close()

                    report(
                        "Atnaujinama Copernicus sesija...",
                        event="auth",
                    )

                    token = get_download_token(force_refresh=True)

                    session.headers["Authorization"] = f"Bearer {token}"

                    response = session.get(
                        url,
                        stream=True,
                        timeout=(15, 120),
                        allow_redirects=True,
                    )

                with response:
                    response.raise_for_status()
                    total_size = int(response.headers.get("content-length", 0))
                    downloaded = 0

                    try:
                        with open(part_path, "wb") as file:
                            for chunk in response.iter_content(
                                chunk_size=1024 * 1024
                            ):
                                if is_cancelled():
                                    cancelled = True
                                    break

                                if not chunk:
                                    continue

                                file.write(chunk)
                                downloaded += len(chunk)

                                percent = (
                                    min(100, downloaded * 100 / total_size)
                                    if total_size > 0 else None
                                )

                                report(
                                    f"{product_id}: {downloaded / 1024 / 1024:.1f} MB",
                                    event="progress",
                                    index=index,
                                    total=total_products,
                                    product=product_id,
                                    downloaded=downloaded,
                                    total_bytes=total_size,
                                    percent=percent,
                                )

                        if cancelled or is_cancelled():
                            cancelled = True
                            if os.path.exists(part_path):
                                os.remove(part_path)
                            break

                        if not os.path.isfile(part_path) or os.path.getsize(part_path) == 0:
                            raise RuntimeError("Gautas tuščias ZIP failas.")

                        if is_cancelled():
                            cancelled = True

                            if os.path.exists(part_path):
                                os.remove(part_path)

                            break

                        os.replace(part_path, file_path)
                        successful.append(product_id)

                        report(
                            f"[{index}/{total_products}] Baigta: {product_id}",
                            event="product_complete",
                            index=index, total=total_products,
                            product=product_id, percent=100,
                        )

                    except Exception:
                        if os.path.exists(part_path):
                            os.remove(part_path)
                        raise

            except Exception as exc:
                if cancelled:
                    break

                if os.path.exists(part_path):
                    try:
                        os.remove(part_path)
                    except OSError:
                        pass

                failed.append({"product": product_id, "error": str(exc)})
                report(
                    f"[{index}/{total_products}] KLAIDA: {product_id}: {exc}",
                    event="product_failed",
                    index=index, total=total_products,
                    product=product_id, error=str(exc),
                )

    finally:
        session.close()

    if (
        cancelled
        and cancel_control is not None
        and cancel_control.should_delete_downloaded()
    ):
        for product_id in successful:
            file_path = os.path.join(download_dir, f"{product_id}.zip")
            try:
                if os.path.isfile(file_path):
                    os.remove(file_path)
                    deleted.append(product_id)
            except OSError as exc:
                failed.append({"product": product_id, "error": str(exc)})

    summary = {
        "directory": download_dir,
        "total": total_products,
        "successful": successful,
        "skipped": skipped,
        "failed": failed,
        "complete": not cancelled and len(failed) == 0,
        "cancelled": cancelled,
        "deleted": deleted,
    }

    if cancelled:
        report(
            "Atsisiuntimas sustabdytas.",
            event="cancelled",
            summary=summary,
        )
    else:
        report(
            f"Atsisiuntimas baigtas. Pavyko: {len(successful)}, "
            f"jau buvo: {len(skipped)}, nepavyko: {len(failed)}.",
            event="complete",
            summary=summary,
        )

    return summary