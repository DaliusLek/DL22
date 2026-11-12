
from aoi import load_aoi
from dataset_paths import (
    geometry_id,
    get_dataset_dir,
    get_dataset_id,
    save_dataset_aoi,
)

geometry = load_aoi()

territory_hash = geometry_id(geometry)

dataset_dir = get_dataset_dir(
    "test_downloads",
    "2026-05-25",
    "Testine_teritorija",
    territory_hash
)

dataset_id = get_dataset_id(
    "2026-05-25",
    territory_hash
)

aoi_path = save_dataset_aoi(
    dataset_dir,
    geometry
)

print("Dataset ID:", dataset_id)
print("Katalogas:", dataset_dir)
print("AOI:", aoi_path)
