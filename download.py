import os
import requests

# from config import DOWNLOAD_BASE_DIR
import config
import time, re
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

def download_with_retry(
    session,
    url,
    part_path,
    product_id,
    index,
    total_products,
    report,
    is_cancelled,
    max_retries=5
):

    for attempt in range(max_retries + 1):

        if is_cancelled():
            return False

        try:

            downloaded = (
                os.path.getsize(part_path)
                if os.path.isfile(part_path)
                else 0
            )

            headers = {
                "Accept-Encoding": "identity"
            }

            if downloaded > 0:
                headers["Range"] = f"bytes={downloaded}-"

            token = get_download_token()

            session.headers["Authorization"] = (
                f"Bearer {token}"
            )

            response = session.get(
                url,
                headers=headers,
                stream=True,
                timeout=(15, 120),
                allow_redirects=True
            )

            if response.status_code == 401:

                response.close()

                token = get_download_token(
                    force_refresh=True
                )

                session.headers["Authorization"] = (
                    f"Bearer {token}"
                )

                response = session.get(
                    url,
                    headers=headers,
                    stream=True,
                    timeout=(15, 120),
                    allow_redirects=True
                )

            with response:

                response.raise_for_status()

                if response.status_code == 206:

                    content_range = response.headers.get(
                        "Content-Range", ""
                    )

                    match = re.fullmatch(
                        r"bytes (\d+)-(\d+)/(\d+)",
                        content_range
                    )

                    if (
                        not match
                        or int(match.group(1)) != downloaded
                    ):
                        raise RuntimeError(
                            "Netinkamas Content-Range atsakymas."
                        )

                    total_size = int(match.group(3))
                    mode = "ab"

                    report(
                        f"[RESUME] Tęsiama nuo "
                        f"{downloaded / 1024 / 1024:.1f} MB.",
                        event="resume"
                    )

                elif response.status_code == 200:

                    if downloaded > 0:

                        report(
                            "[INFO] Serveris nepalaiko "
                            "pratęsimo. Siunčiama iš naujo.",
                            event="restart"
                        )

                    downloaded = 0
                    mode = "wb"

                    total_size = int(
                        response.headers.get(
                            "Content-Length", 0
                        )
                    )

                else:
                    raise RuntimeError(
                        f"Netikėtas HTTP atsakymas: "
                        f"{response.status_code}"
                    )

                with open(part_path, mode) as file:

                    for chunk in response.iter_content(
                        chunk_size=1024 * 1024
                    ):

                        if is_cancelled():
                            return False

                        if not chunk:
                            continue

                        file.write(chunk)

                        downloaded += len(chunk)

                        percent = (
                            min(
                                100,
                                downloaded * 100 / total_size
                            )
                            if total_size > 0
                            else None
                        )

                        report(
                            f"{product_id}: "
                            f"{downloaded / 1024 / 1024:.1f} MB",
                            event="progress",
                            index=index,
                            total=total_products,
                            product=product_id,
                            downloaded=downloaded,
                            total_bytes=total_size,
                            percent=percent
                        )

                if downloaded == 0:
                    raise RuntimeError(
                        "Gautas tuščias failas."
                    )

                if total_size and downloaded != total_size:
                    raise requests.exceptions.ConnectionError(
                        "Gautas ne visas failas."
                    )

                return not is_cancelled()

        except requests.exceptions.RequestException as exc:

            if is_cancelled():
                return False

            if isinstance(
                exc,
                requests.exceptions.HTTPError
            ):
                status = (
                    exc.response.status_code
                    if exc.response is not None
                    else None
                )

                if status not in (
                    408, 429, 500, 502, 503, 504
                ):
                    raise

            if attempt >= max_retries:
                raise

            delay = min(5 * (2 ** attempt), 60)

            report(
                f"[WARNING] Nutrūko ryšys: {exc}",
                event="retry"
            )

            report(
                f"[RETRY] Bandymas "
                f"{attempt + 1}/{max_retries} "
                f"po {delay} sek.",
                event="retry"
            )

            for _ in range(delay * 10):

                if is_cancelled():
                    return False

                time.sleep(0.1)

    return False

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

                completed = download_with_retry(
                    session=session,
                    url=url,
                    part_path=part_path,
                    product_id=product_id,
                    index=index,
                    total_products=total_products,
                    report=report,
                    is_cancelled=is_cancelled
                )

                if not completed or is_cancelled():

                    cancelled = True

                    if (
                        cancel_control is not None
                        and cancel_control.should_delete_downloaded()
                        and os.path.exists(part_path)
                    ):
                        os.remove(part_path)

                    break

                os.replace(part_path, file_path)

                successful.append(product_id)

                report(
                    f"[{index}/{total_products}] "
                    f"Baigta: {product_id}",
                    event="product_complete",
                    index=index,
                    total=total_products,
                    product=product_id,
                    percent=100
                )

            except Exception as exc:

                if is_cancelled():

                    cancelled = True

                    if (
                        cancel_control is not None
                        and cancel_control.should_delete_downloaded()
                        and os.path.exists(part_path)
                    ):
                        os.remove(part_path)

                    break

                failed.append({
                    "product": product_id,
                    "error": str(exc)
                })

                report(
                    f"[{index}/{total_products}] "
                    f"KLAIDA: {product_id}: {exc}",
                    event="product_failed",
                    index=index,
                    total=total_products,
                    product=product_id,
                    error=str(exc)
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