
from pathlib import Path
import json
import shutil

from local_data import EXPECTED_RASTERS


def cleanup_processed_date(date, data_dir, selected_rasters=None, selected_indices=None):
    """
    Pašalina datos ZIP ir SAFE tik po sėkmingo
    validavimo. Galutiniai rastrai ir metadata lieka.
    """
    root = Path(data_dir).resolve()
    date_dir = (root / date).resolve()

    # Apsauga nuo netinkamo datos katalogo
    if (
        date_dir.parent != root
        or date_dir == root
        or not date_dir.is_dir()
    ):
        raise RuntimeError(
            f"Nesaugus arba neegzistuojantis datos katalogas: {date_dir}"
        )

    metadata_path = date_dir / "metadata.json"
    processed_dir = date_dir / "processed"

    if not metadata_path.is_file():
        raise RuntimeError("Nerastas metadata.json")

    with metadata_path.open(encoding="utf-8") as f:
        metadata = json.load(f)

    if metadata.get("validated") is not True:
        raise RuntimeError(
            "Valymas neleidžiamas: nėra patvirtinto validavimo."
        )

    if processed_dir.is_symlink() or not processed_dir.is_dir():
        raise RuntimeError("Nesaugus arba nerastas processed katalogas.")
    if metadata_path.is_symlink():
        raise RuntimeError("Metaduomenų failas negali būti nuoroda.")
    if not (date_dir / "aoi.geojson").is_file():
        raise RuntimeError("Nerastas rinkinio aoi.geojson.")

    # Tikriname tik pasirinktas ir indeksams būtinas juostas.
    # Importuojame lengvą priklausomybių žemėlapį be QGIS importo.
    requirements = {
        "NDVI": {"B04_10m", "B08_10m"},
        "NDMI": {"B08_10m", "B11_20m"},
        "BSI": {"B02_10m", "B04_10m", "B08_10m", "B11_20m"},
    }
    valid_names = {name.removesuffix("_LT.tif") for name in EXPECTED_RASTERS}
    rasters = set(valid_names if selected_rasters is None else selected_rasters)
    indices = set(requirements if selected_indices is None else selected_indices)
    if not rasters <= valid_names or not indices <= set(requirements):
        raise RuntimeError("Nežinomi apdorojimo pasirinkimai.")
    for index_name in indices:
        rasters.update(requirements[index_name])
    expected_files = [f"{name}_LT.tif" for name in sorted(rasters)]

    missing = [
        name for name in expected_files
        if not (processed_dir / name).is_file()
        or (processed_dir / name).stat().st_size == 0
    ]

    if missing:
        raise RuntimeError(
            "Trūksta galutinių rastrų: "
            + ", ".join(missing)
        )

    import re

    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        raise RuntimeError("Netinkamas datos formatas.")

    if not metadata.get("dataset_id"):
        raise RuntimeError("Nėra dataset_id.")

    if not metadata.get("geometry_hash"):
        raise RuntimeError("Nėra geometry_hash.")

    expected_signature = metadata.get("product_signature")

    if not expected_signature:
        raise RuntimeError("Nėra product_signature.")

    for name in expected_files:
        raster_path = processed_dir / name

        aoi_path = Path(str(raster_path) + ".aoi.sha256")
        product_path = Path(str(raster_path) + ".products.sha256")

        if raster_path.is_symlink() or aoi_path.is_symlink() or product_path.is_symlink():
            raise RuntimeError(f"Nesaugios failų nuorodos: {name}")

        if not aoi_path.is_file():
            raise RuntimeError(f"Nėra AOI parašo: {name}")

        if not product_path.is_file():
            raise RuntimeError(f"Nėra produktų parašo: {name}")

        if product_path.read_text(
            encoding="utf-8"
        ).strip() != expected_signature:
            raise RuntimeError(
                f"Produktų parašas nesutampa: {name}"
            )

    for index_name in sorted(indices):
        index_path = date_dir / "indices" / f"{index_name}.tif"
        if (not index_path.is_file() or index_path.is_symlink()
                or index_path.stat().st_size == 0):
            raise RuntimeError(f"Trūksta indekso rezultato: {index_name}")

    # Iš pradžių sudarome tikslų šalinamų failų sąrašą.
    zip_files = [
        p for p in date_dir.iterdir()
        if p.is_file()
        and not p.is_symlink()
        and p.suffix.lower() == ".zip"
    ]

    safe_dirs = [
        p for p in date_dir.iterdir()
        if p.is_dir()
        and not p.is_symlink()
        and p.name.upper().endswith(".SAFE")
    ]

    deleted_files = 0
    deleted_folders = 0
    freed_bytes = 0
    errors = []

    for path in zip_files:
        try:
            size = path.stat().st_size
            path.unlink()
            freed_bytes += size
            deleted_files += 1
        except OSError as exc:
            errors.append(f"{path.name}: {exc}")

    for path in safe_dirs:
        try:
            size = sum(
                p.stat().st_size
                for p in path.rglob("*")
                if p.is_file() and not p.is_symlink()
            )
            shutil.rmtree(path)
            freed_bytes += size
            deleted_folders += 1
        except OSError as exc:
            errors.append(f"{path.name}: {exc}")

    for folder_name in ("temp_reprojected", "vrt"):
        temp_dir = processed_dir / folder_name

        if not temp_dir.exists():
            continue

        if temp_dir.is_symlink() or not temp_dir.is_dir():
            errors.append(
                f"Nesaugus laikinas katalogas: {temp_dir}"
            )
            continue

        try:
            size = sum(
                p.stat().st_size
                for p in temp_dir.rglob("*")
                if p.is_file() and not p.is_symlink()
            )

            shutil.rmtree(temp_dir)

            freed_bytes += size
            deleted_folders += 1

        except OSError as error:
            errors.append(
                f"{folder_name}: {error}"
            )


    if not errors:
        metadata["cleanup_complete"] = True

        temp_path = metadata_path.with_suffix(".json.tmp")

        with temp_path.open("w", encoding="utf-8") as f:
            json.dump(
                metadata,
                f,
                indent=4,
                ensure_ascii=False
            )

        temp_path.replace(metadata_path)

    return {
        "zip_deleted": deleted_files,
        "safe_deleted": deleted_folders,
        "freed_bytes": freed_bytes,
        "errors": errors,
    }
