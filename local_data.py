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
    from pathlib import Path

    if not config.DOWNLOAD_BASE_DIR.strip():
        return []

    root = Path(config.DOWNLOAD_BASE_DIR).resolve()
    dates = []

    if not root.is_dir():
        return dates

    dataset_root = root / "datasets"
    folders = []

    if dataset_root.is_dir():
        for territory_dir in dataset_root.iterdir():
            if not territory_dir.is_dir() or territory_dir.is_symlink():
                continue

            for date_dir in territory_dir.iterdir():
                if date_dir.is_dir() and not date_dir.is_symlink():
                    folders.append(date_dir)

    for folder in root.iterdir():
        if (
            folder.is_dir()
            and not folder.is_symlink()
            and folder.name != "datasets"
        ):
            folders.append(folder)

    for folder in folders:
        metadata_path = folder / "metadata.json"

        if not metadata_path.is_file():
            continue

        try:
            with metadata_path.open(
                "r", encoding="utf-8"
            ) as file:
                metadata = json.load(file)

            if not isinstance(metadata, dict):
                continue

            date = metadata.get("date")

            if date != folder.name:
                print(f"Neteisinga rinkinio data: {folder}")
                continue

            zip_count = count_zip_files(str(folder))
            safe_count = count_safe_folders(str(folder))
            processed_count = count_processed_rasters(
                str(folder)
            )

            selected_products = int(
                metadata.get("selected_products", 0) or 0
            )

            validated = metadata.get("validated") is True
            cleaned = metadata.get("cleanup_complete") is True

            download_complete = (
                selected_products > 0
                and (
                    zip_count >= selected_products
                    or (cleaned and validated)
                )
            )

            extract_complete = (
                selected_products > 0
                and (
                    safe_count >= selected_products
                    or (cleaned and validated)
                )
            )

            process_complete = (
                processed_count > 0 # == len(EXPECTED_RASTERS)
                and validated
            )

            item = dict(metadata)

            item.update({
                "directory": str(folder.resolve()),
                "zip_count": zip_count,
                "safe_count": safe_count,
                "processed_count": processed_count,
                "download_complete": download_complete,
                "extract_complete": extract_complete,
                "process_complete": process_complete,
                "validation_complete": validated,
            })

            dates.append(item)

        except (OSError, ValueError, TypeError, json.JSONDecodeError) as error:
            print(f"Nepavyko nuskaityti {folder}: {error}")

    dates.sort(
        key=lambda item: (
            item.get("date", ""),
            item.get("directory", "")
        ),
        reverse=True
    )

    return dates
