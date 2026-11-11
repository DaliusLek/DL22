
from product_selection import (
    analyse_products,
    analyse_acquisitions,
    select_minimal_products,
)

from download import prepare_downloads, download_products, DownloadControl
from metadata import save_metadata
from auth import get_download_token


def prepare_date_download(
    products,
    selected,
    geometry,
):
    """
    Analizuoja pasirinktą datą ir paruošia atsisiuntimą.
    Failų dar nesiunčia.
    """

    selected_date = selected["date"]

    analyse_products(
        products,
        selected_date,
        geometry,
    )

    analyse_acquisitions(
        products,
        selected_date,
        geometry,
    )

    selected_products = select_minimal_products(
        products,
        selected_date,
        geometry,
    )

    downloads = prepare_downloads(
        selected_products
    )

    return {
        "date": selected_date,
        "selected": selected,
        "selected_products": selected_products,
        "downloads": downloads,
    }


# def start_date_download(download_plan):
#     """
#     Atsisiunčia paruoštus produktus.
#     """

#     selected_date = download_plan["date"]
#     downloads = download_plan["downloads"]

#     download_token = get_download_token()

#     download_products(
#         downloads,
#         selected_date,
#         download_token,
#     )

def start_date_download(
    download_plan,
    username=None,
    password=None,
    progress_callback=None,
    cancel_control=None,
):
    from auth import get_download_token
    from download import download_products

    selected_date = download_plan["date"]
    downloads = download_plan["downloads"]

    if cancel_control is not None and cancel_control.is_cancelled():
        return {
            "directory": None,
            "total": len(downloads),
            "successful": [],
            "skipped": [],
            "failed": [],
            "complete": False,
            "cancelled": True,
            "deleted": [],
        }

    token = get_download_token(
        username=username,
        password=password,
        progress_callback=(
            lambda message: progress_callback(
                message, {"event": "auth"}
            )
            if progress_callback else None
        ),
    )

    return download_products(
        downloads,
        selected_date,
        token,
        progress_callback=progress_callback,
        cancel_control=cancel_control,
    )


def save_date_metadata(download_plan):
    """
    Išsaugo pasirinktos datos metaduomenis.
    """

    save_metadata(
        download_plan["selected"],
        download_plan["selected_products"],
    )
