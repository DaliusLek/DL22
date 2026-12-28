from settings import load_settings

from app_paths import (
    resolve_aoi_path,
    resolve_data_path,
)


STAC_URL = (
    "https://stac.dataspace.copernicus.eu/v1/search"
)


def reload_config():
    global AOI_FILE, START_DATE, END_DATE
    global MAX_CLOUD, MIN_COVERAGE, MAX_CLOUD_OVER_LT
    global DOWNLOAD_BASE_DIR

    settings = load_settings()

    AOI_FILE = resolve_aoi_path(
        settings["aoi_file"]
    )

    START_DATE = settings["start_date"]
    END_DATE = settings["end_date"]

    MAX_CLOUD = settings["max_cloud"]
    MIN_COVERAGE = settings["min_coverage"]
    MAX_CLOUD_OVER_LT = settings["max_cloud_over_lt"]

    DOWNLOAD_BASE_DIR = resolve_data_path(
        settings["download_base_dir"]
    )


reload_config()
