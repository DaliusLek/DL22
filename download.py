import os
import requests
import config
import time, re
import threading
from concurrent.futures import ThreadPoolExecutor
from auth import get_download_token

MAX_PRODUCTS_PER_JOB = 2
MAX_PARALLEL_PRODUCTS = 3

_DOWNLOAD_SLOTS = threading.BoundedSemaphore(
    MAX_PARALLEL_PRODUCTS
)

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

def _send_download_request(session, url, headers, token):
    """Send a streaming request with the supplied access token."""
    session.headers["Authorization"] = f"Bearer {token}"
    return session.get(
        url,
        headers=headers,
        stream=True,
        timeout=(15, 120),
        allow_redirects=True,
    )


def _get_download_response(session, url, downloaded):
    """Request the remaining bytes and refresh an expired token once."""
    headers = {"Accept-Encoding": "identity"}
    if downloaded > 0:
        headers["Range"] = f"bytes={downloaded}-"

    response = _send_download_request(
        session, url, headers, get_download_token()
    )
    if response.status_code == 401:
        response.close()
        response = _send_download_request(
            session, url, headers, get_download_token(force_refresh=True)
        )
    return response


def _response_details(response, downloaded, report):
    """Determine the file mode, starting offset and expected file size."""
    if response.status_code == 206:
        content_range = response.headers.get("Content-Range", "")
        match = re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)", content_range)
        if not match or int(match.group(1)) != downloaded:
            raise RuntimeError("Netinkamas Content-Range atsakymas.")

        total_size = int(match.group(3))
        report(
            f"[RESUME] Tęsiama nuo {downloaded / 1024 / 1024:.1f} MB.",
            event="resume",
        )
        return "ab", downloaded, total_size

    if response.status_code == 200:
        if downloaded > 0:
            report(
                "[INFO] Serveris nepalaiko pratęsimo. Siunčiama iš naujo.",
                event="restart",
            )
        return "wb", 0, int(response.headers.get("Content-Length", 0))

    raise RuntimeError(f"Netikėtas HTTP atsakymas: {response.status_code}")


def _check_download_size(downloaded, total_size):
    """Reject empty or incomplete downloads."""
    if downloaded == 0:
        raise RuntimeError("Gautas tuščias failas.")
    if total_size and downloaded != total_size:
        raise requests.exceptions.ConnectionError("Gautas ne visas failas.")


# def _report_progress(report, product_id, index, total_products,
#                      downloaded, total_size):
#     """Report the current download progress using the existing event format."""
#     percent = min(100, downloaded * 100 / total_size) if total_size > 0 else None
#     report(
#         f"{product_id}: {downloaded / 1024 / 1024:.1f} MB",
#         event="progress",
#         index=index,
#         total=total_products,
#         product=product_id,
#         downloaded=downloaded,
#         total_bytes=total_size,
#         percent=percent,
#     )

def _report_progress(
    report,
    product_id,
    index,
    total_products,
    downloaded,
    total_size,
    chunk_bytes=0,
):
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
        chunk_bytes=chunk_bytes,
    )


def _write_download_response(response, part_path, downloaded, product_id,
                             index, total_products, report, is_cancelled):
    """Write streamed data and preserve cancellation and progress behavior."""
    response.raise_for_status()
    mode, downloaded, total_size = _response_details(response, downloaded, report)

    with open(part_path, mode) as file:
        for chunk in response.iter_content(chunk_size=1024 * 1024):
            if is_cancelled():
                return False
            if not chunk:
                continue
            file.write(chunk)
            downloaded += len(chunk)
            # _report_progress(
            #     report, product_id, index, total_products, downloaded, total_size
            # )
            _report_progress(
                report,
                product_id,
                index,
                total_products,
                downloaded,
                total_size,
                chunk_bytes=len(chunk),
            )

    _check_download_size(downloaded, total_size)
    return not is_cancelled()


def _is_retryable_error(error):
    """Retry request errors except non-transient HTTP errors."""
    if not isinstance(error, requests.exceptions.HTTPError):
        return True
    status = error.response.status_code if error.response is not None else None
    return status in (408, 429, 500, 502, 503, 504)


