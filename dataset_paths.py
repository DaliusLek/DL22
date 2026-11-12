
import hashlib
import re
from pathlib import Path


def safe_name(name):
    name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name)
    name = name.strip(" ._")
    return name[:60] or "Teritorija"



def geometry_id(geometry):
    import json
    from shapely.geometry import shape, mapping
    from shapely import normalize

    geom = normalize(shape(geometry))

    canonical = json.dumps(
        mapping(geom),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False
    )

    return hashlib.sha256(
        canonical.encode("utf-8")
    ).hexdigest()



def get_dataset_dir(base_dir, date, territory_name, geometry_hash):
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        raise ValueError("Netinkamas datos formatas.")

    if not re.fullmatch(r"[0-9a-f]{64}", geometry_hash):
        raise ValueError("Netinkamas geometrijos identifikatorius.")

    territory_folder = (
        f"{safe_name(territory_name)}__{geometry_hash[:12]}"
    )

    return (
        Path(base_dir)
        / "datasets"
        / territory_folder
        / date
    ).resolve()


def get_dataset_id(date, geometry_hash):
    value = f"{date}:{geometry_hash}"
    digest = hashlib.sha256(value.encode("utf-8")).hexdigest()
    return f"DS-{digest[:12].upper()}"



def save_dataset_aoi(dataset_dir, geometry):
    import json
    import os

    dataset_dir = Path(dataset_dir)
    dataset_dir.mkdir(parents=True, exist_ok=True)

    aoi_path = dataset_dir / "aoi.geojson"

    geojson = {
        "type": "FeatureCollection",
        "features": [
            {
                "type": "Feature",
                "properties": {},
                "geometry": geometry
            }
        ]
    }

    # Neleidžiame netyčia pakeisti jau išsaugoto AOI.
    if aoi_path.exists():
        with aoi_path.open("r", encoding="utf-8") as file:
            existing = json.load(file)

        existing_geometry = existing["features"][0]["geometry"]

        if geometry_id(existing_geometry) != geometry_id(geometry):
            raise RuntimeError(
                "Šiame kataloge jau išsaugota kita teritorija."
            )

        return str(aoi_path)

    temp_path = aoi_path.with_suffix(".geojson.tmp")

    with temp_path.open("w", encoding="utf-8") as file:
        json.dump(
            geojson,
            file,
            indent=2,
            ensure_ascii=False
        )

    os.replace(temp_path, aoi_path)

    return str(aoi_path)
