import os
import threading

from product_selection import (
    analyse_products,
    analyse_acquisitions,
    select_minimal_products,
)

from download import prepare_downloads, download_products, DownloadControl
from metadata import save_metadata, set_download_timestamp
from auth import get_download_token

territory_registry_lock = threading.RLock()


def prepare_date_download(
    products,
    selected,
    geometry,
    territory_name="Teritorija",
    data_directory=None,
):
    """
    Analizuoja pasirinktą datą ir paruošia atsisiuntimą.
    Failų dar nesiunčia.
    """

    selected_date = selected["date"]

    from dataset_paths import (
        geometry_id,
        get_dataset_dir,
        get_dataset_id,
        find_territory_name,
        save_territory_name,
    )
    import config

    territory_hash = geometry_id(geometry)

    if data_directory is None:
        data_directory = config.DOWNLOAD_BASE_DIR

    if not data_directory or not str(data_directory).strip():
        raise ValueError(
            "Nepasirinktas duomenų saugojimo katalogas."
        )

    data_directory = os.path.abspath(data_directory)

    with territory_registry_lock:

        territory_name = (
            find_territory_name(
                data_directory,
                territory_hash
            )
            or str(territory_name).strip()
            or "Teritorija"
        )

        dataset_dir = get_dataset_dir(
            data_directory,
            selected_date,
            territory_name,
            territory_hash
        )

        save_territory_name(
            data_directory,
            territory_hash,
            territory_name
        )

    dataset_id = get_dataset_id(
        selected_date,
        territory_hash
    )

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

    if not downloads or len(downloads) != len(selected_products):
        raise RuntimeError(
            "Ne visiems pasirinktiems produktams "
            "rastos atsisiuntimo nuorodos."
        )

    return {
        "date": selected_date,
        "selected": selected,
        "selected_products": selected_products,
        "downloads": downloads,
        "dataset_id": dataset_id,
        "dataset_dir": str(dataset_dir),
        "geometry_hash": territory_hash,
        "geometry": geometry,
        "territory_name": territory_name,
    }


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

    from dataset_paths import save_dataset_aoi

    dataset_dir = download_plan["dataset_dir"]
    geometry = download_plan["geometry"]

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

    aoi_path = save_dataset_aoi(
        dataset_dir,
        geometry
    )

    print(f"Duomenų rinkinys: {download_plan['dataset_id']}")
    print(f"Teritorijos kopija: {aoi_path}")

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

    summary = download_products(
        downloads,
        selected_date,
        token,
        progress_callback=progress_callback,
        cancel_control=cancel_control,
        dataset_dir=download_plan["dataset_dir"],
    )

    if (
        summary.get("complete")
        and summary.get("successful")
        and len(downloads) == len(download_plan["selected_products"])
    ):
        set_download_timestamp(
            download_plan["dataset_dir"]
        )

    return summary



def save_date_metadata(download_plan):
    save_metadata(
        selected=download_plan["selected"],
        selected_products=download_plan["selected_products"],
        dataset_dir=download_plan["dataset_dir"],
        dataset_id=download_plan["dataset_id"],
        geometry_hash=download_plan["geometry_hash"],
        territory_name=download_plan["territory_name"],
    )
