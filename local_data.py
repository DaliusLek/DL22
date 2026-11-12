import os
import json

# from config import DOWNLOAD_BASE_DIR
import config


EXPECTED_RASTERS = [
    "B01_60m_LT.tif",

    "B02_10m_LT.tif",
    "B03_10m_LT.tif",
    "B04_10m_LT.tif",

    "B05_20m_LT.tif",
    "B06_20m_LT.tif",
    "B07_20m_LT.tif",

    "B08_10m_LT.tif",
    "B8A_20m_LT.tif",

    "B09_60m_LT.tif",

    "B11_20m_LT.tif",
    "B12_20m_LT.tif",

    "SCL_20m_LT.tif",
    "TCI_10m_LT.tif",

    "AOT_10m_LT.tif",
    "WVP_10m_LT.tif"
]


def count_zip_files(date_dir):

    return len([
        file
        for file in os.listdir(date_dir)

        if os.path.isfile(
            os.path.join(date_dir, file)
        )

        and file.lower().endswith(".zip")
    ])


def count_safe_folders(date_dir):

    return len([
        folder
        for folder in os.listdir(date_dir)

        if os.path.isdir(
            os.path.join(date_dir, folder)
        )

        and folder.endswith(".SAFE")
    ])


def count_processed_rasters(date_dir):

    processed_dir = os.path.join(
        date_dir,
        "processed"
    )

    if not os.path.exists(processed_dir):
        return 0

    count = 0

    for filename in EXPECTED_RASTERS:

        file_path = os.path.join(
            processed_dir,
            filename
        )

        if (
            os.path.isfile(file_path)
            and os.path.getsize(file_path) > 0
        ):
            count += 1

    return count


def get_downloaded_dates():

    dates = []

    if not os.path.exists(
        config.DOWNLOAD_BASE_DIR
    ):
        return dates

    for folder_name in os.listdir(
        config.DOWNLOAD_BASE_DIR
    ):

        folder_path = os.path.join(
            config.DOWNLOAD_BASE_DIR,
            folder_name
        )

        if not os.path.isdir(
            folder_path
        ):
            continue

        metadata_path = os.path.join(
            folder_path,
            "metadata.json"
        )

        if not os.path.exists(
            metadata_path
        ):
            continue

        try:

            with open(
                metadata_path,
                "r",
                encoding="utf-8"
            ) as file:

                metadata = json.load(
                    file
                )

        except Exception as error:

            print(
                f"Nepavyko nuskaityti "
                f"{metadata_path}: {error}"
            )

            continue

        zip_count = count_zip_files(
            folder_path
        )

        safe_count = count_safe_folders(
            folder_path
        )

        processed_count = count_processed_rasters(
            folder_path
        )

        selected_products = metadata.get(
            "selected_products",
            0
        )

        validation_complete = metadata.get("validated", False)
        cleanup_complete = metadata.get("cleanup_complete", False)

        download_complete = (
            (selected_products > 0 and zip_count >= selected_products)
            or (cleanup_complete and validation_complete)
        )

        extract_complete = (
            selected_products > 0
            and safe_count >= selected_products
        )

        process_complete = (
            processed_count
            == len(EXPECTED_RASTERS)
            and validation_complete
        )

        # validation_complete = metadata.get(
        #     "validated",
        #     False
        # )

        metadata["zip_count"] = zip_count
        metadata["safe_count"] = safe_count
        metadata["processed_count"] = processed_count

        metadata["download_complete"] = (
            download_complete
        )

        metadata["extract_complete"] = (
            extract_complete
        )

        metadata["process_complete"] = (
            process_complete
        )

        metadata["validation_complete"] = (
            validation_complete
        )

        dates.append(
            metadata
        )

    dates.sort(
        key=lambda item: item["date"]
    )

    return dates