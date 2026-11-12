
from pathlib import Path
import json
import shutil

from local_data import EXPECTED_RASTERS


def cleanup_processed_date(date, data_dir):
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

    if not processed_dir.is_dir():
        raise RuntimeError("Nerastas processed katalogas.")

    missing = [
        name for name in EXPECTED_RASTERS
        if not (processed_dir / name).is_file()
        or (processed_dir / name).stat().st_size == 0
    ]

    if missing:
        raise RuntimeError(
            "Trūksta galutinių rastrų: "
            + ", ".join(missing)
        )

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