def _wait_for_retry(error, attempt, max_retries, report, is_cancelled):
    """Wait using the existing backoff while allowing cancellation."""
    delay = min(5 * (2 ** attempt), 60)
    report(f"[WARNING] Nutrūko ryšys: {error}", event="retry")
    report(
        f"[RETRY] Bandymas {attempt + 1}/{max_retries} po {delay} sek.",
        event="retry",
    )
    for _ in range(delay * 10):
        if is_cancelled():
            return False
        time.sleep(0.1)
    return True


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
    """Download a product, retrying transient failures without changing its API."""
    for attempt in range(max_retries + 1):
        if is_cancelled():
            return False

        try:
            downloaded = os.path.getsize(part_path) if os.path.isfile(part_path) else 0
            response = _get_download_response(session, url, downloaded)
            with response:
                return _write_download_response(
                    response, part_path, downloaded, product_id,
                    index, total_products, report, is_cancelled,
                )
        except requests.exceptions.RequestException as exc:
            if is_cancelled():
                return False
            if not _is_retryable_error(exc) or attempt >= max_retries:
                raise
            if not _wait_for_retry(exc, attempt, max_retries, report, is_cancelled):
                return False

    return False


# def download_products(
#     downloads,
#     selected_date,
#     token,
#     progress_callback=None,
#     cancel_control=None,
#     dataset_dir=None,
# ):
#     import os
#     import requests
#     import config

#     # def report(message, **details):
#     #     if details.get("event") != "progress":
#     #         print(message)
#     #     if progress_callback:
#     #         progress_callback(message, details)

#     job_started = time.perf_counter()
#     received_bytes = 0

#     def report(message, **details):
#         nonlocal received_bytes

#         if details.get("event") == "progress":
#             received_bytes += details.get("chunk_bytes", 0)
#         else:
#             print(message)

#         if progress_callback:
#             progress_callback(message, details)

#     if dataset_dir is None:
#         raise ValueError(
#             "Nenurodytas duomenų rinkinio katalogas (dataset_dir)."
#         )

#     download_dir = os.path.abspath(os.fspath(dataset_dir))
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
#     deleted = []
#     cancelled = False
#     total_products = len(downloads)

#     def is_cancelled():
#         return cancel_control is not None and cancel_control.is_cancelled()

#     report(
#         f"Pradedamas atsisiuntimas. Produktų: {total_products}.",
#         event="start", total=total_products, directory=download_dir,
#     )

#     try:
#         for index, item in enumerate(downloads, start=1):
#             if is_cancelled():
#                 cancelled = True
#                 break

#             product_id = item["id"]
#             url = item["url"]
#             file_path = os.path.join(download_dir, f"{product_id}.zip")
#             part_path = file_path + ".part"

#             if os.path.isfile(file_path) and os.path.getsize(file_path) > 0:
#                 skipped.append(product_id)
#                 report(
#                     f"[{index}/{total_products}] Failas jau yra: {product_id}",
#                     event="skipped", index=index, total=total_products,
#                     product=product_id,
#                 )
#                 continue

#             report(
#                 f"[{index}/{total_products}] Pradedamas: {product_id}",
#                 event="product_start", index=index, total=total_products,
#                 product=product_id, percent=0,
#             )

#             if is_cancelled():
#                 cancelled = True
#                 break

#             product_started = time.perf_counter()
#             product_start_bytes = received_bytes

#             try:

#                 completed = download_with_retry(
#                     session=session,
#                     url=url,
#                     part_path=part_path,
#                     product_id=product_id,
#                     index=index,
#                     total_products=total_products,
#                     report=report,
#                     is_cancelled=is_cancelled
#                 )

#                 if not completed or is_cancelled():

#                     cancelled = True

#                     if (
#                         cancel_control is not None
#                         and cancel_control.should_delete_downloaded()
#                         and os.path.exists(part_path)
#                     ):
#                         os.remove(part_path)

#                     break

#                 os.replace(part_path, file_path)

#                 successful.append(product_id)
#                 elapsed = time.perf_counter() - product_started

#                 received_mib = (
#                     received_bytes - product_start_bytes
#                 ) / 1024**2

#                 speed = received_mib / max(elapsed, 0.001)

#                 report(
#                     f"[{index}/{total_products}] "
#                     f"Baigta: {product_id} | "
#                     f"Gauta: {received_mib:.2f} MiB | "
#                     f"Trukmė: {elapsed:.2f} s | "
#                     f"Vid. greitis: {speed:.2f} MiB/s",
#                     event="product_complete",
#                     index=index,
#                     total=total_products,
#                     product=product_id,
#                     percent=100
#                 )

#             except Exception as exc:

#                 if is_cancelled():

#                     cancelled = True

#                     if (
#                         cancel_control is not None
#                         and cancel_control.should_delete_downloaded()
#                         and os.path.exists(part_path)
#                     ):
#                         os.remove(part_path)

#                     break

#                 failed.append({
#                     "product": product_id,
#                     "error": str(exc)
#                 })

