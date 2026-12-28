"""Validated dataset cleanup: checks, deletion and metadata update."""

import json
import re
import shutil
from pathlib import Path

from local_data import EXPECTED_RASTERS


def _resolve_cleanup_directory(date, data_dir):
    """Resolve and verify that the date directory is inside the dataset root."""
    root = Path(data_dir).resolve()
    date_dir = (root / date).resolve()

    if (
        date_dir.parent != root
        or date_dir == root
        or not date_dir.is_dir()
    ):
        raise RuntimeError(
            f"Nesaugus arba neegzistuojantis datos katalogas: {date_dir}"
        )
    return date_dir


def _load_cleanup_metadata(date_dir, metadata_path, processed_dir):
    """Read metadata and check the prerequisites for cleanup."""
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
    return metadata


def _resolve_cleanup_selection(selected_rasters, selected_indices):
    """Determine all output rasters required by the selection."""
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
    return expected_files, indices


def _check_required_rasters(processed_dir, expected_files):
    """Require every selected raster to exist and contain data."""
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


def _check_metadata_signature(date, metadata):
    """Check the date and required dataset identifiers."""
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date):
        raise RuntimeError("Netinkamas datos formatas.")

    if not metadata.get("dataset_id"):
        raise RuntimeError("Nėra dataset_id.")

    if not metadata.get("geometry_hash"):
        raise RuntimeError("Nėra geometry_hash.")

    expected_signature = metadata.get("product_signature")

    if not expected_signature:
        raise RuntimeError("Nėra product_signature.")
    return expected_signature


def _check_raster_signatures(processed_dir, expected_files, expected_signature):
    """Verify raster paths and their associated signature files."""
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


def _check_index_results(date_dir, indices):
    """Require the selected index outputs before deleting input files."""
    for index_name in sorted(indices):
        index_path = date_dir / "indices" / f"{index_name}.tif"
        if (not index_path.is_file() or index_path.is_symlink()
                or index_path.stat().st_size == 0):
            raise RuntimeError(f"Trūksta indekso rezultato: {index_name}")


def _find_cleanup_sources(date_dir):
    """Collect only the eligible ZIP files and SAFE directories."""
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
    return zip_files, safe_dirs


def _delete_zip_files(zip_files, errors):
    """Delete eligible ZIP files and accumulate the released size."""
    deleted_files = 0
    freed_bytes = 0
    for path in zip_files:
        try:
            size = path.stat().st_size
            path.unlink()
            freed_bytes += size
            deleted_files += 1
        except OSError as exc:
            errors.append(f"{path.name}: {exc}")
    return deleted_files, freed_bytes


def _delete_directory(path):
    """Measure and remove a directory using the existing size rules."""
    size = sum(
        item.stat().st_size
        for item in path.rglob("*")
        if item.is_file() and not item.is_symlink()
    )
    shutil.rmtree(path)
    return size


def _delete_safe_dirs(safe_dirs, errors):
    """Remove eligible SAFE directories and record any OS errors."""
    deleted_folders = 0
    freed_bytes = 0
    for path in safe_dirs:
        try:
            freed_bytes += _delete_directory(path)
            deleted_folders += 1
        except OSError as exc:
            errors.append(f"{path.name}: {exc}")
    return deleted_folders, freed_bytes


def _delete_temporary_dirs(processed_dir, errors):
    """Remove only the permitted temporary processing directories."""
    deleted_folders = 0
    freed_bytes = 0
    for folder_name in ("temp_reprojected", "vrt", "reflectance_temp"):
        temp_dir = processed_dir / folder_name

        if not temp_dir.exists():
            continue

        if temp_dir.is_symlink() or not temp_dir.is_dir():
            errors.append(
                f"Nesaugus laikinas katalogas: {temp_dir}"
            )
            continue

        try:
            freed_bytes += _delete_directory(temp_dir)
            deleted_folders += 1

        except OSError as error:
            errors.append(
                f"{folder_name}: {error}"
            )
    return deleted_folders, freed_bytes


def _mark_cleanup_complete(metadata_path, metadata):
    """Write the cleanup marker through a temporary metadata file."""
    metadata["cleanup_complete"] = True
    temp_path = metadata_path.with_suffix(".json.tmp")
    with temp_path.open("w", encoding="utf-8") as file:
        json.dump(metadata, file, indent=4, ensure_ascii=False)
    temp_path.replace(metadata_path)


def cleanup_processed_date(date, data_dir, selected_rasters=None, selected_indices=None):
    """Pašalina datos ZIP ir SAFE tik po sėkmingo validavimo.

    Galutiniai rastrai ir metadata lieka.
    """
    date_dir = _resolve_cleanup_directory(date, data_dir)
    metadata_path = date_dir / "metadata.json"
    processed_dir = date_dir / "processed"
    metadata = _load_cleanup_metadata(date_dir, metadata_path, processed_dir)
    expected_files, indices = _resolve_cleanup_selection(selected_rasters, selected_indices)
    _check_required_rasters(processed_dir, expected_files)
    expected_signature = _check_metadata_signature(date, metadata)
    _check_raster_signatures(processed_dir, expected_files, expected_signature)
    _check_index_results(date_dir, indices)

    zip_files, safe_dirs = _find_cleanup_sources(date_dir)
    errors = []
    deleted_files, zip_bytes = _delete_zip_files(zip_files, errors)
    deleted_safe, safe_bytes = _delete_safe_dirs(safe_dirs, errors)
    deleted_temp, temp_bytes = _delete_temporary_dirs(processed_dir, errors)

    if not errors:
        _mark_cleanup_complete(metadata_path, metadata)

    return {
        "zip_deleted": deleted_files,
        "safe_deleted": deleted_safe + deleted_temp,
        "freed_bytes": zip_bytes + safe_bytes + temp_bytes,
        "errors": errors,
    }
