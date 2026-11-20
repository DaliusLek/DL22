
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



def _territory_root(base_dir):
    return Path(base_dir).resolve() / "datasets"


def _matching_territory_dirs(base_dir, geometry_hash):
    root = _territory_root(base_dir)

    if not root.is_dir():
        return []

    suffix = "__" + geometry_hash[:12]

    return sorted(
        (
            folder for folder in root.iterdir()
            if folder.is_dir()
            and not folder.is_symlink()
            and folder.name.endswith(suffix)
        ),
        key=lambda folder: folder.name
    )


def _territory_registry(base_dir):
    import json

    path = _territory_root(base_dir) / "territories.json"

    if not path.is_file():
        return {}

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def find_territory_name(base_dir, geometry_hash):
    import json

    registry = _territory_registry(base_dir)
    name = registry.get(geometry_hash)

    if isinstance(name, str) and name.strip():
        return name.strip()

    for territory_dir in _matching_territory_dirs(
        base_dir, geometry_hash
    ):
        for date_dir in sorted(
            territory_dir.iterdir(), reverse=True
        ):
            metadata_path = date_dir / "metadata.json"

            if not metadata_path.is_file():
                continue

            try:
                metadata = json.loads(
                    metadata_path.read_text(encoding="utf-8")
                )

                if metadata.get("geometry_hash") != geometry_hash:
                    continue

                name = metadata.get("territory_name")

                if (
                    isinstance(name, str)
                    and name.strip()
                    and name.strip() != "Teritorija"
                ):
                    return name.strip()

            except (OSError, ValueError, AttributeError):
                continue

        folder_name = territory_dir.name.rsplit("__", 1)[0]

        if folder_name != "Teritorija":
            return folder_name

    return None


def save_territory_name(
    base_dir, geometry_hash, name, update_existing=False
):
    import json
    import os

    name = str(name).strip()

    if not name or len(name) > 100:
        raise ValueError(
            "Teritorijos pavadinimas turi būti 1–100 simbolių."
        )

    root = _territory_root(base_dir)
    root.mkdir(parents=True, exist_ok=True)

    registry = _territory_registry(base_dir)
    registry[geometry_hash] = name

    registry_path = root / "territories.json"
    tmp = root / "territories.json.tmp"

    tmp.write_text(
        json.dumps(registry, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )

    os.replace(tmp, registry_path)

    if update_existing:
        for territory_dir in _matching_territory_dirs(
            base_dir, geometry_hash
        ):
            for date_dir in territory_dir.iterdir():
                metadata_path = date_dir / "metadata.json"

                if not metadata_path.is_file():
                    continue

                metadata = json.loads(
                    metadata_path.read_text(encoding="utf-8")
                )

                if (
                    not isinstance(metadata, dict)
                    or metadata.get("geometry_hash") != geometry_hash
                ):
                    continue

                metadata["territory_name"] = name

                tmp_path = date_dir / "metadata.json.tmp"
                tmp_path.write_text(
                    json.dumps(
                        metadata,
                        ensure_ascii=False,
                        indent=4
                    ),
                    encoding="utf-8"
                )

                os.replace(tmp_path, metadata_path)



def get_dataset_dir(base_dir, date, territory_name, geometry_hash):
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        raise ValueError("Netinkamas datos formatas.")

    if not re.fullmatch(r"[0-9a-f]{64}", geometry_hash):
        raise ValueError("Netinkamas geometrijos identifikatorius.")

    existing = _matching_territory_dirs(base_dir, geometry_hash)

    if existing:
        return (existing[0] / date).resolve()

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