#                 report(
#                     f"[{index}/{total_products}] "
#                     f"KLAIDA: {product_id}: {exc}",
#                     event="product_failed",
#                     index=index,
#                     total=total_products,
#                     product=product_id,
#                     error=str(exc)
#                 )

#     finally:
#         session.close()

#     if (
#         cancelled
#         and cancel_control is not None
#         and cancel_control.should_delete_downloaded()
#     ):
#         for product_id in successful:
#             file_path = os.path.join(download_dir, f"{product_id}.zip")
#             try:
#                 if os.path.isfile(file_path):
#                     os.remove(file_path)
#                     deleted.append(product_id)
#             except OSError as exc:
#                 failed.append({"product": product_id, "error": str(exc)})


#     elapsed_seconds = time.perf_counter() - job_started
#     received_mib = received_bytes / 1024**2

#     average_speed = (
#         received_mib / max(elapsed_seconds, 0.001)
#     )

#     report(
#         f"[PERF] Bendra atsisiuntimo trukmė: "
#         f"{elapsed_seconds:.2f} s",
#         event="performance",
#     )

#     report(
#         f"[PERF] Gauta duomenų: {received_mib:.2f} MiB",
#         event="performance",
#     )

#     report(
#         f"[PERF] Vidutinis greitis: "
#         f"{average_speed:.2f} MiB/s",
#         event="performance",
#     )

#     summary = {
#         "directory": download_dir,
#         "total": total_products,
#         "successful": successful,
#         "skipped": skipped,
#         "failed": failed,
#         "complete": not cancelled and len(failed) == 0,
#         "cancelled": cancelled,
#         "deleted": deleted,
#         "elapsed_seconds": elapsed_seconds,
#         "received_bytes": received_bytes,
#         "average_mib_per_second": average_speed,
#     }

#     if cancelled:
#         report(
#             "Atsisiuntimas sustabdytas.",
#             event="cancelled",
#             summary=summary,
#         )
#     else:
#         report(
#             f"Atsisiuntimas baigtas. Pavyko: {len(successful)}, "
#             f"jau buvo: {len(skipped)}, nepavyko: {len(failed)}.",
#             event="complete",
#             summary=summary,
#         )

#     return summary

