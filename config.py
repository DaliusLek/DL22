# AOI_FILE = r"C:\Users\daliu\Desktop\coetus\data\LR Teritorija.geojson"

# START_DATE = "2026-05-20"
# END_DATE = "2026-06-25"

# MAX_CLOUD = 100
# MIN_COVERAGE = 90
# MAX_CLOUD_OVER_LT = 20

# STAC_URL = "https://stac.dataspace.copernicus.eu/v1/search"

# DOWNLOAD_BASE_DIR = r"C:\Users\daliu\Downloads\PRAKTIKA_APKARPYMAI"



from settings import load_settings


_settings = load_settings()

AOI_FILE = _settings["aoi_file"]

START_DATE = _settings["start_date"]
END_DATE = _settings["end_date"]

MAX_CLOUD = _settings["max_cloud"]
MIN_COVERAGE = _settings["min_coverage"]
MAX_CLOUD_OVER_LT = _settings["max_cloud_over_lt"]

STAC_URL = (
    "https://stac.dataspace.copernicus.eu/v1/search"
)

DOWNLOAD_BASE_DIR = _settings["download_base_dir"]
