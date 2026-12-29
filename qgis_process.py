
import json
import os
import sys

import config

download_dir = os.environ.get(
    "SENTINEL_DOWNLOAD_BASE_DIR"
)

if download_dir:
    config.DOWNLOAD_BASE_DIR = os.path.normpath(
        download_dir
    )

territory_file = os.environ.get(
    "SENTINEL_AOI_FILE"
)

if territory_file:
    config.AOI_FILE = os.path.normpath(
        territory_file
    )

from qgis.core import QgsApplication


def read_selection():
    rasters_json = os.environ.get(
        "SENTINEL_SELECTED_RASTERS"
    )
    indices_json = os.environ.get(
        "SENTINEL_SELECTED_INDICES"
    )

    selected_rasters = (
        json.loads(rasters_json)
        if rasters_json is not None
        else None
    )

    selected_indices = (
        json.loads(indices_json)
        if indices_json is not None
        else None
    )

    for name, value in (
        ("rastrai", selected_rasters),
        ("indeksai", selected_indices),
    ):
        if value is not None and (
            not isinstance(value, list)
            or not all(isinstance(x, str) for x in value)
        ):
            raise ValueError(
                f"Netinkamas {name} pasirinkimų formatas"
            )

    return selected_rasters, selected_indices


def main():
    if len(sys.argv) < 2:
        print("KLAIDA: nenurodyta data.")
        return 1

    date = sys.argv[1]
    action = (
        sys.argv[2]
        if len(sys.argv) >= 3
        else "process"
    )

    if action not in (
        "process",
        "validate",
        "process_validate",
    ):
        print(f"Nežinomas veiksmas: {action}")
        return 1

    try:
        selected_rasters, selected_indices = (
            read_selection()
        )
    except (ValueError, TypeError) as error:
        print(f"Pasirinkimų klaida: {error}")
        return 1

    print(f"QGIS gavo datą: {date}")
    print(f"Veiksmas: {action}")
    print(f"QGIS AOI_FILE: {config.AOI_FILE}")
    print(
        f"QGIS DOWNLOAD_BASE_DIR: "
        f"{config.DOWNLOAD_BASE_DIR}"
    )

    qgs = QgsApplication([], False)
    qgs.initQgis()

    try:

        if action in ("process", "process_validate"):

            from processing.core.Processing import Processing

            Processing.initialize()

            from raster_processing import process_all_rasters

            success = process_all_rasters(
                date,
                selected_rasters=selected_rasters,
                selected_indices=selected_indices,
            )

            if not success:
                return 1

            if action == "process":
                return 0

            print(
                "[TASK] VALIDATION_START",
                flush=True,
            )

        from validation import validate_processed_rasters

        success = validate_processed_rasters(
            date,
            selected_rasters=selected_rasters,
            selected_indices=selected_indices,
        )

        if success and action == "process_validate":
            print(
                "[TASK] VALIDATION_DONE",
                flush=True,
            )

        return 0 if success else 1

    except Exception as error:
        import traceback

        print(f"QGIS KLAIDA: {error}")
        traceback.print_exc()

        return 1

    finally:
        qgs.exitQgis()


if __name__ == "__main__":
    sys.exit(main())