def download_products(
    downloads,
    selected_date,
    token,
    progress_callback=None,
    cancel_control=None,
    dataset_dir=None,
):
    if dataset_dir is None:
        raise ValueError(
            "Nenurodytas duomenų rinkinio katalogas."
        )

    if len({item["id"] for item in downloads}) != len(downloads):
        raise ValueError(
            "Atsisiuntimo plane yra pasikartojančių produktų."
        )

    download_dir = os.path.abspath(os.fspath(dataset_dir))
    os.makedirs(download_dir, exist_ok=True)

    job_started = time.perf_counter()
    received_bytes = 0

    report_lock = threading.Lock()
    total_products = len(downloads)

    def report(message, **details):
        nonlocal received_bytes

        with report_lock:
            if details.get("event") == "progress":
                received_bytes += details.get("chunk_bytes", 0)
            else:
                print(message)

            if progress_callback:
                progress_callback(message, details)

    def is_cancelled():
        return (
            cancel_control is not None
            and cancel_control.is_cancelled()
        )

    def transfer(entry):
        index, item = entry

        product_id = item["id"]

        file_path = os.path.join(
            download_dir, f"{product_id}.zip"
        )

        part_path = file_path + ".part"

        slot_acquired = False
        started = False
        product_bytes = 0

        def product_report(message, **details):
            nonlocal product_bytes

            if details.get("event") == "progress":
                product_bytes += details.get("chunk_bytes", 0)

            details.setdefault("index", index)
            details.setdefault("total", total_products)
            details.setdefault("product", product_id)

            report(message, **details)

        def cancel_product():
            error = None

            if (
                started
                and cancel_control is not None
                and cancel_control.should_delete_downloaded()
            ):
                try:
                    if os.path.isfile(part_path):
                        os.remove(part_path)
                except OSError as exc:
                    error = str(exc)

            return "cancelled", product_id, error

        try:
            if is_cancelled():
                return cancel_product()

            if (
                os.path.isfile(file_path)
                and os.path.getsize(file_path) > 0
            ):
                product_report(
                    f"[{index}/{total_products}] "
                    f"Failas jau yra: {product_id}",
                    event="skipped",
                )

                return "skipped", product_id, None

            # Laukiama laisvos atsisiuntimo vietos.
            while not is_cancelled():
                if _DOWNLOAD_SLOTS.acquire(timeout=0.2):
                    slot_acquired = True
                    break

            if not slot_acquired or is_cancelled():
                return cancel_product()

            product_started = time.perf_counter()
            started = True

            product_report(
                f"[{index}/{total_products}] "
                f"Pradedamas: {product_id}",
                event="product_start",
                percent=0,
            )

            # Kiekvienas produktas turi atskirą HTTP sesiją.
            with requests.Session() as session:
                session.headers.update({
                    "Authorization": f"Bearer {token}",
                    "User-Agent": "Mozilla/5.0",
                    "Accept": "*/*",
                })

                completed = download_with_retry(
                    session=session,
                    url=item["url"],
                    part_path=part_path,
                    product_id=product_id,
                    index=index,
                    total_products=total_products,
                    report=product_report,
                    is_cancelled=is_cancelled,
                )

            if is_cancelled():
                return cancel_product()

            if not completed:
                raise RuntimeError(
                    "Atsisiuntimas neužbaigtas."
                )

            os.replace(part_path, file_path)

            elapsed = time.perf_counter() - product_started
            mib = product_bytes / 1024**2
            speed = mib / max(elapsed, 0.001)

            product_report(
                f"[{index}/{total_products}] "
                f"Baigta: {product_id} | "
                f"Gauta: {mib:.2f} MiB | "
                f"Trukmė: {elapsed:.2f} s | "
                f"Vid. greitis: {speed:.2f} MiB/s",
                event="product_complete",
                percent=100,
            )

            return "successful", product_id, None

        except Exception as exc:
            if is_cancelled():
                return cancel_product()

            product_report(
                f"[{index}/{total_products}] "
                f"KLAIDA: {product_id}: {exc}",
                event="product_failed",
                error=str(exc),
            )

            return "failed", product_id, str(exc)

        finally:
            if slot_acquired:
                _DOWNLOAD_SLOTS.release()

    successful = []
    skipped = []
    failed = []
    deleted = []

    cancelled = False

    report(
        f"Pradedamas atsisiuntimas. "
        f"Produktų: {total_products}.",
        event="start",
        total=total_products,
        directory=download_dir,
    )

    # Lygiagretus produktų atsisiuntimas.
    with ThreadPoolExecutor(
        max_workers=MAX_PRODUCTS_PER_JOB
    ) as executor:

        results = executor.map(
            transfer,
            enumerate(downloads, start=1)
        )

        for status, product_id, error in results:
            if status == "successful":
                successful.append(product_id)

            elif status == "skipped":
                skipped.append(product_id)

            elif status == "cancelled":
                cancelled = True

            if error is not None:
                failed.append({
                    "product": product_id,
                    "error": error,
                })

    cancelled = cancelled or is_cancelled()

    # Ištrinami tik šio darbo metu atsisiųsti produktai.
    if (
        cancelled
        and cancel_control is not None
        and cancel_control.should_delete_downloaded()
    ):
        for product_id in successful:
            try:
                os.remove(
                    os.path.join(
                        download_dir,
                        f"{product_id}.zip"
                    )
                )

                deleted.append(product_id)

            except OSError as exc:
                failed.append({
                    "product": product_id,
                    "error": str(exc),
                })

    elapsed_seconds = time.perf_counter() - job_started

    received_mib = received_bytes / 1024**2

    average_speed = (
        received_mib / max(elapsed_seconds, 0.001)
    )

    report(
        f"[PERF] Bendra atsisiuntimo trukmė: "
        f"{elapsed_seconds:.2f} s",
        event="performance",
    )

    report(
        f"[PERF] Gauta duomenų: {received_mib:.2f} MiB",
        event="performance",
    )

    report(
        f"[PERF] Vidutinis greitis: "
        f"{average_speed:.2f} MiB/s",
        event="performance",
    )

    summary = {
        "directory": download_dir,
        "total": total_products,
        "successful": successful,
        "skipped": skipped,
        "failed": failed,
        "complete": (
            not cancelled
            and not failed
            and len(successful) + len(skipped) == total_products
        ),
        "cancelled": cancelled,
        "deleted": deleted,
        "elapsed_seconds": elapsed_seconds,
        "received_bytes": received_bytes,
        "average_mib_per_second": average_speed,
    }

    if cancelled:
        report(
            "Atsisiuntimas sustabdytas.",
            event="cancelled",
            summary=summary,
        )
    else:
        report(
            f"Atsisiuntimas baigtas. "
            f"Pavyko: {len(successful)}, "
            f"jau buvo: {len(skipped)}, "
            f"nepavyko: {len(failed)}.",
            event="complete",
            summary=summary,
        )

    return summary